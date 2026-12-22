import json, time, threading
from packages.providers.openai_http import OpenAI,policy,params,cost,quote
from .core import require, encode, sha, uid, now, validate, Fault
from packages.domain.styles import snapshot, save
from packages.providers.style import Synthetic, enabled, prompt, parse

UNKNOWN = "unknown_outcome"
BREACH = "budget_breach"
LEGAL = {
    "queued": {"running", "paused", "cancelled", "superseded"},
    "paused": {"queued", "cancelled", "superseded"},
    "running": {"succeeded", "failed", "superseded", "cancelled", UNKNOWN, BREACH},
    UNKNOWN: {"failed", "succeeded", "superseded", BREACH},
    BREACH: set(),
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
    if j.get("rates"):
        j.setdefault("hold", 0)
        if status == UNKNOWN:
            if j.get("settled"):
                j["hold"] = 0
                j["reserved"] = 0
            else:
                j["billing"] = "unknown"
                j["hold"] = j.get("reserved", 0)
                j["reserved"] = 0
                j["recovery"] = (
                    "receipt" if j.get("receipt_digest") else "external_invoice"
                )
        elif status in ("cancelled", "superseded") and not r["attempts"]:
            j["billing"] = "not_sent"
            j["hold"] = 0
        elif status == "cancelled":
            j["billing"] = "not_sent"
            j["hold"] = 0
    if status in ("cancelled", "superseded", "failed", "succeeded", BREACH):
        j["reserved"] = 0
    if r["active_attempt_id"] and status != "running":
        r["attempts"][-1].update(
            finished_at=now(),
            result=(
                "lost"
                if status == "superseded"
                else "failed"
                if status == BREACH
                else status
            ),
        )
        r["active_attempt_id"] = None
    j["audit"].append([now(), old, status])
    validate(r)
    db.execute("UPDATE style_jobs SET body=? WHERE id=?", (encode(j), r["job_id"]))


def risk(items):
    return sorted(j["record"]["job_id"] for j in items if j.get("rates") and j["record"]["status"]==UNKNOWN)


def blocking(items):
    return sorted(
        j["record"]["job_id"]
        for j in items
        if j.get("rates")
        and j["record"]["status"] == BREACH
        and j.get("billing") != "breach_acknowledged"
    )


def attention(items):
    return sorted(
        j["record"]["job_id"]
        for j in items
        if j.get("rates")
        and (
            j.get("reserved", 0) > 0
            or j.get("hold", 0) > 0
            or j["record"]["status"] in ("queued", "running", "paused", UNKNOWN)
            or (
                j["record"]["status"] == BREACH
                and j.get("billing") != "breach_acknowledged"
            )
        )
    )


def gate(db, j):
    require(j.get("rates"), "intent")
    require(policy() == j["rates"], "blocked")
    existing = jobs(db, j["record"]["project_id"])
    require(not blocking(existing), "budget_breach", 409)
    require(
        j["param_digest"] == sha(encode(params(j["model"], j["prompt"]))),
        "intent",
    )
    require(quote(j["rates"], j["prompt"])[1] == j["reserved"], "intent")
    occupied = sum(
        x.get("reserved", 0) + (x.get("hold") or 0) + (x.get("estimated_cost") or 0)
        for x in existing
        if x.get("rates")
    )
    require(
        j["reserved"] <= j["rates"]["single"]
        and occupied <= j["rates"]["project"],
        "budget",
    )


def command(db, pid, path, body, token, confirmation=""):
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
        if p["action"] == "acknowledge":
            require(j["record"]["status"] == BREACH, "breach", 409)
            j["record"]["row_version"] += 1
            j["record"]["updated_at"] = now()
            j["billing"] = "breach_acknowledged"
            db.execute(
                "UPDATE style_jobs SET body=? WHERE id=?",
                (encode(j), j["record"]["job_id"]),
            )
            return {}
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
        len(existing) < 20 and sum(bool(x["reserved"]) for x in existing) < 2, "budget", 409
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
    rates=policy()
    if rates:
        require(not blocking(existing), "budget_breach", 409)
        pending=risk(existing)
        require(confirmation=="paid:"+str(s["version"])+":"+rates["version"]+":"+",".join(pending),"paid_confirmation",409)
        estimate,maximum=quote(rates,text)
        occupied=sum(
            x.get("reserved",0)+(x.get("hold") or 0)+(x.get("estimated_cost") or 0)
            for x in existing if x.get("rates")
        )
        require(maximum<=rates["single"] and occupied+maximum<=rates["project"],"budget",409)
        j.update(provider="openai",model=rates["model"],rates=rates,estimated_input=estimate,
            maximum=maximum,reserved=maximum,hold=0,estimated_cost=None,bill=None,billing="reserved",
            client_id=uid(),param_digest=sha(encode(params(rates["model"],text))),risk_ack=pending)
        j["audit"].append([now(),"local",confirmation])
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
            if j.get("rates") and r["status"]=="running":
                j["stale"]=True
                db.execute("UPDATE style_jobs SET body=? WHERE id=?",(encode(j),r["job_id"]))
            else:
                write(db, j, "superseded")


def claim(db):
    for j in jobs(db):
        r = j["record"]
        if r["status"] == "running" and r["attempts"][-1]["lease_expires_at"] <= now():
            if j.get("receipt_digest") and j.get("settled"):
                r["error_code"] = "expired_attempt"
                write(db, j, "failed")
            else:
                write(db, j, UNKNOWN)
        elif r["status"] == "queued":
            if not enabled() or (j.get("rates") != policy()):
                continue
            if j.get("rates"):
                try:
                    gate(db, j)
                except Fault:
                    write(db, j, "cancelled")
                    continue
                if risk(jobs(db, r["project_id"])) != j["risk_ack"]:
                    write(db, j, "cancelled")
                    continue
            if not valid(db, r):
                write(db, j, "superseded")
                continue
            require(
                not r["attempts"] and sha(j["prompt"].encode()) == j["digest"], "intent"
            )
            a = dict(
                attempt_id=uid(),
                fence=1,
                worker_id="openai" if j.get("rates") else "synthetic",
                started_at=now(),
                finished_at=None,
                lease_expires_at=now(30),
                result="running",
                error_code=None,
                provider_request_id=None if j.get("rates") else uid(),
                log=None,
            )
            r["attempts"].append(a)
            r["active_attempt_id"] = a["attempt_id"]
            j["sending"] = True
            write(db, j, "running")
            return j


def read_job(db, jid):
    row = db.execute("SELECT body FROM style_jobs WHERE id=?", (jid,)).fetchone()
    require(row, "missing", 404)
    return json.loads(row[0])


def same_attempt(a, b):
    return len(a) == len(b) and all(
        x["attempt_id"] == y["attempt_id"] and x.get("fence") == y.get("fence")
        for x, y in zip(a, b)
    )


def record_receipt(db, claimed, receipt):
    j = read_job(db, claimed["record"]["job_id"])
    r = j["record"]
    require(same_attempt(r["attempts"], claimed["record"]["attempts"]), "receipt", 409)
    digest = sha(encode(receipt))
    if j.get("receipt_digest"):
        require(digest == j["receipt_digest"], "receipt_conflict", 409)
        return j
    require(r["status"] in ("running", UNKNOWN), "receipt", 409)
    if j.get("rates"):
        require(receipt["request_id"] == j["client_id"], "receipt", 409)
        r["attempts"][-1]["provider_request_id"] = receipt["trace"]
    else:
        require(
            receipt["request_id"] == r["attempts"][-1]["provider_request_id"],
            "receipt",
            409,
        )
    j["receipt"] = receipt
    j["receipt_digest"] = digest
    db.execute("UPDATE style_jobs SET body=? WHERE id=?", (encode(j), r["job_id"]))
    return j


def settle_receipt(db, job):
    j = read_job(db, job["record"]["job_id"])
    r = j["record"]
    receipt = j.get("receipt")
    require(receipt is not None, "no_receipt", 409)
    require(sha(encode(receipt)) == j["receipt_digest"], "receipt", 409)
    if j.get("rates"):
        require(
            receipt["request_id"] == j["client_id"]
            and receipt["trace"] == r["attempts"][-1]["provider_request_id"],
            "receipt",
            409,
        )
        if j.get("settled"):
            return j
        try:
            estimate = cost(j["rates"], receipt["usage"])
        except Fault:
            r["error_code"] = "invalid_usage"
            if r["status"] == UNKNOWN:
                db.execute(
                    "UPDATE style_jobs SET body=? WHERE id=?", (encode(j), r["job_id"])
                )
                return j
            write(db, j, UNKNOWN)
            return j
        usage = receipt["usage"]
        if usage["input"] > j.get("estimated_input", 0) or estimate > j["maximum"]:
            r["error_code"] = "budget_breach"
            j.update(
                settled=True,
                estimated_cost=estimate,
                billing="breach",
                hold=0,
                breach=dict(
                    maximum=j["maximum"],
                    estimate=estimate,
                    input=usage["input"],
                    output=usage["output"],
                ),
            )
            write(db, j, BREACH)
            return j
        j.update(
            settled=True,
            estimated_cost=estimate,
            billing="pending_invoice",
            hold=0,
            usage=usage,
            completion=receipt.get("completion"),
        )
        db.execute("UPDATE style_jobs SET body=? WHERE id=?", (encode(j), r["job_id"]))
        return j
    require(
        receipt["request_id"] == r["attempts"][-1]["provider_request_id"]
        and receipt["actual"] == 0,
        "receipt",
        409,
    )
    j["actual"] = 0
    db.execute("UPDATE style_jobs SET body=? WHERE id=?", (encode(j), r["job_id"]))
    return j


def commit_output(db, job):
    try:
        j = guarded(db, job)
    except Fault:
        j = read_job(db, job["record"]["job_id"])
        if j["record"]["status"] in ("running", UNKNOWN):
            if j.get("rates") and not j.get("settled"):
                return
            j["record"]["error_code"] = "expired_attempt"
            write(db, j, "failed")
        return
    if j.get("rates") and not j.get("settled"):
        return
    r = j["record"]
    if j.get("stale") or not valid(db, r):
        write(db, j, "superseded")
        return
    try:
        profile = parse(j["receipt"]["content"])
    except (Fault, ValueError, TypeError, OverflowError, RecursionError, AttributeError, KeyError):
        r["error_code"] = "invalid_output"
        write(db, j, "failed")
        return
    pid = r["project_id"]
    save(db, pid, snapshot(db, pid), profile)
    r["output_refs"] = [snapshot(db, pid)["history"][-1]["ref"]]
    write(db, j, "succeeded")


def settle(db, j):
    settle_receipt(db, j)
    commit_output(db, j)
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
        and same_attempt(current["attempts"], r["attempts"])
        and current["attempts"][-1]["lease_expires_at"] > now(),
        "fenced",
        409,
    )
    return j


def tick(store, provider=None):
    with store.transaction(True) as db:
        job = claim(db)
    if not job:
        return
    a = job["record"]["attempts"][-1]
    if job.get("rates"):
        try:
            with store.transaction() as db:
                gate(db, read_job(db, job["record"]["job_id"]))
        except Fault as e:
            with store.transaction(True) as db:
                j = guarded(db, job)
                j["record"]["attempts"][-1]["error_code"] = e.code
                j["billing"] = "not_sent"
                j["hold"] = 0
                write(db, j, "cancelled")
            return
        provider = provider or OpenAI(job["model"])
    else:
        provider = provider or Synthetic()
    try:
        receipt = provider.generate(
            job["prompt"], job.get("client_id") or a["provider_request_id"]
        )
    except Fault as e:
        with store.transaction(True) as db:
            j = guarded(db, job)
            if job.get("rates"):
                j["record"]["attempts"][-1]["error_code"] = e.code
                if getattr(e, "trace", None):
                    j["record"]["attempts"][-1]["provider_request_id"] = e.trace
            if getattr(e, "charge", None) == "none":
                if job.get("rates"):
                    j["billing"] = "not_sent"
                    j["hold"] = 0
                write(db, j, "failed")
            else:
                write(
                    db,
                    j,
                    "cancelled" if e.code == "blocked" else UNKNOWN,
                )
        return
    except Exception:
        with store.transaction(True) as db:
            write(db, guarded(db, job), UNKNOWN)
        return
    if job.get("rates"):
        with store.transaction(True) as db:
            record_receipt(db, job, receipt)
        with store.transaction(True) as db:
            settle_receipt(db, job)
        with store.transaction(True) as db:
            commit_output(db, job)
    else:
        with store.transaction(True) as db:
            j = guarded(db, job)
            j.update(receipt=receipt, receipt_digest=sha(encode(receipt)))
            db.execute(
                "UPDATE style_jobs SET body=? WHERE id=?",
                (encode(j), j["record"]["job_id"]),
            )
        with store.transaction(True) as db:
            settle(db, job)


def launch(store):
    def run():
        while True:
            time.sleep(1)
            try:
                tick(store)
            except Exception:
                print("style worker: transaction interrupted", flush=True)

    threading.Thread(target=run, daemon=True).start()
