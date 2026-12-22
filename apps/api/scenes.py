import json
from fastapi import Header, Request, Response
from packages.domain import scenes
from packages.domain.images import sniff
from packages.domain.styles import snapshot as style_snapshot
from packages.pipeline import scene_jobs
from packages.pipeline.core import encode, sha, require, Fault
from packages.providers import scene as provider
from .service import get


def verify_artifact(store, pid, a):
    require(isinstance(a, dict), "image")
    rel = a.get("relative_path", "")
    require(rel.startswith(f"projects/{pid}/") and ".." not in rel, "image_path")
    path = (store.files / rel).resolve()
    require(path.is_relative_to(store.files.resolve()), "image_path")
    require(path.is_file(), "image_missing", 404)
    data = path.read_bytes()
    require(sha(data) == a.get("sha256") and len(data) == a.get("bytes"), "image_hash", 409)
    return data


def attach(app, store):
    base = "/api/v1/projects/{pid}/scenes"

    @app.get(base)
    def scenes_page(pid: str, request: Request):
        with store.transaction() as db:
            get(db, request.state.actor, pid)
            state = scenes.snapshot(db, pid)
            style = style_snapshot(db, pid)
            state["style"] = style
            for item in state["history"]:
                item["valid"] = scenes.valid(db, pid, item["ref"])
            state["current_valid"] = bool(
                state["current"] and scenes.valid(db, pid, state["current"])
            )
            return dict(
                state,
                jobs=[
                    {k: v for k, v in j.items() if k != "data"}
                    for j in scene_jobs.jobs(db, pid)
                ],
                mode=provider.mode(),
                hint=provider.hint(),
            )

    @app.get(base + "/current")
    def current(pid: str, request: Request):
        with store.transaction() as db:
            get(db, request.state.actor, pid)
            s = scenes.snapshot(db, pid)
            ref = s["current"]
            return ref if ref and scenes.valid(db, pid, ref) else None

    @app.get(base + "/artifacts/{sha256}/content")
    def artifact(pid: str, sha256: str, request: Request):
        with store.transaction() as db:
            get(db, request.state.actor, pid)
            s = scenes.snapshot(db, pid)
            for item in s["history"]:
                if item["record"].get("payload", {}).get("image", {}).get("sha256") == sha256:
                    a = item["record"]["payload"]["image"]
                    data = verify_artifact(store, pid, a)
                    return Response(
                        data,
                        media_type=a["mime"],
                        headers={
                            "X-Content-Type-Options": "nosniff",
                            "Cache-Control": "no-store",
                            "ETag": '"' + sha256 + '"',
                        },
                    )
        raise Fault(404, "missing")

    @app.post(base + "/upload")
    async def upload(
        pid: str,
        request: Request,
        token: str = Header(alias="Idempotency-Key", pattern=r"^[A-Za-z0-9_.-]{1,128}$"),
        mime: str = Header(alias="X-Artifact-Mime"),
    ):
        if request.headers.get("content-length", "0").isdigit():
            if int(request.headers["content-length"]) > 12 * 1024 * 1024:
                raise Fault(413, "too_large")
        data = await request.body()
        with store.transaction(True) as db:
            actor = request.state.actor
            get(db, actor, pid, True)
            key = (actor, "scenes/" + pid + "/uploads", token)
            hit = db.execute(
                "SELECT request,result FROM receipts WHERE actor=? AND scope=? AND token=?",
                key,
            ).fetchone()
            digest = sha(data)
            if hit:
                require(hit[0] == digest, "key_conflict", 409)
                return json.loads(hit[1])
            try:
                width, height = sniff(data, mime)
            except ValueError as e:
                raise Fault(422, "image_" + str(e))
            ext = { "image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp" }[mime]
            rel = f"projects/{pid}/scenes/{digest}{ext}"
            path = store.files / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".upload.tmp")
            tmp.write_bytes(data)
            tmp.replace(path)
            artifact = dict(
                role="scene_image",
                relative_path=rel,
                sha256=digest,
                bytes=len(data),
                mime=mime,
                width_px=width,
                height_px=height,
            )
            db.execute(
                "INSERT INTO receipts VALUES(?,?,?,?,?)",
                (*key, digest, encode(artifact)),
            )
            return artifact

    @app.post(base + "/{path}")
    def write(
        pid: str,
        path: str,
        body: dict,
        request: Request,
        token: str = Header(alias="Idempotency-Key", pattern=r"^[A-Za-z0-9_.-]{1,128}$"),
    ):
        with store.transaction(True) as db:
            actor = request.state.actor
            get(db, actor, pid, True)
            key = (actor, "scenes/" + pid, token)
            confirmation = request.headers.get("X-Confirm", "")
            digest = sha(encode([path, body, confirmation]))
            hit = db.execute(
                "SELECT request,result FROM receipts WHERE actor=? AND scope=? AND token=?",
                key,
            ).fetchone()
            if hit:
                require(hit[0] == digest, "key_conflict", 409)
                return json.loads(hit[1])
            if path == "generate":
                result = scene_jobs.command(db, pid, "generate", body, token, confirmation)
            elif path == "action":
                result = scene_jobs.command(db, pid, "action", body, token, confirmation)
            else:
                if path == "records":
                    verify_artifact(store, pid, body["payload"]["payload"]["image"])
                elif path in ("reviews", "select"):
                    target = body["payload"]["target_ref"]
                    s = scenes.snapshot(db, pid)
                    scene_payload = next(
                        x["record"]["payload"] for x in s["history"] if x["ref"] == target
                    )
                    verify_artifact(store, pid, scene_payload["image"])
                scenes.mutate(db, pid, actor, path, body, confirmation)
                state = scenes.snapshot(db, pid)
                result = dict(row_version=state["version"])
                if path == "records":
                    result["record_ref"] = state["history"][-1]["ref"]
            db.execute(
                "INSERT INTO receipts VALUES(?,?,?,?,?)",
                (*key, digest, encode(result)),
            )
            return result
