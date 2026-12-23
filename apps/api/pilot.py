import json, re
from fastapi import Request, Response, Header
from .service import get
from packages.pipeline.core import Chain, Fault, encode, validate, sha, require, GATES
from packages.pipeline.draft import defaults, draft
from packages.pipeline.worker import check
from packages.pipeline.jobs import queue, action

ASSET = "assets/P05/"
COMMANDS = {
    "records": "new_revision",
    "reviews": "submit_review",
    ASSET + "build": "queue_build",
    ASSET + "release-candidates": "prepare_release",
    ASSET + "publish": "publish",
    ASSET + "edit-sessions": "create_edit_session",
}


def project(store, db, pid, request, write=False):
    require(re.fullmatch("[A-Za-z][A-Za-z0-9_-]{1,79}", pid), "project_id")
    actor = request.state.actor
    get(db, actor, pid, write)
    return Chain(store, db, pid, actor)


def snapshot(c):
    result = dict(c.s)
    result.update(
        records={k: c.record(r) for k, r in c.h.items()},
        approved=[k for k in GATES if c.approval(k)],
        defaults=defaults() if not c.h else None,
    )
    return result


def dispatch(c, path, body):
    if path == ASSET + "draft":
        require(
            set(body) == {"draft", "expected_row_version"}
            and body["expected_row_version"] == c.s["version"],
            "stale",
            409,
        )
        draft(c, body["draft"])
        check(c.payload("model_plan"), c.payload("asset_spec"))
        return c.h["model_plan"]
    validate(body, "api-commands")
    p = body["payload"]
    cmd = body["command"]
    expected = COMMANDS.get(path)
    if re.fullmatch("jobs/r_[0-9a-f]{32}/action", path):
        expected = "job_action"
    if re.fullmatch(ASSET + "edit-sessions/r_[0-9a-f]{32}/submit", path):
        expected = "submit_edit"
    require(cmd == expected, "command")
    if cmd == "job_action":
        require(
            path == "jobs/" + p["job_id"] + "/action" and p["job_id"] in c.s["jobs"]
        )
        return action(c, p)
    if cmd == "queue_build":
        require(p["plan_ref"] == c.h.get("model_plan"), "stale", 409)
        return queue(c, nonce=p["rerun_nonce"])
    require(p["expected_row_version"] == c.s["version"], "stale", 409)
    if cmd == "new_revision":
        k = p["kind"]
        require(
            k in ("asset_spec", "model_plan")
            and p["base_ref"] == c.h[k]
            and p["entity_id"] == c.h[k]["entity_id"]
            and p["input_refs"] == c.record(c.h[k])["input_refs"],
            "base",
        )
        d = c.s["draft"]
        old = c.payload(k)
        fields = (
            ["name", "dimensions_m", "triangle_budget"]
            if k == "asset_spec"
            else list(d["plan"])
        )
        require(
            all(
                p["payload"][key] == value
                for key, value in old.items()
                if key not in fields
            ),
            "unsupported_changes",
        )
        if k == "asset_spec":
            d.update({key: p["payload"][key] for key in fields})
        else:
            d["plan"] = {key: p["payload"][key] for key in fields}
        draft(c, d)
        check(c.payload("model_plan"), c.payload("asset_spec"))
        return c.h[k]
    if cmd == "submit_review":
        c.review(p)
        return c.s["reviews"][p["target_ref"]["kind"]]
    if cmd == "prepare_release":
        require(
            p
            == dict(
                expected_row_version=c.s["version"],
                asset_revision_ref=c.h["asset_revision"],
                model_approval_ref=c.approval("asset_revision"),
                technical_qa_ref=c.h["technical"],
                godot_qa_ref=c.h["godot"],
                visual_qa_ref=c.h["visual"],
            ),
            "release_refs",
        )
        return queue(c, "release_prepare")
    if cmd == "publish":
        c.gate(list(GATES))
        c.qa()
        require(
            p["candidate_ref"] == c.h["release_candidate"]
            and p["publication_approval_ref"] == c.approval("release_candidate"),
            "publication",
        )
        return queue(c, "publish", nonce=c.approval("release_candidate")["revision_id"])
    from packages.pipeline.release import edit

    return edit(c, cmd, p, path)


def attach(app, store):
    from . import styles
    styles.attach(app,store)
    from . import scenes
    scenes.attach(app,store)
    from . import extraction
    extraction.attach(app,store)
    base = "/api/v1/projects/{pid}/"
    # A successful transfer is necessary, never sufficient, for human review.
    from collections import deque

    viewed = deque(maxlen=256)

    @app.get(base + "{path:path}")
    def query(pid: str, path: str, request: Request):
        with store.transaction() as db:
            c = project(store, db, pid, request)
            if path in ("assets", "assets/P05", "review-inbox"):
                return snapshot(c)
            if path == "jobs":
                return list(c.s["jobs"].values())
            if path in ("catalog", "publications"):
                from packages.pipeline.release import catalog

                return catalog(c)
            if path == "records":
                return c.s["history"]
            if path.startswith("records/"):
                for r in c.s["history"]:
                    if path == "records/" + r["revision_id"]:
                        return c.record(r)
            if path.startswith("jobs/") and path[5:] in c.s["jobs"]:
                return c.s["jobs"][path[5:]]
            m = re.fullmatch("artifacts/([0-9a-f]{64})(/content)?", path)
            if m and m[1] in c.s["files"]:
                a = c.s["files"][m[1]]
                data = c.blob(a)
                if not m[2]:
                    return a
                if a["role"] in ("preview", "glb") and "asset_revision" in c.h:
                    viewed.append(
                        (
                            sha(request.state.csrf.encode()),
                            pid,
                            c.h["asset_revision"]["revision_id"],
                            m[1],
                        )
                    )
                return Response(
                    data,
                    media_type=a["mime"],
                    headers={
                        "X-Content-Type-Options": "nosniff",
                        "ETag": '"' + m[1] + '"',
                    },
                )
            if re.fullmatch("edit-sessions/r_[0-9a-f]{32}/artifact", path):
                from packages.pipeline.release import working

                return working(c, path.split("/")[1])[0]
            raise Fault(404, "missing")

    @app.post(base + "{path:path}")
    def mutate(
        pid: str,
        path: str,
        body: dict,
        request: Request,
        response: Response,
        token: str = Header(
            alias="Idempotency-Key", pattern=r"^[A-Za-z0-9_.-]{1,128}$"
        ),
    ):
        with store.transaction(True) as db:
            c = project(store, db, pid, request, True)
            key = (c.actor, "pilot/" + pid + "/" + path, token)
            try:
                digest = sha(encode(body))
            except ValueError:
                raise Fault(422, "finite")
            hit = db.execute(
                "select request,result from receipts where actor=? and scope=? and token=?",
                key,
            ).fetchone()
            if hit:
                require(hit[0] == digest, "key_conflict", 409)
                result = json.loads(hit[1])
            else:
                try:
                    if (
                        path == "reviews"
                        and body.get("payload", {}).get("decision") == "approve"
                        and body["payload"].get("gate") == "model"
                    ):
                        require(
                            all(
                                (
                                    sha(request.state.csrf.encode()),
                                    pid,
                                    c.h["asset_revision"]["revision_id"],
                                    a["sha256"],
                                )
                                in viewed
                                for a in c.payload("asset_revision")["artifacts"]
                                if a["role"] in ("glb", "preview")
                            ),
                            "view_model_first",
                            409,
                        )
                    item = dispatch(c, path, body)
                    result = dict(
                        request_id=c.request, row_version=c.s["version"], item=item
                    )
                    if "revision_id" in item:
                        result["record_ref"] = item
                    if "job_id" in item:
                        result.update(job_id=item["job_id"], status=item["status"])
                    c.save()
                except (
                    KeyError,
                    ValueError,
                    TypeError,
                    IndexError,
                    AttributeError,
                    OverflowError,
                ):
                    raise Fault(422, "pilot_payload")
                db.execute(
                    "insert into receipts values(?,?,?,?,?)",
                    (*key, digest, encode(result)),
                )
            response.status_code = 202 if "job_id" in result else 201
            return result
