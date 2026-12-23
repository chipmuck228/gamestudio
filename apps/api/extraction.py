import json
from fastapi import Header, Request
from packages.domain import extraction
from packages.domain import scenes as scenes_domain
from packages.domain.scenes import snapshot as scene_snapshot
from packages.domain.styles import snapshot as style_snapshot
from packages.pipeline.core import encode, sha, require, Fault
from .service import get
from .scenes import verify_artifact


def resolve_context(db, store, pid):
    style = style_snapshot(db, pid).get("current")
    scene = scenes_domain.current_ref(db, pid)
    require(style and scene, "context", 409)
    s = scenes_domain.snapshot(db, pid)
    scene_payload = next(
        (x["record"]["payload"] for x in s["history"] if x["ref"] == scene), None
    )
    require(scene_payload is not None, "context", 409)
    verify_artifact(store, pid, scene_payload["image"])
    return style, scene, scene_payload


def attach(app, store):
    base = "/api/v1/projects/{pid}/extraction"

    @app.get(base)
    def page(pid: str, request: Request):
        with store.transaction() as db:
            get(db, request.state.actor, pid)
            s = extraction.snapshot(db, pid)
            style, scene, _ = resolve_context(db, store, pid)
            s["scene"] = scene_snapshot(db, pid)
            s["style"] = style_snapshot(db, pid)
            s["current_style"] = style
            s["current_scene"] = scene
            return s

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
            key = (actor, "extraction/" + pid, token)
            confirmation = request.headers.get("X-Confirm", "")
            digest = sha(encode([path, body, confirmation]))
            hit = db.execute(
                "SELECT request,result FROM receipts WHERE actor=? AND scope=? AND token=?",
                key,
            ).fetchone()
            if hit:
                require(hit[0] == digest, "key_conflict", 409)
                return json.loads(hit[1])
            style, scene, _ = resolve_context(db, store, pid)
            context = dict(style=style, scene=scene)
            if path in ("records", "reviews"):
                extraction.mutate(db, pid, actor, path, body, confirmation, context)
                state = extraction.snapshot(db, pid)
                result = dict(row_version=state["version"])
                if path == "records":
                    result["record_ref"] = state["history"][-1]["ref"]
            else:
                raise Fault(404, "missing")
            db.execute(
                "INSERT INTO receipts VALUES(?,?,?,?,?)",
                (*key, digest, encode(result)),
            )
            return result
