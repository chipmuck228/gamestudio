import json
from packages.pipeline.core import encode, sha, validate, require, uid, now
from packages.domain.styles import snapshot as style_snapshot
from packages.domain import scenes


def asset_ids(s):
    return {
        x["record"]["payload"]["asset_id"]
        for x in s["history"]
        if x["ref"]["kind"] == "asset_spec"
        and x["ref"]["revision_id"] == s["heads"][x["ref"]["entity_id"]]["revision_id"]
    }


def new_asset_id(s):
    while True:
        candidate = "a_" + uid()[2:18]
        if candidate not in asset_ids(s):
            return candidate


def check_region(scene_sha, r):
    require(r["image_sha256"] == scene_sha, "region", 409)
    b = r["bbox_xywh_norm"]
    require(
        len(b) == 4 and all(0 <= v <= 1 for v in b) and b[2] > 0 and b[3] > 0
        and b[0] + b[2] <= 1 and b[1] + b[3] <= 1,
        "bbox",
        422,
    )


def snapshot(db, pid):
    s = dict(version=0, heads={}, reviews={}, history=[])
    for seq, digest, data in db.execute(
        "SELECT seq,digest,data FROM extraction_events WHERE pid=? ORDER BY seq", (pid,)
    ):
        require(sha(data) == digest and seq == s["version"] + 1, "integrity", 409)
        obj = json.loads(data)
        require(obj["project_id"] == pid, "foreign")
        s["version"] = seq
        validate(obj)
        ref = {k: obj[k] for k in ("entity_id", "revision_id", "kind")}
        ref["content_sha256"] = digest
        s["history"].append(dict(ref=ref, record=obj))
        if obj["kind"] in ("asset_spec", "asset_manifest"):
            key = obj["entity_id"]
            s["heads"][key] = ref
            s["reviews"].pop(key, None)
        else:
            key = obj["payload"]["target"]["entity_id"]
            s["reviews"][key] = dict(ref=ref, decision=obj["payload"]["decision"])
    return s


def append(db, pid, s, obj):
    data = encode(obj)
    db.execute(
        "INSERT INTO extraction_events VALUES(?,?,?,?)",
        (pid, s["version"] + 1, sha(data), data),
    )


def record(db, pid, s, kind, key, parent, payload, inputs):
    obj = dict(
        schema_version="0.1",
        project_id=pid,
        kind=kind,
        entity_id=key or uid(),
        revision_id=uid(),
        parent_revision_id=parent and parent["revision_id"],
        created_at=now(),
        payload=payload,
        input_refs=inputs,
    )
    validate(obj)
    append(db, pid, s, obj)
    ref = {k: obj[k] for k in ("entity_id", "revision_id", "kind")}
    ref["content_sha256"] = sha(encode(obj))
    return ref


def mutate(db, pid, actor, path, body, confirmation, context=None):
    require(actor == "local", "human", 403)
    s = snapshot(db, pid)
    if path == "records":
        validate(body, "api-commands")
        p = body["payload"]
        require(
            type(p.get("expected_row_version")) is int
            and p["expected_row_version"] == s["version"],
            "stale",
            409,
        )
        require(p["kind"] in ("asset_spec", "asset_manifest") and not p["input_refs"], "command")
        payload = p["payload"]
        style = context["style"] if context else style_snapshot(db, pid)["current"]
        scene_state = scenes.snapshot(db, pid)
        scene = context["scene"] if context else scenes.current_ref(db, pid)
        require(style and scene, "context", 409)
        scene_image = next(
            (x["record"]["payload"]["image"] for x in scene_state["history"] if x["ref"] == scene),
            None,
        )
        require(scene_image is not None, "scene_image", 409)
        if p["kind"] == "asset_spec":
            require(payload.get("style") == style, "style", 409)
            require(payload.get("scene") == scene, "scene", 409)
            if p["base_ref"]:
                require(
                    p["entity_id"] and p["base_ref"] == s["heads"].get(p["entity_id"])
                    and p["base_ref"]["kind"] == "asset_spec",
                    "base",
                    409,
                )
                prior = next(
                    (x["record"]["payload"] for x in s["history"] if x["ref"] == p["base_ref"]),
                    None,
                )
                require(prior and prior["scene"] == scene, "scene", 409)
                payload["asset_id"] = prior["asset_id"]
            else:
                require(p["entity_id"] is None and p["base_ref"] is None, "base", 409)
                payload["asset_id"] = new_asset_id(s)
            for r in payload["regions"]:
                check_region(scene_image["sha256"], r)
        else:
            require(payload.get("scene") == scene, "scene", 409)
            if p["base_ref"]:
                require(
                    p["entity_id"] and p["base_ref"] == s["heads"].get(p["entity_id"])
                    and p["base_ref"]["kind"] == "asset_manifest",
                    "base",
                    409,
                )
                prior_manifest = next(
                    (x["record"]["payload"] for x in s["history"] if x["ref"] == p["base_ref"]),
                    None,
                )
                require(prior_manifest and prior_manifest["scene"] == scene, "scene", 409)
            else:
                require(p["entity_id"] is None and p["base_ref"] is None, "base", 409)
            ids = set()
            for d in payload["definitions"]:
                require(d["asset_id"] not in ids, "duplicate_definition", 409)
                spec = s["heads"].get(d["spec"]["entity_id"])
                require(spec and spec == d["spec"] and d["spec"]["kind"] == "asset_spec", "spec", 409)
                spec_payload = next(
                    (x["record"]["payload"] for x in s["history"] if x["ref"] == spec),
                    None,
                )
                require(spec_payload and spec_payload["scene"] == scene, "scene", 409)
                require(d["asset_id"] == spec_payload["asset_id"], "asset_id", 409)
                ids.add(d["asset_id"])
            seen_instances = set()
            for inst in payload.get("instances", []):
                require(inst["instance_id"] not in seen_instances, "duplicate_instance", 409)
                require(inst["asset_id"] in ids, "instance", 409)
                check_region(scene_image["sha256"], inst["region"])
                seen_instances.add(inst["instance_id"])
        return record(db, pid, s, p["kind"], p["entity_id"], p["base_ref"], payload, [style, scene])
    validate(body, "api-commands")
    p = body["payload"]
    require(body.get("command") == "submit_review", "command")
    require(type(p.get("expected_row_version")) is int and p["expected_row_version"] == s["version"], "stale", 409)
    t = p["target_ref"]
    require(
        isinstance(t, dict)
        and t.get("kind") in ("asset_spec", "asset_manifest")
        and t in s["heads"].values(),
        "target",
        409,
    )
    key = t["entity_id"]
    prev = s["reviews"].get(key, {})
    approved = prev.get("decision") == "approve"
    require(
        p["gate"] in ("spec", "manifest")
        and (
            (p["gate"] == "spec" and t["kind"] == "asset_spec")
            or (p["gate"] == "manifest" and t["kind"] == "asset_manifest")
        )
        and p["reason"].strip(),
        "review",
    )
    require((p["decision"] == "revoke") == approved, "decision", 409)
    if p["decision"] == "approve":
        require(confirmation == "extraction-production-" + t["content_sha256"], "confirmation", 409)
        payload = next((x["record"]["payload"] for x in s["history"] if x["ref"] == t), None)
        require(payload is not None, "missing", 404)
        style = context["style"] if context else style_snapshot(db, pid)["current"]
        scene = context["scene"] if context else scenes.current_ref(db, pid)
        if t["kind"] == "asset_spec":
            require(payload["style"] == style and payload["scene"] == scene, "context", 409)
            require(
                payload["provenance"]
                and all(x["rights"] in ("owned", "licensed") for x in payload["provenance"]),
                "rights",
                409,
            )
        else:
            require(payload["scene"] == scene, "context", 409)
            for d in payload["definitions"]:
                require(
                    d["spec"] == s["heads"].get(d["spec"]["entity_id"])
                    and d["spec"]["kind"] == "asset_spec",
                    "spec",
                    409,
                )
    prior = prev.get("ref")
    return record(
        db, pid, s, "review_decision",
        prior["entity_id"] if prior else uid(), prior,
        dict(
            target=t, gate=p["gate"], actor="human", actor_id=actor,
            decision=p["decision"], reason=p["reason"], evidence_refs=[],
            waived_advisory_codes=[], supersedes=prior,
        ),
        [t],
    )
