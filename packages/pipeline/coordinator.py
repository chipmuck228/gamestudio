import os, time, json, logging, threading
from .core import (
    Chain,
    uid,
    Fault,
    require,
    now,
    encode,
    sha,
    safe,
    put,
    read,
    validate,
    artifact,
)
from .jobs import claim, guard, current, finish, remaining
from .worker import build, REGISTRY


def commit_model(c, j, root, stats, files):
    r = j["record"]
    a = r["attempts"][-1]
    for file in files:
        c.blob(file, read(safe(root, "output", file["relative_path"]), file["sha256"]))
    log = read(root / "build.log")
    a["log"] = artifact("build.log", log, "log", "text/plain")
    result = dict(
        schema_version="0.1",
        job_id=r["job_id"],
        attempt_id=a["attempt_id"],
        fence=a["fence"],
        job_type="build",
        status="succeeded",
        output_artifacts=files,
        safe_log=None,
        tool_fingerprint=sha(encode(REGISTRY)),
        provider_request_id=None,
        cost_usage=None,
        error=None,
        metrics=[dict(name="triangles", value=stats["triangles"], unit="faces")],
    )
    validate(result, "worker-policy")
    put(root / "result.json", encode(result))
    parent = j["base"]
    payload = dict(
        asset_id="P05",
        spec=c.h["asset_spec"],
        plan=c.h["model_plan"],
        build_job_id=r["job_id"],
        attempt_id=a["attempt_id"],
        origin="manual_edit" if j["extra"] else "generated",
        parent_model=parent,
        artifacts=files,
        builder_fingerprint=result["tool_fingerprint"],
        manual_note=j["extra"]["note"] if j["extra"] else None,
    )
    ref = c.add(
        "asset_revision", payload, r["input_refs"] + ([parent] if parent else [])
    )
    r["output_refs"] = [ref]
    for k in ["asset_revision", "release_candidate"]:
        c.s["reviews"].pop(k, None)
    c.s["stats"] = stats
    from .qa import reports

    for slot, report in reports(ref, stats, files, c.payload("asset_spec")):
        r["output_refs"].append(c.add("qa_report", report, [ref], slot))
    j["log"] = [
        line[:180]
        for line in log.decode(errors="replace").splitlines()
        if "/" not in line and "\\" not in line
    ][-16:]


def stopped(j):
    # A recycled PID or an inaccessible group is ambiguous. Wait; never adopt it.
    launch = j.get("launch", {})
    r = j["record"]
    if (
        launch.get("attempt") != r["active_attempt_id"]
        or launch.get("fence") != r["attempts"][-1]["fence"]
    ):
        return False
    if launch.get("phase") in ("claimed", "starting"):
        # No permission byte can have been sent in either durable state.
        return j["process"] is None
    pid = j["process"]
    if (
        not launch.get("token")
        or launch.get("phase") != "registered"
        or not isinstance(pid, int)
        or pid <= 1
        or launch.get("pgid") != pid
    ):
        return False
    try:
        os.killpg(pid, 0)
    except ProcessLookupError:
        return True
    except OSError:
        pass
    return False


def acquire(store):
    with store.transaction(True) as db:
        if db.execute("select 1 from intents where state='PREPARED'").fetchone():
            return
        projects = [
            Chain(store, db, pid) for (pid,) in db.execute("select pid from pilot")
        ]
        # Check every old owner before dispatching any project.
        for c in projects:
            for j in c.s["jobs"].values():
                r = j["record"]
                if r["status"] not in ("running", "cancel_requested"):
                    continue
                if r["attempts"][-1]["lease_expires_at"] > now() or not stopped(j):
                    return
                if r["job_type"] == "publish" and any(
                    json.loads(row[0]).get("jid") == r["job_id"]
                    for row in db.execute(
                        "select body from intents where pid=? and state='QUARANTINE'",
                        (c.pid,),
                    )
                ):
                    finish(
                        c,
                        j,
                        "cancelled" if r["status"] == "cancel_requested" else "failed",
                        "quarantine",
                    )
                    c.save()
                    continue
                status = (
                    j["stop"]
                    if r["status"] == "cancel_requested"
                    else ("retry_wait" if remaining(r) > 0 else "failed")
                )
                finish(c, j, status, "lease_lost")
                c.save()
        for c in projects:
            for jid, j in c.s["jobs"].items():
                r = j["record"]
                if r["status"] not in ("queued", "retry_wait"):
                    continue
                a = claim(c, j)
                if a or r["status"] in ("superseded", "cancelled"):
                    c.save()
                if a:
                    return c.pid, jid, a


def pulses(store, pid, jid, a):
    def heartbeat(process):
        with store.transaction(True) as db:
            c = Chain(store, db, pid)
            j = c.s["jobs"][jid]
            guard(c, j, a)
            launch = j["launch"]
            if process is None:
                launch.update(phase="starting", pgid=None, token=uid())
            elif launch["phase"] == "starting":
                launch.update(phase="registered", pgid=process)
                c.event("registered", a["attempt_id"], dict(launch))
            else:
                require(
                    launch["phase"] == "registered" and launch["pgid"] == process,
                    "fenced",
                    409,
                )
            j["process"] = process
            j["log"] = [launch["phase"] + " · " + now()]
            j["record"]["attempts"][-1]["lease_expires_at"] = now(30)
            c.save()

    heartbeat.starting = lambda: heartbeat(None)
    return heartbeat


def work(store, pid, jid, a):
    heartbeat = pulses(store, pid, jid, a)
    try:
        with store.transaction() as db:
            c = Chain(store, db, pid)
            j = c.s["jobs"][jid]
            r = j["record"]
            guard(c, j, a)
            root = safe(c.dir, "jobs", jid, a["attempt_id"])
            plan = c.payload("model_plan")
            spec = c.payload("asset_spec")
            manual = c.blob(j["extra"]["artifact_ref"]) if j["extra"] else None
        if r["job_type"] == "build":
            stats, files = build(root, plan, spec, heartbeat, manual, j)
        elif r["job_type"] == "publish":
            from .release import prepare_intent

            prepare_intent(store, pid, jid, a)
            from .release import recover

            recover(store)
            return
        with store.transaction(True) as db:
            c = Chain(store, db, pid)
            j = c.s["jobs"][jid]
            guard(c, j, a)
            if r["job_type"] == "build":
                commit_model(c, j, root, stats, files)
            else:
                from .release import prepare

                require(r["job_type"] == "release_prepare")
                j["record"]["output_refs"] = [prepare(c)]
            guard_time = j["record"]["attempts"][-1]["lease_expires_at"]
            require(guard_time > now(), "fenced")
            finish(c, j, "succeeded")
            c.save()
    except Exception as e:
        logging.exception("pilot attempt failed")
        with store.transaction(True) as db:
            c = Chain(store, db, pid)
            j = c.s["jobs"][jid]
            r = j["record"]
            if (
                r["active_attempt_id"] != a["attempt_id"]
                or r["attempts"][-1]["fence"] != a["fence"]
            ):
                return
            if (
                r["job_type"] == "publish"
                and db.execute(
                    "select 1 from intents where pid=? and state='PREPARED'", (pid,)
                ).fetchone()
            ):
                return
            code = e.code if isinstance(e, Fault) else "worker_failure"
            j["log"] = [code]
            status = (
                "retry_wait"
                if code in ("worker_exit", "timeout") and remaining(r) > 0
                else "failed"
            )
            if r["status"] == "cancel_requested":
                status = j["stop"]
            elif not current(c, j):
                status = "superseded"
            finish(c, j, status, code)
            c.save()


def launch(store):
    def loop():
        from .release import recover

        while True:
            try:
                recover(store)
                task = acquire(store)
                if task:
                    work(store, *task)
            except Exception:
                logging.exception("Coordinator")
            time.sleep(0.5)

    threading.Thread(target=loop, daemon=True).start()
