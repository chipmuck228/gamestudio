import json
from packages.pipeline.core import encode, sha, validate, require, uid, now


def check(profile):
    require(not profile["reference_images"], "unregistered_reference")
    budgets = profile["budgets"]
    require(len({b["category"] for b in budgets}) == len(budgets), "duplicate_category")
    for field in ("name", "art_direction", "material_style", "geometry_style"):
        require(profile[field].strip(), field)


def snapshot(db, pid):
    s = dict(version=0, heads={}, reviews={}, current=None, history=[])
    for seq, digest, data in db.execute(
        "SELECT seq,digest,data FROM style_events WHERE pid=? ORDER BY seq", (pid,)
    ):
        require(sha(data) == digest and seq == s["version"] + 1, "integrity", 409)
        obj = json.loads(data)
        require(obj["project_id"] == pid, "foreign")
        s["version"] = seq
        if obj.get("command") == "select_style":
            s["current"] = obj["target_ref"]
            continue
        validate(obj)
        ref = {k: obj[k] for k in ("entity_id", "revision_id", "kind")}
        ref["content_sha256"] = digest
        s["history"].append(dict(ref=ref, record=obj))
        if obj["kind"] == "style_profile":
            key = obj["entity_id"]
            s["heads"][key] = ref
            s["reviews"].pop(key, None)
        else:
            key = obj["payload"]["target"]["entity_id"]
            s["reviews"][key] = dict(ref=ref, decision=obj["payload"]["decision"])
        if s["current"] and s["current"]["entity_id"] == key:
            s["current"] = None
    return s


def append(db, pid, s, obj):
    data = encode(obj)
    db.execute(
        "INSERT INTO style_events VALUES(?,?,?,?)",
        (pid, s["version"] + 1, sha(data), data),
    )


def save(db, pid, s, profile, key=None, base=None):
    require(
        (not key and not base) or (key in s["heads"] and s["heads"][key] == base),
        "stale",
        409,
    )
    check(profile)
    record(db, pid, s, "style_profile", key or uid(), base, profile, [])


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


def mutate(db, pid, actor, path, body, confirmation):
    require(actor == "local", "human", 403)
    s = snapshot(db, pid)
    cmd = body.get("command")
    if path == "select":
        require(
            cmd == "select_style"
            and set(body) == {"command", "payload"}
            and isinstance(body["payload"], dict)
            and set(body["payload"]) == {"target_ref", "expected_row_version"},
            "selection",
        )
    else:
        validate(body, "api-commands")
        require(
            cmd == {"records": "new_revision", "reviews": "submit_review"}.get(path),
            "command",
        )
    p = body["payload"]
    require(
        type(p.get("expected_row_version")) is int
        and p["expected_row_version"] == s["version"],
        "stale",
        409,
    )
    if path == "records":
        require(p["kind"] == "style_profile" and not p["input_refs"])
        return save(db, pid, s, p["payload"], p["entity_id"], p["base_ref"])
    t = p["target_ref"]
    require(t in s["heads"].values(), "stale", 409)
    key = t["entity_id"]
    prev = s["reviews"].get(key, {})
    approved = prev.get("decision") == "approve"
    if path == "select":
        require(approved, "approval", 409)
        return append(
            db,
            pid,
            s,
            dict(project_id=pid, command=cmd, target_ref=t, actor=actor, at=now()),
        )
    require(
        p["gate"] == "style"
        and p["reason"].strip()
        and not p["waived_advisory_codes"]
        and not p["evidence_refs"]
    )
    require((p["decision"] == "revoke") == approved, "decision", 409)
    if p["decision"] == "approve":
        require(
            confirmation == "budget-production-" + t["content_sha256"], "confirmation"
        )
    prior = prev.get("ref")
    payload = dict(
        target=t,
        gate="style",
        actor="human",
        actor_id=actor,
        decision=p["decision"],
        reason=p["reason"],
        evidence_refs=[],
        waived_advisory_codes=[],
        supersedes=prior,
    )
    record(
        db,
        pid,
        s,
        "review_decision",
        prior["entity_id"] if prior else uid(),
        prior,
        payload,
        [t],
    )
