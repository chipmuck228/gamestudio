from packages.domain.styles import snapshot
from packages.pipeline import style_jobs
import json
from dataclasses import asdict
from packages.domain.project import Project, Fault


def get(db, actor, pid, write=False):
    row = db.execute(
        """SELECT p.*,m.role FROM projects p LEFT JOIN members m
        ON p.project_id=m.project_id AND m.actor=? WHERE p.project_id=?""",
        (actor, pid),
    ).fetchone()
    if not row:
        raise Fault(404, "missing")
    if row["role"] not in (("admin",) if write else ("admin", "reader")):
        raise Fault(403, "forbidden")
    if row["archived"]:
        raise Fault(404, "archived")
    return Project(*tuple(row)[:4],style_head=snapshot(db,pid)["current"])


def page(db, actor, cursor, limit):
    start = ("", "")
    if cursor:
        row = db.execute(
            """SELECT created_at FROM projects JOIN members USING(project_id)
            WHERE actor=? AND project_id=? AND role IN ('admin','reader')""",
            (actor, cursor),
        ).fetchone()
        if not row:
            raise Fault(422, "cursor")
        start = (row[0], cursor)
    rows = db.execute(
        """SELECT project_id,name,created_at,row_version FROM projects JOIN members USING(project_id)
        WHERE actor=? AND role IN ('admin','reader') AND archived=0 AND (created_at,project_id)>(?,?)
        ORDER BY created_at,project_id LIMIT ?""",
        (actor, *start, limit + 1),
    ).fetchall()
    return dict(
        items=[asdict(Project(*r,style_head=snapshot(db,r[0])["current"])) for r in rows[:limit]],
        next_cursor=rows[limit - 1][0] if len(rows) > limit else None,
    )


def mutate(store, actor, action, token, data, pid=""):
    scope = action + "/" + pid
    key = (actor, scope, token)
    request = json.dumps(data, sort_keys=True)
    with store.transaction(True) as db:
        if pid:
            member = db.execute(
                "select role from members where project_id=? and actor=?", (pid, actor)
            ).fetchone()
            if not member or member[0] != "admin":
                raise Fault(403, "forbidden")
        receipt = db.execute(
            "select request,result from receipts where actor=? and scope=? and token=?",
            key,
        ).fetchone()
        if receipt:
            if receipt[0] != request:
                raise Fault(409, "key_conflict")
            return json.loads(receipt[1])
        if action == "POST":
            if actor != "local":
                raise Fault(403, "forbidden")
            project = Project.create(data["name"])
            db.execute(
                "insert into projects values(?,?,?,0,0)",
                (project.project_id, project.name, project.created_at),
            )
            db.execute(
                "insert into members values(?,?,'admin')", (project.project_id, actor)
            )
            result = asdict(project)
        else:
            old = get(db, actor, pid, True)
            archived = action == "DELETE"
            if archived and style_jobs.attention(style_jobs.jobs(db, pid)):
                raise Fault(409, "paid_attention")
            changed = db.execute(
                """update projects set name=?, archived=?, row_version=row_version+1
                where project_id=? and row_version=? and archived=0""",
                (
                    data.get("name", old.name).strip(),
                    archived,
                    pid,
                    data["expected_row_version"],
                ),
            )
            if not changed.rowcount:
                raise Fault(409, "stale")
            result = None if archived else asdict(get(db, actor, pid))
        db.execute(
            "insert into receipts values(?,?,?,?,?)",
            (*key, request, json.dumps(result)),
        )
        return result
