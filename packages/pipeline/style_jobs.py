import json, time, threading
from .core import require, encode, sha, uid, now, validate, Fault
from packages.domain.styles import snapshot, save
from packages.providers.style import Synthetic, enabled, prompt, parse

UNKNOWN = "unknown_outcome"
LEGAL = {
    "queued": {"running", "paused", "cancelled", "superseded"},
    "paused": {"queued", "cancelled", "superseded"},
    "running": {"succeeded", "failed", "superseded", UNKNOWN},
    UNKNOWN: {"failed", "succeeded", "superseded"},
}


def jobs(db, pid=None):
    sql = "SELECT body FROM style_jobs"
    rows = db.execute(sql) if pid is None else db.execute(sql + " WHERE pid=?", (pid,))
    return [json.loads(row[0]) for row in rows]


def write(db, j, status):
    r = j["record"]
    old = r["status"]
    require(status in LEGAL.get(old, ()), "transition", 409)
    r.update(status=status, row_version=r["row_version"] + 1, updated_at=now())
    if status in ("cancelled", "superseded", "failed", "succeeded"):
        j["reserved"] = 0
    if r["active_attempt_id"] and status != "running":
        r["attempts"][-1].update(
            finished_at=now(), result="lost" if status == "superseded" else status
        )
        r["active_attempt_id"] = None
    j["audit"].append([now(), old, status])
    validate(r)
    db.execute("UPDATE style_jobs SET body=? WHERE id=?", (encode(j), r["job_id"]))


def command(db, pid, path, body, token):
    validate(body, "api-commands")
    p = body["payload"]
    existing = jobs(db, pid)
    if path == "action":
        require(body["command"] == "job_action")
        j = next((x for x in existing if x["record"]["job_id"] == p["job_id"]), None)
        require(
            j and j["record"]["row_version"] == p["expected_row_version"], "stale", 409
        )
        require(not p["evidence_refs"] and not p["rerun_nonce"])
        j["audit"].append([now(), "local", p["reason"]])
        if p["action"] == "reconcile":
            require(
                j["record"]["status"] == UNKNOWN and j.get("receipt"),
                "no_verified_receipt",
                409,
            )
            return settle(db, j)
        status = {"pause": "paused", "resume": "queued", "cancel": "cancelled"}.get(
            p["action"]
        )
        require(
            status and j["record"]["status"] in ("queued", "paused"), "transition", 409
        )
        write(db, j, status)
        return {}
    require(body["command"] == "suggest_style" and enabled(), "blocked", 409)
    require(
        not p["source_artifacts"] and p["brief"].strip() and len(p["brief"]) <= 4000
    )
    require(
        len(existing) < 20 and sum(x["reserved"] for x in existing) < 2, "budget", 409
    )
    text = prompt(p["brief"])
    jid = uid()
    s = snapshot(db, pid)
    r = dict(
        schema_version="0.1",
        job_id=jid,
        project_id=pid,
        job_type="suggest_style",
        subject_id=uid(),
        input_refs=[s["current"]] if s["current"] else [],
        depends_on=[],
        idempotency_key=sha(encode([pid, token, text])),
        status="queued",
        row_version=0,
        active_attempt_id=None,
        attempts=[],
        max_attempts=1,
        not_before=None,
        created_at=now(),
        updated_at=now(),
        output_refs=[],
        error_code=None,
    )
    validate(r)
    j = dict(
        record=r,
        provider="synthetic/test",
        model="fixture-v1",
        prompt=text,
        digest=sha(text.encode()),
        reserved=1,
        actual=None,
        audit=[[now(), "local", "queued"]],
    )
    db.execute("INSERT INTO style_jobs VALUES(?,?,?)", (jid, pid, encode(j)))
    return dict(job_id=jid)


def valid(db, r):
    pid = r["project_id"]
    return db.execute(
        "SELECT 1 FROM projects WHERE project_id=? AND archived=0", (pid,)
    ).fetchone() and (
        not r["input_refs"] or snapshot(db, pid)["current"] == r["input_refs"][0]
    )


def invalidate(db, pid):
    for j in jobs(db, pid):
        r = j["record"]
        if r["status"] in ("queued", "paused", "running") and not valid(db, r):
            write(db, j, "superseded")


def claim(db):
    for j in jobs(db):
        r = j["record"]
        if r["status"] == "running" and r["attempts"][-1]["lease_expires_at"] <= now():
            write(db, j, UNKNOWN)
        elif r["status"] == "queued":
            if not valid(db, r):
                write(db, j, "superseded")
                continue
            require(
                not r["attempts"] and sha(j["prompt"].encode()) == j["digest"], "intent"
            )
            a = dict(
                attempt_id=uid(),
                fence=1,
                worker_id="synthetic",
                started_at=now(),
                finished_at=None,
                lease_expires_at=now(30),
                result="running",
                error_code=None,
                provider_request_id=uid(),
                log=None,
            )
            r["attempts"].append(a)
            r["active_attempt_id"] = a["attempt_id"]
            j["sending"] = True
            write(db, j, "running")
            return j


def settle(db, j):
    r = j["record"]
    receipt = j["receipt"]
    require(
        receipt["request_id"] == r["attempts"][-1]["provider_request_id"]
        and receipt["actual"] == 0
        and sha(encode(receipt)) == j["receipt_digest"],
        "receipt",
        409,
    )
    j["actual"] = 0
    if not valid(db, r):
        write(db, j, "superseded")
        return {}
    try:
        profile = parse(receipt["content"])
    except (Fault, ValueError, TypeError, OverflowError, RecursionError):
        r["error_code"] = "invalid_output"
        write(db, j, "failed")
        return {}
    pid = r["project_id"]
    save(db, pid, snapshot(db, pid), profile)
    r["output_refs"] = [snapshot(db, pid)["history"][-1]["ref"]]
    write(db, j, "succeeded")
    return {}


def guarded(db, job):
    r = job["record"]
    j = json.loads(
        db.execute("SELECT body FROM style_jobs WHERE id=?", (r["job_id"],)).fetchone()[
            0
        ]
    )
    current = j["record"]
    require(
        current["status"] == "running"
        and current["attempts"] == r["attempts"]
        and current["attempts"][-1]["lease_expires_at"] > now(),
        "fenced",
        409,
    )
    return j


def tick(store, provider):
    with store.transaction(True) as db:
        job = claim(db)
    if not job:
        return
    a = job["record"]["attempts"][-1]
    try:
        receipt = provider.generate(job["prompt"], a["provider_request_id"])
    except Exception:
        with store.transaction(True) as db:
            write(db, guarded(db, job), UNKNOWN)
        return
    with store.transaction(True) as db:
        j = guarded(db, job)
        j.update(receipt=receipt, receipt_digest=sha(encode(receipt)))
        db.execute(
            "UPDATE style_jobs SET body=? WHERE id=?",
            (encode(j), j["record"]["job_id"]),
        )
    with store.transaction(True) as db:
        settle(db, guarded(db, job))


def launch(store):
    def run():
        while True:
            time.sleep(1)
            try:
                tick(store, Synthetic())
            except Exception:
                print("style worker: transaction interrupted", flush=True)

    if enabled():
        threading.Thread(target=run, daemon=True).start()
