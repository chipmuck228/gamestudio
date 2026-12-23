import json
from fastapi import Header, Request, Response
from packages.domain import scenes
from packages.domain.images import MAX_BYTES, verify as verify_image
from packages.domain.styles import snapshot as style_snapshot
from packages.pipeline import scene_jobs
from packages.pipeline.core import encode, sha, require, validate, Fault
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


def registered_artifact(db, pid, sha256):
    row = db.execute(
        "SELECT result FROM receipts WHERE scope=? AND json_extract(result,'$.sha256')=? ORDER BY rowid DESC LIMIT 1",
        (f"scenes/{pid}/uploads", sha256),
    ).fetchone()
    require(row, "unregistered", 404)
    return json.loads(row[0])


def current_is_valid(db, store, pid, ref):
    if not ref or not scenes.valid(db, pid, ref):
        return False
    s = scenes.snapshot(db, pid)
    scene_payload = next(
        (x["record"]["payload"] for x in s["history"] if x["ref"] == ref), None
    )
    if scene_payload is None:
        return False
    try:
        verify_artifact(store, pid, scene_payload["image"])
        return True
    except Fault:
        return False


def attach(app, store):
    base = "/api/v1/projects/{pid}/scenes"

    @app.get(base)
    def scenes_page(pid: str, request: Request):
        with store.transaction() as db:
            get(db, request.state.actor, pid)
            state = scenes.snapshot(db, pid)
            style = style_snapshot(db, pid)
            state["style"] = style
            if style.get("current"):
                key = json.dumps(style["current"], sort_keys=True)
                state["current"] = state["selections"].get(key)
            else:
                state["current"] = None
            state["scoped_heads"] = {}
            if style.get("current"):
                for k, ref in state["heads"].items():
                    payload = next(
                        (x["record"]["payload"] for x in state["history"] if x["ref"] == ref),
                        None,
                    )
                    if payload and payload.get("style") == style["current"]:
                        state["scoped_heads"][k] = ref
            for item in state["history"]:
                if item["ref"]["kind"] != "scene_reference":
                    item["approved"] = False
                    item["valid"] = False
                    item["invalid_reason"] = None
                    continue
                ap = scenes.approved(db, pid, item["ref"])
                st = scenes.style_ok(db, pid, item["ref"])
                try:
                    verify_artifact(store, pid, item["record"]["payload"]["image"])
                    image_ok = True
                except Fault:
                    image_ok = False
                item["approved"] = ap
                item["valid"] = ap and st and image_ok
                item["invalid_reason"] = None if item["valid"] else (
                    "image" if ap and st else ("style" if ap and not st else None)
                )
            state["current_valid"] = current_is_valid(db, store, pid, state["current"])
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
            style = style_snapshot(db, pid)
            key = json.dumps(style["current"], sort_keys=True) if style.get("current") else None
            ref = s["selections"].get(key) if key else None
            return ref if current_is_valid(db, store, pid, ref) else None

    @app.get(base + "/artifacts/{sha256}/content")
    def artifact(pid: str, sha256: str, request: Request):
        with store.transaction() as db:
            get(db, request.state.actor, pid)
            a = registered_artifact(db, pid, sha256)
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
        chunks = []
        total = 0
        async for chunk in request.stream():
            total += len(chunk)
            if total > MAX_BYTES:
                raise Fault(413, "too_large")
            chunks.append(chunk)
        data = b"".join(chunks)
        with store.transaction(True) as db:
            actor = request.state.actor
            get(db, actor, pid, True)
            key = (actor, "scenes/" + pid + "/uploads", token)
            request_digest = sha(data + b"\x00" + mime.encode())
            hit = db.execute(
                "SELECT request,result FROM receipts WHERE actor=? AND scope=? AND token=?",
                key,
            ).fetchone()
            digest = sha(data)
            if hit:
                require(hit[0] == request_digest, "key_conflict", 409)
                return json.loads(hit[1])
            try:
                mime, width, height = verify_image(data, mime)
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
                (*key, request_digest, encode(artifact)),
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
                if path in ("records", "reviews"):
                    validate(body, "api-commands")
                if path == "records":
                    client_art = body["payload"]["payload"]["image"]
                    reg = registered_artifact(db, pid, client_art.get("sha256"))
                    require(
                        {k: client_art.get(k) for k in ("role", "relative_path", "sha256", "bytes", "mime")}
                        == {k: reg.get(k) for k in ("role", "relative_path", "sha256", "bytes", "mime")},
                        "forged_image",
                        409,
                    )
                    verify_artifact(store, pid, reg)
                    body["payload"]["payload"]["width_px"] = reg["width_px"]
                    body["payload"]["payload"]["height_px"] = reg["height_px"]
                elif path == "select" or (path == "reviews" and body["payload"]["decision"] == "approve"):
                    require(
                        isinstance(body.get("payload"), dict)
                        and isinstance(body["payload"].get("target_ref"), dict),
                        "selection",
                        422,
                    )
                    target = body["payload"]["target_ref"]
                    require(target.get("kind") == "scene_reference", "kind", 422)
                    s = scenes.snapshot(db, pid)
                    scene_payload = next(
                        (x["record"]["payload"] for x in s["history"] if x["ref"] == target),
                        None,
                    )
                    require(scene_payload is not None, "missing", 404)
                    reg = registered_artifact(db, pid, scene_payload["image"]["sha256"])
                    verify_artifact(store, pid, reg)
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
