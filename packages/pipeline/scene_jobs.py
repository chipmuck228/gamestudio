import json
import threading
import time
from packages.domain import scenes
from packages.domain.styles import snapshot as style_snapshot
from packages.pipeline.core import encode, sha, uid, now, validate, require, Fault
from packages.providers import scene as provider

UNKNOWN = "unknown_outcome"
LEGAL = {
    "queued": {"running", "paused", "cancelled", "superseded"},
    "paused": {"queued", "cancelled", "superseded"},
    "running": {"succeeded", "failed", "superseded", "cancelled", UNKNOWN},
    UNKNOWN: {"failed", "superseded", "cancelled"},
}


def jobs(db, pid=None):
    sql = "SELECT body FROM scene_jobs"
    rows = db.execute(sql) if pid is None else db.execute(sql + " WHERE pid=?", (pid,))
    return [json.loads(row[0]) for row in rows]


def write(db, j, status):
    r = j["record"]
    old = r["status"]
    require(status in LEGAL.get(r["status"], ()), "transition", 409)
    r.update(status=status, row_version=r["row_version"] + 1, updated_at=now())
    if r["active_attempt_id"] and status != "running":
        r["attempts"][-1].update(
            finished_at=now(),
            result="lost" if status == "superseded" else status,
        )
        r["active_attempt_id"] = None
    j["audit"].append([now(), old, status])
    validate(r)
    db.execute("UPDATE scene_jobs SET body=? WHERE id=?", (encode(j), r["job_id"]))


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
        require(
            p["action"] in ("pause", "resume", "cancel")
            and (
                j["record"]["status"] in ("queued", "paused")
                or (p["action"] == "cancel" and j["record"]["status"] == UNKNOWN)
            ),
            "transition",
            409,
        )
        j["audit"].append([now(), "local", p["reason"]])
        write(db, j, {"pause": "paused", "resume": "queued", "cancel": "cancelled"}[p["action"]])
        return {}
    require(body["command"] == "generate_scene" and provider.enabled(), "blocked", 409)
    style = style_snapshot(db, pid)["current"]
    require(p["style_ref"] == style, "style", 409)
    require(not p["source_artifacts"] and p["brief"].strip() and p["prompt_overrides"] is None)
    s = scenes.snapshot(db, pid)
    style_payload = next(
        x["record"]["payload"]
        for x in style_snapshot(db, pid)["history"]
        if x["ref"] == style
    )
    prompt = provider.prompt(style_payload, p["brief"])
    jid = uid()
    r = dict(
        schema_version="0.1",
        job_id=jid,
        project_id=pid,
        job_type="generate_scene",
        subject_id=uid(),
        input_refs=[style],
        depends_on=[],
        idempotency_key=sha(encode([pid, token, p["brief"], style])),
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
        provider="synthetic",
        model="fixture-scene-v1",
        brief=p["brief"],
        style_ref=style,
        positive=prompt["positive"],
        negative=prompt["negative"],
        composition=prompt["composition"],
        audit=[[now(), "local", "queued"]],
    )
    db.execute("INSERT INTO scene_jobs VALUES(?,?,?)", (jid, pid, encode(j)))
    return dict(job_id=jid)


def valid(db, r):
    pid = r["project_id"]
    style = style_snapshot(db, pid)["current"]
    return bool(
        db.execute("SELECT 1 FROM projects WHERE project_id=? AND archived=0", (pid,)).fetchone()
        and style
        and r["input_refs"] == [style]
    )


def claim(db):
    for j in jobs(db):
        r = j["record"]
        if r["status"] == "running" and r["attempts"][-1]["lease_expires_at"] <= now():
            write(db, j, UNKNOWN)
        elif r["status"] == "queued":
            if not provider.enabled() or not valid(db, r):
                write(db, j, "superseded")
                continue
            require(not r["attempts"], "intent")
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
            write(db, j, "running")
            return j


def guarded(db, job):
    r = job["record"]
    j = json.loads(
        db.execute("SELECT body FROM scene_jobs WHERE id=?", (r["job_id"],)).fetchone()[0]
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


def tick(store):
    with store.transaction(True) as db:
        job = claim(db)
    if not job:
        return
    try:
        out = provider.synthetic(job)
    except Exception:
        with store.transaction(True) as db:
            write(db, guarded(db, job), UNKNOWN)
        return
    with store.transaction(True) as db:
        j = guarded(db, job)
        pid = j["record"]["project_id"]
        rel = f"projects/{pid}/scenes/{out['sha256']}.png"
        path = store.files / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(out["data"])
        tmp.replace(path)
        artifact = dict(
            role="scene_image",
            relative_path=rel,
            sha256=out["sha256"],
            bytes=out["bytes"],
            mime=out["mime"],
            width_px=out["width_px"],
            height_px=out["height_px"],
        )
        db.execute(
            "INSERT OR REPLACE INTO receipts VALUES(?,?,?,?,?)",
            (
                "local",
                f"scenes/{pid}/uploads",
                out["sha256"],
                sha(out["data"]),
                encode(artifact),
            ),
        )
        scene = dict(
            style=j["style_ref"],
            title="合成测试 · " + j["brief"][:24],
            prompt=j["positive"],
            negative_prompt=j["negative"],
            image={k: artifact[k] for k in ("role", "relative_path", "sha256", "bytes", "mime")},
            width_px=out["width_px"],
            height_px=out["height_px"],
            provenance=dict(
                source_type="procedural",
                source_label="synthetic/test",
                rights="owned",
                evidence=[],
                provider="synthetic",
                model="fixture-scene-v1",
                prompt_sha256=sha(j["positive"].encode()),
            ),
        )
        try:
            s = scenes.snapshot(db, pid)
            ref = scenes.save(db, pid, s, scene, style_ref=j["style_ref"])
            j["record"]["output_refs"] = [ref]
            write(db, j, "succeeded")
        except Fault as e:
            write(db, j, "superseded" if e.code in ("style", "stale") else "failed")


def launch(store):
    def run():
        while True:
            time.sleep(1)
            try:
                tick(store)
            except Exception:
                print("scene worker: transaction interrupted", flush=True)

    threading.Thread(target=run, daemon=True).start()
