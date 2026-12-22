"""Destructive checks only on a disposable copy of a stopped E2E snapshot."""

import sys, shutil, tempfile
from pathlib import Path
from packages.pipeline.core import Chain, Fault, GATES, uid
from packages.pipeline.jobs import queue
from packages.pipeline.release import catalog
from packages.storage.local import Store


def blocked(fn):
    try:
        fn()
    except Fault:
        return
    raise AssertionError("gate allowed invalid operation")


with tempfile.TemporaryDirectory() as temp:
    root = Path(temp) / "workspace"
    shutil.copytree(Path(sys.argv[1]), root)
    store = Store(root)
    with store.transaction(True) as db:
        pid = db.execute("select pid from pilot").fetchone()[0]
        c = Chain(store, db, pid, "local")
        assert len(catalog(c)) == 1
        nonce = c.approval("release_candidate")["revision_id"]
        assert queue(c, "publish", nonce)["status"] == "succeeded"
        blocked(lambda: queue(c, nonce=uid()))
        assert len(catalog(c)) == 1
        old = c.h["asset_revision"]
        first = next(r for r in c.s["history"] if r["kind"] == "asset_revision")

        def review(target, decision):
            c.review(
                dict(
                    target_ref=target,
                    gate="model",
                    decision=decision,
                    reason="test",
                    evidence_refs=[c.h["technical"], c.h["godot"]],
                    waived_advisory_codes=[],
                )
            )

        blocked(lambda: review(first, "approve"))
        before = c.approval("asset_revision")
        review(old, "reject")
        assert c.record(before)["payload"]["decision"] == "approve"
        blocked(lambda: c.gate(list(GATES)))
        blocked(lambda: queue(c, "release_prepare"))
        report = c.payload("technical")
        report["checks"][0]["result"] = "fail"
        c.add("qa_report", report, [old], "technical")
        blocked(lambda: review(old, "approve"))
        assert catalog(c)[0]["state"] == "published"
        print(
            "duplicate publication, manual protection, stale target, rejection, blocking QA and immutable history OK"
        )
