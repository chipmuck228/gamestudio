import json, os
from .core import (
    Chain,
    Fault,
    GATES,
    require,
    read,
    safe,
    sync,
    put,
    encode,
    sha,
    artifact,
    uid,
)
from .jobs import queue, guard, finish, current


def working(c, sid):
    session = c.s["sessions"][sid]
    require(not session["used"], "session_closed", 409)
    data = read(safe(c.dir, "working", "manual", sid, "asset.blend"))
    require(
        data.startswith(b"BLENDER") and sha(data) != session["original"], "unchanged"
    )
    return artifact("asset.blend", data, "manual"), data


def edit(c, cmd, p, path):
    ref = p["base_model_ref"]
    require(c.h.get("asset_revision") == ref, "rebase_required", 409)
    if cmd == "create_edit_session":
        sid = uid()
        blend = next(
            a for a in c.payload("asset_revision")["artifacts"] if a["role"] == "blend"
        )
        put(safe(c.dir, "working", "manual", sid, "asset.blend"), c.blob(blend))
        c.s["sessions"][sid] = dict(base=ref, original=blend["sha256"], used=False)
        c.event("edit_session", ref, sid)
        return dict(session_id=sid)
    sid = p["session_id"]
    require(
        path == "assets/P05/edit-sessions/" + sid + "/submit"
        and c.s["sessions"][sid]["base"] == ref,
        "session",
    )
    a, data = working(c, sid)
    require(a == p["artifact_ref"], "changed", 409)
    c.blob(a, data)
    c.s["sessions"][sid]["used"] = True
    c.event("manual_submit", ref, a, p["note"])
    return queue(c, extra=p)


def folder(c, v, final=False):
    return safe(c.dir, "releases" if final else "release_staging", "P05", f"v{v:04d}")


def prepare(c):
    c.gate(list(GATES)[:-1])
    c.qa()
    v = sum(r["kind"] == "release_candidate" for r in c.s["history"]) + 1
    while folder(c, v).exists() or folder(c, v, True).exists():
        v += 1
    stage = folder(c, v)
    stage.mkdir(parents=True)
    files = []

    def add(path, data, role):
        put(safe(stage, *path.split("/")), data)
        a = artifact(path, data, role)
        if a["sha256"] not in c.s["files"]:
            c.blob(a, data)
        files.append(a)
        return a

    for a in c.payload("asset_revision")["artifacts"]:
        sub = (
            "previews"
            if a["mime"] == "image/png"
            else "reports"
            if a["role"] == "stats"
            else "model"
        )
        add(sub + "/" + a["relative_path"], c.blob(a), a["role"])
    scene = c.payload("scene_reference")["image"]
    add("specs/street.svg", c.blob(scene), "scene")
    refs = []
    for slot, r in sorted(c.h.items()):
        if slot in ("release_candidate", "review_release_candidate", "published_asset"):
            continue
        sub = (
            "reviews"
            if slot.startswith("review_")
            else "reports"
            if slot in ("technical", "godot", "visual")
            else "specs"
        )
        add(sub + "/" + slot + ".json", encode(c.record(r)), slot)
        refs.append(r)
    provenance = c.payload("asset_spec")["provenance"]
    require(all(p["rights"] in ("owned", "licensed") for p in provenance), "rights")
    add("provenance.json", encode(provenance), "provenance")
    manifest = add(
        "manifest.json",
        encode(
            dict(
                refs=refs,
                files=sorted(files, key=lambda a: a["relative_path"]),
                version=v,
            )
        ),
        "manifest",
    )
    payload = dict(
        asset_id="P05",
        proposed_version=v,
        asset_revision=c.h["asset_revision"],
        model_approval=c.approval("asset_revision"),
        technical_qa=c.h["technical"],
        visual_qa=c.h["visual"],
        godot_qa=c.h["godot"],
        package_sha256=manifest["sha256"],
        manifest=manifest,
        artifacts=files,
        provenance=provenance,
    )
    c.s["reviews"].pop("release_candidate", None)
    return c.add("release_candidate", payload, refs)


def verify(path, payload, marker=None):
    require(path.is_dir() and not path.is_symlink(), "missing_package", 409)
    names = set()
    for a in payload["artifacts"]:
        data = read(safe(path, *a["relative_path"].split("/")), a["sha256"])
        require(len(data) == a["bytes"], "package_size")
        names.add(a["relative_path"])
    if marker:
        require(read(safe(path, "COMMITTED.json")) == encode(marker), "marker")
        names.add("COMMITTED.json")
    for f in path.rglob("*"):
        require(
            not f.is_symlink() and (f.is_dir() or str(f.relative_to(path)) in names),
            "unexpected_file",
        )
    require(payload["manifest"]["sha256"] == payload["package_sha256"], "digest")


def prepare_intent(store, pid, jid, a):
    with store.transaction(True) as db:
        c = Chain(store, db, pid)
        j = c.s["jobs"][jid]
        guard(c, j, a)
        c.gate(list(GATES))
        c.qa()
        p = c.payload("release_candidate")
        v = p["proposed_version"]
        verify(folder(c, v), p)
        require(not folder(c, v, True).exists(), "version_taken", 409)
        marker = dict(
            candidate=c.h["release_candidate"],
            approval=c.approval("release_candidate"),
            digest=p["package_sha256"],
        )
        db.execute(
            "insert into intents values(?,?,'PREPARED',?)",
            (pid, v, encode(dict(marker=marker, jid=jid, attempt=a["attempt_id"]))),
        )
        c.event("PREPARED", None, marker)
        c.save()


def rename_exclusive(src, dst):
    # Atomic no-replace, including against a concurrent empty-directory creation.
    import ctypes, sys

    libc = ctypes.CDLL(None, use_errno=True)
    if sys.platform == "darwin":
        rc = libc.renamex_np(os.fsencode(src), os.fsencode(dst), 4)
    elif sys.platform == "linux":
        rc = libc.renameat2(-100, os.fsencode(src), -100, os.fsencode(dst), 1)
    else:
        raise OSError("unsupported release filesystem")
    if rc:
        raise OSError(ctypes.get_errno(), "exclusive rename failed")


def register(c, checkpoint=lambda _: None):
    c.gate(list(GATES))
    c.qa()
    p = dict(c.payload("release_candidate"))
    v = p.pop("proposed_version")
    row = c.db.execute(
        "select body from intents where pid=? and version=? and state='PREPARED'",
        (c.pid, v),
    ).fetchone()
    require(row, "intent", 409)
    intent = json.loads(row[0])
    marker = intent["marker"]
    require(
        marker["candidate"] == c.h["release_candidate"]
        and marker["approval"] == c.approval("release_candidate")
        and marker["digest"] == p["package_sha256"],
        "approval",
        409,
    )
    stage = folder(c, v)
    dest = folder(c, v, True)
    if stage.exists():
        require(not dest.exists(), "version_taken", 409)
        put(stage / "COMMITTED.json", encode(marker))
        verify(stage, p, marker)
        dest.parent.mkdir(parents=True, exist_ok=True)
        for path in stage.iterdir():
            if path.is_dir():
                sync(path)
        sync(stage)
        checkpoint("before")
        rename_exclusive(stage, dest)
        sync(dest.parent)
        sync(stage.parent)
        checkpoint("after")
    verify(dest, p, marker)
    p.update(
        candidate=marker["candidate"],
        publish_approval=marker["approval"],
        version=v,
        package_dir=str(dest.relative_to(c.dir)),
    )
    ref = c.add("published_asset", p, [marker["candidate"], marker["approval"]])
    c.s["library"].append(ref)
    c.db.execute(
        "update intents set state='COMMITTED' where pid=? and version=?", (c.pid, v)
    )
    return ref


def recover(store):
    with store.transaction(True) as db:
        for pid, v, raw in db.execute(
            "select pid,version,body from intents where state='PREPARED'"
        ).fetchall():
            intent = json.loads(raw)
            c = Chain(store, db, pid)
            j = c.s["jobs"][intent["jid"]]
            r = j["record"]
            try:
                require(
                    current(c, j)
                    and r["active_attempt_id"] == intent["attempt"]
                    and r["status"] == "running"
                    and c.h["release_candidate"] == intent["marker"]["candidate"],
                    "stale",
                    409,
                )
                r["output_refs"] = [register(c)]
                finish(c, j, "succeeded")
            except (Fault, OSError):
                db.execute(
                    "update intents set state='QUARANTINE' where pid=? and version=?",
                    (pid, v),
                )
                if r["status"] in ("running", "cancel_requested"):
                    finish(c, j, "failed", "quarantine")
            c.save()


def catalog(c):
    result = []
    for ref in c.s["library"]:
        p = c.record(ref)["payload"]
        state = "published"
        try:
            verify(
                folder(c, p["version"], True),
                p,
                dict(
                    candidate=p["candidate"],
                    approval=p["publish_approval"],
                    digest=p["package_sha256"],
                ),
            )
        except (Fault, OSError):
            state = "degraded"
        result.append(
            dict(
                ref=ref, version=p["version"], package=p["package_sha256"], state=state
            )
        )
    return result
