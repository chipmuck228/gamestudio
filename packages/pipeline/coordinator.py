import os, time, json, logging, threading
from .core import (
    Chain,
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
from .jobs import claim, guard, current, finish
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
    for slot, kind, codes in [
        (
            "technical",
            "technical",
            [
                "FILE_SET",
                "COMPONENTS",
                "GEOMETRY",
                "DIMENSIONS",
                "ORIGIN",
                "TRANSFORM",
                "MATERIAL_UV",
                "LOD",
                "GLB_ROUNDTRIP",
            ],
        ),
        ("godot", "godot_smoke", ["GODOT_SMOKE", "COLLISION"]),
    ]:
        data = stats if slot == "technical" else stats["godot"]
        blocked = "blocked" in data
        checks = [
            dict(
                code=code,
                result="not_applicable"
                if code == "LOD"
                else "fail"
                if blocked
                else "pass",
                severity="advisory" if code == "LOD" else "blocking",
                observed=json.dumps(data),
                expected="P05 spec and self-contained static mesh",
                evidence=[files[3]],
            )
            for code in codes
        ]
        report = dict(
            target=ref,
            qa_kind=kind,
            tool_version=data.get("version", "unavailable"),
            checks=checks,
            summary="blocked" if blocked else "passed",
        )
        r["output_refs"].append(c.add("qa_report", report, [ref], slot))
    j["log"] = [
        line[:180]
        for line in log.decode(errors="replace").splitlines()
        if "/" not in line and "\\" not in line
    ][-16:]


def alive(pid):
    if pid is None:
        return False
    try:
        os.killpg(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def acquire(store):
    with store.transaction(True) as db:
        for (pid,) in db.execute("select pid from pilot"):
            c = Chain(store, db, pid)
            for jid, j in c.s["jobs"].items():
                r = j["record"]
                if r["status"] in ("running", "cancel_requested"):
                    if (
                        alive(j["process"])
                        or r["attempts"][-1]["lease_expires_at"] > now()
                    ):
                        return
                    finish(
                        c,
                        j,
                        j.get("stop", "retry_wait")
                        if r["status"] == "cancel_requested"
                        else ("retry_wait" if len(r["attempts"]) < 2 else "failed"),
                        "lease_lost",
                    )
                    c.save()
                if r["status"] not in ("queued", "retry_wait"):
                    continue
                a = claim(c, j)
                if not a:
                    if r["status"] == "superseded":
                        c.save()
                    continue
                c.save()
                return pid, jid, a


def work(store, pid, jid, a):
    def heartbeat(process):
        with store.transaction(True) as db:
            c = Chain(store, db, pid)
            j = c.s["jobs"][jid]
            guard(c, j, a)
            j["process"] = process
            j["log"] = ["Process active · " + now()]
            j["record"]["attempts"][-1]["lease_expires_at"] = now(30)
            c.save()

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
        with store.transaction(True) as db:
            c = Chain(store, db, pid)
            j = c.s["jobs"][jid]
            guard(c, j, a)
            if r["job_type"] == "build":
                commit_model(c, j, root, stats, files)
            else:
                from .release import prepare, register

                fn = prepare if r["job_type"] == "release_prepare" else register
                j["record"]["output_refs"] = [fn(c)]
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
            code = e.code if isinstance(e, Fault) else "worker_failure"
            j["log"] = [code]
            status = (
                "retry_wait"
                if code in ("worker_exit", "timeout") and len(r["attempts"]) < 2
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
