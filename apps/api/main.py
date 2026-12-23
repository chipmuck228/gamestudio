import os, re, secrets, shutil, subprocess, time
from pathlib import Path
from uuid import uuid4
from fastapi import FastAPI, Header, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException
from packages.contracts.web import Create, Rename, Record, Page, Tool
from packages.domain.project import Fault
from . import service, pairing


def probe(name):
    binary = (
        os.getenv(name.upper() + "_PATH")
        or shutil.which(name.lower())
        or f"/Applications/{name}.app/Contents/MacOS/{name}"
    )
    path = Path(binary)
    if path.is_absolute() and path.name.lower() == name.lower() and path.is_file():
        try:
            result = subprocess.run(
                [binary, "--version"],
                capture_output=True,
                timeout=4,
                text=True,
                env={"HOME": str(Path.home()), "PATH": "/usr/bin:/bin"},
            )
            if not result.returncode and result.stdout.strip():
                return Tool(
                    available=True,
                    path=binary,
                    version=result.stdout.splitlines()[0][:120],
                    reason=None,
                )
        except (OSError, subprocess.TimeoutExpired, UnicodeError):
            pass
        reason = "版本检测失败或超时"
    else:
        reason = "未找到可执行文件"
    return Tool(available=False, path=None, version=None, reason=reason)


def error(status, code):
    return JSONResponse(
        {
            "request_id": uuid4().hex,
            "error": {
                "code": code,
                "message": code,
                "retryable": status >= 500,
                "details": [],
            },
        },
        status_code=status,
    )


def build(store, port, coordinator=None):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    host = f"127.0.0.1:{port}"
    sessions = {}
    cookie = f"studio_{port}"
    pairing.issue(store.root)

    @app.exception_handler(Fault)
    async def fault(_, e):
        return error(e.status, e.code)

    @app.exception_handler(RequestValidationError)
    async def invalid(_, e):
        return error(422, "invalid")

    @app.exception_handler(HTTPException)
    async def http(_, e):
        return error(e.status_code, "http")

    @app.middleware("http")
    async def secure(req: Request, call_next):
        now = time.time()
        for sid in [key for key, session in sessions.items() if session[1] <= now]:
            del sessions[sid]
        h = req.headers
        path = req.url.path
        write = req.method not in ("GET", "HEAD")
        if (
            h.get("host") != host
            or (write or "origin" in h)
            and h.get("origin") != "http://" + host
        ):
            return error(403, "origin")
        if h.get("sec-fetch-site") in ("cross-site", "same-site"):
            return error(403, "origin")
        if path not in ("/", "/health", "/ready", "/pair") and not path.startswith(
            "/assets/"
        ):
            session = sessions.get(req.cookies.get(cookie))
            if not session or session[1] < time.time():
                return error(401, "session")
            req.state.actor, _, req.state.csrf = session
            if write and h.get("x-csrf-token") != session[2]:
                return error(403, "csrf")
        if path.startswith("/projects/") and not re.fullmatch(
            r"/projects/[A-Za-z][A-Za-z0-9_-]{1,79}", path
        ):
            return error(422, "project_id")
        if path.startswith("/projects"):
            keys = req.query_params.multi_items()
            allowed = (
                {"limit", "cursor"} if path == "/projects" and not write else set()
            )
            if len(keys) != len(req.query_params) or set(req.query_params) - allowed:
                return error(422, "query")
            if req.method == "DELETE" and await req.body():
                return error(422, "body")
        try:
            response = await call_next(req)
        except Exception:
            return error(500, "internal")
        response.headers.update(
            {
                "Cache-Control": "no-store",
                "X-Frame-Options": "DENY",
                "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'",
            }
        )
        return response

    @app.post("/pair")
    async def pair(response: Response, x_pair: str = Header()):
        if not pairing.consume(store.root, x_pair):
            raise Fault(401, "pair")
        sid, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(24)
        sessions[sid] = ("local", time.time() + 43200, csrf)
        response.set_cookie(
            cookie, sid, httponly=True, samesite="strict", max_age=43200
        )
        return {"csrf": csrf}

    @app.get("/session")
    def session(req: Request):
        return {"csrf": req.state.csrf}

    @app.get("/health")
    def health() -> dict[str, bool]:
        return {"alive": True}

    @app.get("/ready")
    def ready(response: Response):
        blockers = store.ready()
        if coordinator is not None and not coordinator():
            blockers.append("coordinator")
        if blockers:
            response.status_code = 503
        return {"ready": not blockers, "blockers": blockers}

    @app.get("/capabilities")
    def tools():
        from packages.providers.style import enabled,reason,mode,hint
        return dict(
            Blender=probe("Blender"),
            Godot=probe("Godot"),
            Style=Tool(available=enabled(),path=None,version=mode(),reason=reason()),
        )

    @app.get("/style/mode")
    def style_mode():
        from packages.providers.style import mode,hint
        return {"mode": mode(), "hint": hint()}

    @app.get("/api/v1/templates/styles")
    def style_templates():
        import json
        from pathlib import Path
        return json.loads(Path("packages/templates/styles.json").read_text())

    @app.get("/api/v1/templates/scenes")
    def scene_templates():
        import json
        from pathlib import Path
        return json.loads(Path("packages/templates/scenes.json").read_text())

    @app.get("/api/v1/ai/providers")
    def ai_providers():
        from packages.providers import ai
        return ai.all_status()

    @app.post("/api/v1/ai/providers/{name}")
    def ai_provider_save(name: str, body: dict, request: Request):
        from packages.providers import ai
        require_name = name in ai.PROVIDERS
        if not require_name:
            from packages.pipeline.core import Fault
            raise Fault(404, "missing")
        cfg = ai.load_config()
        entry = cfg.setdefault(name, {})
        if "api_key" in body and body["api_key"]:
            entry["api_key"] = body["api_key"]
        for kind in ("text", "vision", "image"):
            key = kind + "_model"
            if body.get(key):
                entry[key] = body[key]
        if "proxy" in body:
            entry["proxy"] = body["proxy"]
        cfg[name] = entry
        ai.save_config(cfg)
        return ai.status(name)

    @app.get("/projects")
    def projects(
        req: Request,
        limit: int = Query(20, ge=1, le=100),
        cursor: str | None = Query(None, min_length=1),
    ) -> Page:
        with store.transaction() as db:
            return service.page(db, req.state.actor, cursor, limit)

    def tagged(response, result):
        response.headers["ETag"] = f'"{result["row_version"]}"'
        return result

    @app.get("/projects/{pid}")
    def detail(pid: str, req: Request, response: Response) -> Record:
        with store.transaction() as db:
            return tagged(response, vars(service.get(db, req.state.actor, pid)))

    key = Header(alias="Idempotency-Key", pattern=r"^[a-zA-Z0-9_.-]{1,128}$")

    @app.post("/projects", status_code=201)
    def create(
        body: Create, req: Request, response: Response, token: str = key
    ) -> Record:
        return tagged(
            response,
            service.mutate(store, req.state.actor, "POST", token, body.model_dump()),
        )

    @app.patch("/projects/{pid}")
    def rename(
        pid: str, body: Rename, req: Request, response: Response, token: str = key
    ) -> Record:
        if (
            req.headers.get("if-match", f'"{body.expected_row_version}"')
            != f'"{body.expected_row_version}"'
        ):
            raise Fault(409, "stale")
        return tagged(
            response,
            service.mutate(
                store, req.state.actor, "PATCH", token, body.model_dump(), pid
            ),
        )

    @app.delete("/projects/{pid}", status_code=204)
    def archive(pid: str, req: Request, if_match: str = Header(), token: str = key):
        if (
            not re.fullmatch(r'"(0|[1-9][0-9]{0,18})"', if_match)
            or int(if_match[1:-1]) > 2**63 - 1
        ):
            raise Fault(422, "etag")
        service.mutate(
            store,
            req.state.actor,
            "DELETE",
            token,
            {"expected_row_version": int(if_match[1:-1])},
            pid,
        )
        return Response(status_code=204)

    from .pilot import attach
    attach(app,store)
    app.mount("/", StaticFiles(directory="apps/web/dist", html=True))
    return app
