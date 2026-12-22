from packages.pipeline import style_jobs
from packages.providers.style import enabled, reason, policy, mode, hint
import json
from fastapi import Request, Header
from packages.domain.styles import snapshot, mutate
from packages.pipeline.core import require, sha, encode, Fault
from .service import get


def attach(app, store):
    base = "/api/v1/projects/{pid}/styles"

    @app.get(base+"/pending/{token}")
    def pending(pid:str,token:str,request:Request):
        with store.transaction() as db:
            actor=request.state.actor
            get(db,actor,pid,True)
            row=db.execute("SELECT result FROM receipts WHERE actor=? AND scope=? AND token=?",(actor,"styles/"+pid,token)).fetchone()
            return {"result":json.loads(row[0]) if row else None}

    @app.get(base + "/current")
    def effective(pid: str, request: Request):
        with store.transaction() as db:
            get(db, request.state.actor, pid)
            return snapshot(db, pid)["current"]

    @app.get(base)
    def styles(pid: str, request: Request):
        with store.transaction() as db:
            get(db, request.state.actor, pid)
            items = style_jobs.jobs(db, pid)
            return dict(
                snapshot(db, pid),
                jobs=[
                    {k: v for k, v in j.items() if k not in ("receipt", "prompt")}
                    for j in items
                ],
                enabled=enabled(), pricing=policy(),risk=style_jobs.risk(items),
                provider=reason(), mode=mode(), hint=hint(),
            )

    @app.post(base + "/{path}")
    def write(
        pid: str,
        path: str,
        body: dict,
        request: Request,
        token: str = Header(
            alias="Idempotency-Key", pattern=r"^[A-Za-z0-9_.-]{1,128}$"
        ),
    ):
        with store.transaction(True) as db:
            actor = request.state.actor
            get(db, actor, pid, True)
            key = (actor, "styles/" + pid, token)
            confirmation = request.headers.get("X-Confirm", "")
            try:
                digest = sha(encode([path, body, confirmation]))
            except ValueError:
                raise Fault(422, "finite")
            hit = db.execute(
                "SELECT request,result FROM receipts WHERE actor=? AND scope=? AND token=?",
                key,
            ).fetchone()
            if hit:
                require(hit[0] == digest, "key_conflict", 409)
                return json.loads(hit[1])
            if path in ("suggest", "action"):
                result = style_jobs.command(db, pid, path, body, token,confirmation)
            else:
                mutate(db, pid, actor, path, body, confirmation)
                style_jobs.invalidate(db, pid)
                state = snapshot(db, pid)
                result = dict(row_version=state["version"])
                if path == "records":
                    result["record_ref"] = state["history"][-1]["ref"]
            db.execute(
                "INSERT INTO receipts VALUES(?,?,?,?,?)", (*key, digest, encode(result))
            )
            return result
