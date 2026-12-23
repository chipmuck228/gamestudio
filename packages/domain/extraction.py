import json
from packages.pipeline.core import encode, sha, validate, require, uid, now
from packages.domain.styles import snapshot as style_snapshot
from packages.domain import scenes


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


def mutate(db, pid, actor, path, body, confirmation):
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
        style = style_snapshot(db, pid)["current"]
        require(style and payload.get("style") == style, "style", 409)
        if p["kind"] == "asset_spec":
            scene = scenes.snapshot(db, pid)["current"]
            require(scene and payload.get("scene") == scene, "scene", 409)
        else:
            scene = scenes.snapshot(db, pid)["current"]
            require(scene and payload.get("scene") == scene, "scene", 409)
            for d in payload["definitions"]:
                spec = s["heads"].get(d["spec"]["entity_id"])
                require(spec and spec == d["spec"], "spec", 409)
                require(s["reviews"].get(d["spec"]["entity_id"], {}).get("decision") == "approve", "spec", 409)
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
    require(p["gate"] in ("spec", "manifest") and p["reason"].strip(), "review")
    require((p["decision"] == "revoke") == approved, "decision", 409)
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
