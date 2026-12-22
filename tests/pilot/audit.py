"""Read-only verification of a stopped pilot-smoke workspace."""

import hashlib
import json
from pathlib import Path
import sqlite3
import sys

from packages.pipeline.core import validate


def verify(path, expected):
    data = path.read_bytes()
    assert hashlib.sha256(data).hexdigest() == expected, path
    return data


root = Path(sys.argv[1]).resolve()
with sqlite3.connect(root.as_uri() + "/studio.sqlite?mode=ro", uri=True) as db:
    pid, state = db.execute("select pid,state from pilot").fetchone()
s = json.loads(state)
base = root / "projects" / pid
known = []
models = []
for ref in s["history"]:
    data = verify(
        base / "records" / (ref["revision_id"] + ".json"), ref["content_sha256"]
    )
    obj = json.loads(data)
    validate(obj)
    assert obj["project_id"] == pid
    assert all(parent in known for parent in obj["input_refs"])
    known.append(ref)
    if ref["kind"] == "asset_revision":
        p = obj["payload"]
        models.append(p)
        for a in p["artifacts"]:
            verify(root / "blobs" / "sha256" / a["sha256"], a["sha256"])
            verify(
                base
                / "jobs"
                / p["build_job_id"]
                / p["attempt_id"]
                / "output"
                / a["relative_path"],
                a["sha256"],
            )
        print(p["origin"], ref["revision_id"], p["build_job_id"], p["attempt_id"])
    if ref["kind"] == "review_decision":
        print(obj["payload"]["gate"], obj["payload"]["decision"])
assert [p["origin"] for p in models] == ["generated", "generated", "manual_edit"]
assert models[-1]["artifacts"][0]["sha256"] != models[-2]["artifacts"][0]["sha256"]
for job in s["jobs"].values():
    r = job["record"]
    validate(r)
    assert r["status"] == "succeeded"
    if r["job_type"] == "build":
        folder = base / "jobs" / r["job_id"] / r["attempts"][-1]["attempt_id"]
        for file in ["job.json", "result.json"]:
            validate(json.loads((folder / file).read_bytes()), "worker-policy")
dest = base / "releases/P05/v0001"
manifest = json.loads(
    verify(
        dest / "manifest.json",
        json.loads((dest / "COMMITTED.json").read_bytes())["digest"],
    )
)
for a in manifest["files"]:
    data = verify(dest / a["relative_path"], a["sha256"])
    assert len(data) == a["bytes"]
    if a["role"] in ["glb", "blend", "preview"]:
        print(a["relative_path"], len(data), a["sha256"])
print(dest, len(known), len(manifest["files"]))
