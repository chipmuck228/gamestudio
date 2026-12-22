from .core import INPUTS, require, now, sha, encode, uid

TERMINAL = {"succeeded", "failed", "cancelled", "superseded"}


def queue(c, kind="build", nonce=None, extra=None):
    c.gate(INPUTS)
    refs = [c.h[k] for k in INPUTS] + [c.approval(k) for k in INPUTS]
    if kind == "publish":
        refs.extend([c.h["release_candidate"], c.approval("release_candidate")])
    if kind == "release_prepare":
        c.gate(["asset_revision"])
        c.qa()
        refs.extend(
            [
                c.h["asset_revision"],
                c.approval("asset_revision"),
                c.h["technical"],
                c.h["godot"],
                c.h["visual"],
            ]
        )
    from .worker import REGISTRY

    key = sha(encode([kind, refs, nonce, extra, REGISTRY]))
    jobs = c.s["jobs"]
    for j in jobs.values():
        if j["record"]["idempotency_key"] == key:
            return j["record"]
    require(
        all(j["record"]["status"] in TERMINAL for j in jobs.values()),
        "active_writer",
        409,
    )
    if kind == "build" and not extra and "asset_revision" in c.h:
        require(
            c.payload("asset_revision")["origin"] != "manual_edit", "manual_head", 409
        )
    jid = uid()
    r = dict(
        schema_version="0.1",
        job_id=jid,
        project_id=c.pid,
        job_type=kind,
        subject_id="P05",
        input_refs=refs,
        depends_on=[],
        idempotency_key=key,
        status="queued",
        row_version=0,
        active_attempt_id=None,
        attempts=[],
        max_attempts=2,
        not_before=None,
        created_at=now(),
        updated_at=now(),
        output_refs=[],
        error_code=None,
    )
    jobs[jid] = dict(
        registry=REGISTRY,
        record=r,
        extra=extra,
        base=c.h.get("asset_revision"),
        process=None,
    )
    c.event("queue", None, jid)
    return r


def current(c, j):
    r = j["record"]
    return (
        j["base"] == c.h.get("asset_revision")
        and all(ref in c.h.values() for ref in r["input_refs"])
        and all(c.approval(k) for k in INPUTS)
        and c.db.execute(
            "select 1 from projects where project_id=? and archived=0", (c.pid,)
        ).fetchone()
        is not None
    )


def remaining(r):
    return r["max_attempts"] - len(r["attempts"])


TRANSITIONS = {
    "queued": {"running", "paused", "cancelled", "superseded"},
    "paused": {"queued", "cancelled", "superseded"},
    "retry_wait": {"queued", "paused", "cancelled", "superseded"},
    "running": {"succeeded", "failed", "superseded", "retry_wait", "cancel_requested"},
    "cancel_requested": {"paused", "cancelled"},
}


def move(c, r, status, reason=""):
    old = r["status"]
    require(status in TRANSITIONS.get(old, ()), "transition", 409)
    r.update(status=status, row_version=r["row_version"] + 1, updated_at=now())
    c.event("job:" + r["job_id"], old, status, reason)


def claim(c, j):
    r = j["record"]
    if r["status"] == "retry_wait" and r["not_before"] <= now():
        move(c, r, "queued")
    if r["status"] != "queued":
        return
    if not current(c, j):
        move(c, r, "superseded")
        return
    if remaining(r) <= 0:
        move(c, r, "cancelled", "attempt_budget_exhausted")
        return
    a = dict(
        attempt_id=uid(),
        fence=len(r["attempts"]) + 1,
        worker_id="local_blender",
        started_at=now(),
        finished_at=None,
        lease_expires_at=now(30),
        result="running",
        error_code=None,
        provider_request_id=None,
        log=None,
    )
    j["launch"] = dict(attempt=a["attempt_id"], fence=a["fence"], phase="claimed")
    r["attempts"].append(a)
    r.update(active_attempt_id=a["attempt_id"], error_code=None)
    move(c, r, "running")
    return a


def guard(c, j, a):
    r = j["record"]
    require(
        r["status"] == "running"
        and r["active_attempt_id"] == a["attempt_id"]
        and r["attempts"][-1]["fence"] == a["fence"]
        and r["attempts"][-1]["lease_expires_at"] > now()
        and current(c, j),
        "fenced",
        409,
    )
    c.gate(INPUTS)


def finish(c, j, status, err=None):
    r = j["record"]
    a = r["attempts"][-1]
    a.update(
        result={"superseded": "lost", "retry_wait": "lost", "paused": "cancelled"}.get(
            status, status
        ),
        finished_at=now(),
        error_code=err,
    )
    r.update(
        active_attempt_id=None,
        error_code=err,
        not_before=now(3) if status == "retry_wait" else None,
    )
    if "launch" in j:
        j["launch"]["phase"] = "finished"
    j["process"] = None
    move(c, r, status, err)


def action(c, p):
    j = c.s["jobs"][p["job_id"]]
    r = j["record"]
    require(p["expected_row_version"] == r["row_version"], "stale", 409)
    op = p["action"]
    s = r["status"]
    for evidence in p["evidence_refs"]:
        c.record(evidence)
    if op == "retry":
        require(
            s in TERMINAL
            and p["rerun_nonce"]
            and (
                current(c, j)
                or (
                    s == "succeeded"
                    and r["job_type"] == "build"
                    and not j["extra"]
                    and c.h.get("asset_revision") in r["output_refs"]
                    and all(ref in c.h.values() for ref in r["input_refs"])
                )
            ),
            "retry",
            409,
        )
        rerun = queue(c, r["job_type"], p["rerun_nonce"], j["extra"])
        require(rerun["job_id"] != r["job_id"], "new_nonce_required", 409)
        return rerun
    if r["job_type"] == "publish":
        require(
            not c.db.execute(
                "select 1 from intents where pid=? and state='PREPARED'", (c.pid,)
            ).fetchone(),
            "publish_in_recovery",
            409,
        )
    if (op == "pause" and s == "running") or op == "resume":
        require(remaining(r) > 0, "attempt_budget_exhausted", 409)
    if op == "resume" and s == "paused":
        target = "queued"
    elif op in ("pause", "cancel") and s in (
        "running",
        "queued",
        "retry_wait",
        "paused",
    ):
        require(not (s == "paused" and op == "pause"))
        j["stop"] = "paused" if op == "pause" else "cancelled"
        target = "cancel_requested" if s == "running" else j["stop"]
    else:
        require(False, "transition", 409)
    move(c, r, target, p["reason"])
    return r
