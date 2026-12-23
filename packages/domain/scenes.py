import json
from packages.pipeline.core import encode, sha, validate, require, uid, now
from packages.domain.styles import snapshot as style_snapshot


def approved_style(db, pid, ref):
    s = style_snapshot(db, pid)
    if s["current"] != ref:
        return False
    return s["reviews"].get(ref["entity_id"], {}).get("decision") == "approve"


def check(scene):
    require(scene["style"]["kind"] == "style_profile", "style_ref")
    require(1 <= scene["width_px"] and 1 <= scene["height_px"], "image")
    require(scene["width_px"] * scene["height_px"] <= 40_000_000, "image")
    require(isinstance(scene.get("image"), dict), "image")
    require(scene["image"]["role"] in ("scene_image", "reference_image"), "image")
    require(scene["provenance"]["rights"] in ("owned", "licensed", "review_required"), "rights")
    require(scene["provenance"]["rights"] != "prohibited", "rights")
    require(scene["title"].strip(), "title")


def snapshot(db, pid):
    s = dict(version=0, heads={}, reviews={}, current=None, selections={}, history=[])
    for seq, digest, data in db.execute(
        "SELECT seq,digest,data FROM scene_events WHERE pid=? ORDER BY seq", (pid,)
    ):
        require(sha(data) == digest and seq == s["version"] + 1, "integrity", 409)
        obj = json.loads(data)
        require(obj["project_id"] == pid, "foreign")
        s["version"] = seq
        if obj.get("command") == "select_scene":
            target = obj["target_ref"]
            s["current"] = target
            for item in s["history"]:
                if item["ref"] == target and item["ref"]["kind"] == "scene_reference":
                    style_ref = item["record"]["payload"]["style"]
                    s["selections"][json.dumps(style_ref, sort_keys=True)] = target
                    break
            continue
        validate(obj)
        ref = {k: obj[k] for k in ("entity_id", "revision_id", "kind")}
        ref["content_sha256"] = digest
        s["history"].append(dict(ref=ref, record=obj))
        if obj["kind"] == "scene_reference":
            key = obj["entity_id"]
            s["heads"][key] = ref
            s["reviews"].pop(key, None)
            for k in list(s["selections"]):
                if s["selections"][k]["entity_id"] == key:
                    s["selections"].pop(k, None)
        else:
            key = obj["payload"]["target"]["entity_id"]
            s["reviews"][key] = dict(ref=ref, decision=obj["payload"]["decision"])
            if obj["payload"]["decision"] == "revoke":
                for k in list(s["selections"]):
                    if s["selections"][k]["entity_id"] == key:
                        s["selections"].pop(k, None)
        if s["current"] and s["current"]["entity_id"] == key:
            s["current"] = None
    return s


def append(db, pid, s, obj):
    data = encode(obj)
    db.execute(
        "INSERT INTO scene_events VALUES(?,?,?,?)",
        (pid, s["version"] + 1, sha(data), data),
    )


def record(db, pid, s, kind, key, parent, payload, inputs):
    obj = dict(
        schema_version="0.1",
        project_id=pid,
        kind=kind,
        entity_id=key,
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


def save(db, pid, s, scene, key=None, base=None, style_ref=None):
    require((not key and not base) or (key in s["heads"] and s["heads"][key] == base), "stale", 409)
    require(style_ref is not None and approved_style(db, pid, style_ref), "style", 409)
    require(scene["style"] == style_ref, "style_ref", 409)
    if key and base:
        prior = next((x["record"]["payload"] for x in s["history"] if x["ref"] == base), None)
        require(prior is not None and prior["style"] == style_ref, "cross_style", 409)
    check(scene)
    return record(db, pid, s, "scene_reference", key or uid(), base, scene, [style_ref])


def style_ok(db, pid, ref):
    s = snapshot(db, pid)
    if not ref or s["heads"].get(ref["entity_id"]) != ref:
        return False
    scene = next((x["record"]["payload"] for x in s["history"] if x["ref"] == ref), None)
    if scene is None:
        return False
    return approved_style(db, pid, scene["style"])


def approved(db, pid, ref):
    s = snapshot(db, pid)
    if not ref or s["heads"].get(ref["entity_id"]) != ref:
        return False
    return s["reviews"].get(ref["entity_id"], {}).get("decision") == "approve"


def valid(db, pid, ref):
    return approved(db, pid, ref) and style_ok(db, pid, ref)


def current_ref(db, pid):
    style = style_snapshot(db, pid).get("current")
    if not style:
        return None
    s = snapshot(db, pid)
    return s["selections"].get(json.dumps(style, sort_keys=True))


def mutate(db, pid, actor, path, body, confirmation):
    require(actor == "local", "human", 403)
    s = snapshot(db, pid)
    p = body["payload"]
    if path == "select":
        require(
            isinstance(p, dict)
            and isinstance(p.get("target_ref"), dict)
            and p["target_ref"].get("kind") == "scene_reference"
            and all(k in p["target_ref"] for k in ("entity_id", "revision_id", "content_sha256")),
            "selection",
            422,
        )
        require(
            body.get("command") == "select_scene"
            and set(body) == {"command", "payload"}
            and set(body["payload"]) == {"target_ref", "expected_row_version"},
            "selection",
        )
    else:
        validate(body, "api-commands")
        require(
            body.get("command") == {"records": "new_revision", "reviews": "submit_review"}.get(path),
            "command",
        )
    require(
        type(p.get("expected_row_version")) is int
        and p["expected_row_version"] == s["version"],
        "stale",
        409,
    )
    if path == "records":
        require(p["kind"] == "scene_reference" and not p["input_refs"], "command")
        style = style_snapshot(db, pid)["current"]
        return save(db, pid, s, p["payload"], p["entity_id"], p["base_ref"], style)
    t = p["target_ref"]
    require(
        isinstance(t, dict) and t.get("kind") == "scene_reference",
        "kind",
        422,
    )
    require(t in s["heads"].values(), "stale", 409)
    key = t["entity_id"]
    prev = s["reviews"].get(key, {})
    approved = prev.get("decision") == "approve"
    if path == "select":
        require(approved, "approval", 409)
        scene = next(x["record"]["payload"] for x in s["history"] if x["ref"] == t)
        require(approved_style(db, pid, scene["style"]), "style", 409)
        return append(
            db,
            pid,
            s,
            dict(project_id=pid, command="select_scene", target_ref=t, actor=actor, at=now()),
        )
    require(
        p["gate"] == "scene"
        and p["reason"].strip()
        and not p["waived_advisory_codes"]
        and not p["evidence_refs"],
    )
    require((p["decision"] == "revoke") == approved, "decision", 409)
    if p["decision"] == "approve":
        scene = next(x["record"]["payload"] for x in s["history"] if x["ref"] == t)
        require(scene["provenance"]["rights"] in ("owned", "licensed"), "rights", 409)
        require(confirmation == "scene-production-" + t["content_sha256"], "confirmation")
    prior = prev.get("ref")
    record(
        db,
        pid,
        s,
        "review_decision",
        prior["entity_id"] if prior else uid(),
        prior,
        dict(
            target=t,
            gate="scene",
            actor="human",
            actor_id=actor,
            decision=p["decision"],
            reason=p["reason"],
            evidence_refs=[],
            waived_advisory_codes=[],
            supersedes=prior,
        ),
        [t],
    )
