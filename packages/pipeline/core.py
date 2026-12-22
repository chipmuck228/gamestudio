import hashlib, json, os, re, tempfile
from pathlib import Path
from datetime import datetime, timezone, timedelta
from uuid import uuid4
from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from packages.domain.project import Fault

schemas = {
    p.name.split(".")[0]: json.loads(p.read_bytes())
    for p in Path("contracts/v0.1").glob("*.json")
}
registry = Registry().with_resources(
    (s["$id"], Resource.from_contents(s)) for s in schemas.values()
)
validators = {k: Draft202012Validator(v, registry=registry) for k, v in schemas.items()}


def require(ok, code="invalid", status=422):
    if not ok:
        raise Fault(status, code)


def validate(value, kind="domain"):
    require(validators[kind].is_valid(value), kind + "_schema")


def now(delay=0):
    return (datetime.now(timezone.utc) + timedelta(seconds=delay)).isoformat()


def uid():
    return "r_" + uuid4().hex


def encode(x):
    return json.dumps(
        x, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def safe(root, *parts):
    require(not root.is_symlink(), "symlink")
    path = root
    for part in parts:
        require(re.fullmatch("[A-Za-z0-9_][A-Za-z0-9_.-]*", part), "path")
        path = path / part
        require(not path.is_symlink(), "symlink")
    return path


def read(path, digest=None):
    require(
        not path.is_symlink()
        and path.is_file()
        and path.stat().st_size <= 64 * 1024**2,
        "file",
    )
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as f:
        data = f.read()
    require(not digest or sha(data) == digest, "tamper", 409)
    return data


def sync(path):
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    try:
        os.link(f.name, path)
        sync(path.parent)
    except FileExistsError:
        read(path, sha(data))
    finally:
        os.unlink(f.name)


def artifact(name, data, role, mime="application/octet-stream"):
    return dict(
        role=role, relative_path=name, sha256=sha(data), bytes=len(data), mime=mime
    )


GATES = dict(
    style_profile="style",
    scene_reference="scene",
    asset_manifest="manifest",
    asset_spec="spec",
    model_plan="plan",
    asset_revision="model",
    release_candidate="publication",
)
INPUTS = list(GATES)[:5]


class Chain:
    def __init__(self, store, db, pid, actor="coordinator", request=None):
        self.root = store.root
        self.dir = safe(self.root, "projects", pid)
        self.db, self.pid, self.actor, self.request = db, pid, actor, request or uid()
        row = db.execute("select state from pilot where pid=?", (pid,)).fetchone()
        self.s = (
            json.loads(row[0])
            if row
            else dict(
                version=0,
                heads={},
                history=[],
                reviews={},
                jobs={},
                files={},
                sessions={},
                library=[],
            )
        )
        self.h = self.s["heads"]

    def save(self):
        for job in self.s["jobs"].values():
            validate(job["record"])
        self.db.execute(
            "insert into pilot values(?,?) on conflict(pid) do update set state=excluded.state",
            (self.pid, encode(self.s)),
        )

    def event(self, kind, before, after, reason=""):
        self.s["version"] += 1
        self.db.execute(
            "insert into events(pid,event) values(?,?)",
            (
                self.pid,
                encode(
                    dict(
                        request_id=self.request,
                        actor=self.actor,
                        event=kind,
                        before=before,
                        after=after,
                        reason=reason,
                        at=now(),
                    )
                ),
            ),
        )

    def blob(self, a, data=None):
        path = safe(self.root, "blobs", "sha256", a["sha256"])
        if data is not None:
            require(len(data) == a["bytes"] and sha(data) == a["sha256"], "digest")
            put(path, data)
            self.s["files"][a["sha256"]] = a
        require(a["sha256"] in self.s["files"], "artifact", 404)
        data = read(path, a["sha256"])
        require(len(data) == a["bytes"], "size")
        return data

    def record(self, r):
        require(r in self.s["history"], "foreign_ref")
        obj = json.loads(
            read(
                safe(self.dir, "records", r["revision_id"] + ".json"),
                r["content_sha256"],
            )
        )
        require(
            obj["project_id"] == self.pid
            and all(obj[k] == r[k] for k in ("kind", "entity_id", "revision_id")),
            "ref",
        )
        return obj

    def payload(self, key):
        return self.record(self.h[key])["payload"]

    def add(self, kind, payload, refs, slot=None):
        slot = slot or kind
        old = self.h.get(slot)
        # Refs can only point backwards into the verified append-only prefix.
        for r in refs:
            self.record(r)
        if slot in INPUTS and old:
            previous = self.record(old)
            if previous["payload"] == payload and previous["input_refs"] == refs:
                return old
        obj = dict(
            schema_version="0.1",
            kind=kind,
            project_id=self.pid,
            entity_id="P05_" + slot,
            revision_id=uid(),
            parent_revision_id=old and old["revision_id"],
            created_at=now(),
            input_refs=refs,
            payload=payload,
        )
        validate(obj)
        data = encode(obj)
        ref = dict(
            kind=kind,
            entity_id=obj["entity_id"],
            revision_id=obj["revision_id"],
            content_sha256=sha(data),
        )
        put(safe(self.dir, "records", obj["revision_id"] + ".json"), data)
        self.s["history"].append(ref)
        self.h[slot] = ref
        self.event(slot, old, ref, payload.get("reason", ""))
        return ref

    def approval(self, kind):
        r = self.s["reviews"].get(kind)
        if r:
            p = self.record(r)["payload"]
            if (
                p["actor"] == "human"
                and p["decision"] == "approve"
                and p["target"] == self.h.get(kind)
            ):
                return r

    def gate(self, kinds):
        for kind in kinds:
            require(self.approval(kind), "needs_" + kind, 409)
            obj = self.record(self.h[kind])
            for r in obj["input_refs"]:
                require(
                    r in self.h.values()
                    or (
                        kind == "asset_revision" and r == obj["payload"]["parent_model"]
                    ),
                    "stale_dependency",
                    409,
                )
                self.record(r)
            if kind == "asset_revision":
                require(
                    self.payload(kind)["plan"] == self.h["model_plan"],
                    "stale_model",
                    409,
                )
            if kind == "scene_reference":
                self.blob(obj["payload"]["image"])

    def review(self, p):
        require(self.actor == "local", "human", 403)
        t = p["target_ref"]
        k = t["kind"]
        require(
            k in GATES and self.h.get(k) == t and GATES[k] == p["gate"], "stale", 409
        )
        require(p["reason"].strip() and not p["waived_advisory_codes"], "reason")
        if p["decision"] == "approve":
            if k == "release_candidate":
                candidate = self.payload(k)
                require(
                    candidate["asset_revision"] == self.h["asset_revision"]
                    and candidate["model_approval"] == self.approval("asset_revision"),
                    "stale_candidate",
                    409,
                )
                from .release import verify, folder

                verify(folder(self, candidate["proposed_version"]), candidate)
            if k == "asset_revision":
                self.gate_inputs_for_model()
            self.gate(list(GATES)[: list(GATES).index(k)])
            if k in ("asset_revision", "release_candidate"):
                self.qa()
                require(
                    p["evidence_refs"] == [self.h["technical"], self.h["godot"]],
                    "qa_evidence",
                )
        for r in p["evidence_refs"]:
            self.record(r)
        payload = dict(
            target=t,
            gate=p["gate"],
            actor="human",
            actor_id=self.actor,
            reason=p["reason"],
            decision=p["decision"],
            evidence_refs=p["evidence_refs"],
            waived_advisory_codes=[],
            supersedes=self.s["reviews"].get(k),
        )
        self.s["reviews"][k] = self.add(
            "review_decision", payload, [t, *p["evidence_refs"]], "review_" + k
        )
        if k == "asset_revision" and p["decision"] == "approve":
            visual = dict(
                target=t,
                qa_kind="visual",
                tool_version="local-human-review",
                summary=p["reason"],
                checks=[
                    dict(
                        code="VISUAL",
                        severity="blocking",
                        result="pass",
                        observed=p["reason"],
                        expected="Viewed GLB and preview, confirmed by human",
                        evidence=[
                            a
                            for a in self.payload(k)["artifacts"]
                            if a["role"] in ("preview", "glb")
                        ],
                    )
                ],
            )
            self.add("qa_report", visual, [t, self.s["reviews"][k]], "visual")
        for child in list(GATES)[list(GATES).index(k) + 1 :]:
            self.s["reviews"].pop(child, None)

    def gate_inputs_for_model(self):
        inputs = self.record(self.h["asset_revision"])["input_refs"]
        require(all(self.approval(k) in inputs for k in INPUTS), "stale_model", 409)

    def qa(self):
        model = self.payload("asset_revision")
        require(
            model["plan"] == self.h["model_plan"]
            and model["spec"] == self.h["asset_spec"],
            "stale_model",
            409,
        )
        for slot in (
            ("technical", "godot", "visual")
            if self.approval("asset_revision")
            else ("technical", "godot")
        ):
            require(slot in self.h, "missing_" + slot, 409)
            q = self.payload(slot)
            from .qa import REQUIRED

            passed = {
                item["code"]
                for item in q["checks"]
                if item["severity"] == "blocking"
                and item["result"] == "pass"
                and item["evidence"]
            }
            require(REQUIRED[slot] <= passed, "missing_checks_" + slot, 409)
            require(
                q["target"] == self.h["asset_revision"]
                and all(
                    c["result"] == "pass"
                    for c in q["checks"]
                    if c["severity"] == "blocking"
                ),
                "blocked_" + slot,
                409,
            )
        for a in self.payload("asset_revision")["artifacts"]:
            self.blob(a)
