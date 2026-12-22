import json, time, threading
from packages.providers.openai_http import OpenAI,policy,params,cost,quote
from .core import require, encode, sha, uid, now, validate, Fault
from packages.domain.styles import snapshot, save
from packages.providers.style import Synthetic, enabled, prompt, parse

UNKNOWN = "unknown_outcome"
LEGAL = {
    "queued": {"running", "paused", "cancelled", "superseded"},
    "paused": {"queued", "cancelled", "superseded"},
    "running": {"succeeded", "failed", "superseded", "cancelled", UNKNOWN},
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
    if j.get("rates"):
        j.setdefault("hold", 0)
        if status == UNKNOWN:
            j["billing"] = "unknown"
            j["hold"] = j.get("reserved", 0)
            j["reserved"] = 0
        elif status in ("cancelled", "superseded") and not r["attempts"]:
            j["billing"] = "not_sent"
            j["hold"] = 0
        elif status == "cancelled":
            j["billing"] = "not_sent"
            j["hold"] = 0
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


def risk(items):
    return sorted(j["record"]["job_id"] for j in items if j.get("rates") and j["record"]["status"]==UNKNOWN)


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
            write(db, j, UNKNOWN)
        elif r["status"] == "queued":
            if not enabled() or (j.get("rates") != policy()):
                continue
            if j.get("rates"):
                if risk(jobs(db,r["project_id"]))!=j["risk_ack"]:
                    write(db,j,"cancelled")
                    continue
                require(j["param_digest"]==sha(encode(params(j["model"],j["prompt"]))) and
                        quote(j["rates"],j["prompt"])[1]==j["reserved"],"intent")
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


def settle(db, j):
    r = j["record"]
    receipt = j["receipt"]
    require(sha(encode(receipt))==j["receipt_digest"],"receipt",409)
    if j.get("rates"):
        require(receipt["request_id"]==j["client_id"] and receipt["trace"]==r["attempts"][-1]["provider_request_id"],"receipt",409)
        estimate=cost(j["rates"],receipt["usage"])
        j.update(estimated_cost=estimate,billing="pending_invoice",hold=0,usage=receipt["usage"],completion=receipt["completion"])
    else:
        require(receipt["request_id"]==r["attempts"][-1]["provider_request_id"] and receipt["actual"]==0,"receipt",409)
        j["actual"]=0
    if j.get("stale") or not valid(db,r):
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


def tick(store, provider=None):
    with store.transaction(True) as db:
        job = claim(db)
    if not job:
        return
    a = job["record"]["attempts"][-1]
    try:
        if job.get("rates"):
            require(policy()==job["rates"],"blocked")
            provider=provider or OpenAI(job["model"])
        else:
            provider=provider or Synthetic()
        receipt=provider.generate(job["prompt"],job.get("client_id") or a["provider_request_id"])
        if job.get("rates"):
            cost(job["rates"],receipt["usage"])
    except Fault as e:
        with store.transaction(True) as db:
            write(
                db,
                guarded(db, job),
                "cancelled" if e.code == "blocked" else UNKNOWN,
            )
        return
    except Exception:
        with store.transaction(True) as db:
            write(db, guarded(db, job), UNKNOWN)
        return
    with store.transaction(True) as db:
        j = guarded(db, job)
        if job.get("rates"):
            j["record"]["attempts"][-1]["provider_request_id"]=receipt["trace"]
            job["record"]["attempts"][-1]["provider_request_id"]=receipt["trace"]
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
                tick(store)
            except Exception:
                print("style worker: transaction interrupted", flush=True)

    threading.Thread(target=run, daemon=True).start()
