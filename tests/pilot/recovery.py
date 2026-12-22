"""Run with an isolated pilot-smoke pre-publish snapshot. Never modify the source."""

import os, sys, tempfile, shutil, subprocess
from pathlib import Path
from packages.storage.local import Store
from packages.pipeline.core import Chain
from packages.pipeline.jobs import queue, claim
from packages.pipeline.release import prepare_intent, register, recover, catalog, folder


def crash(path, when):
    store = Store(path)
    with store.transaction(True) as db:
        pid = db.execute("select pid from pilot").fetchone()[0]
        c = Chain(store, db, pid)
        r = queue(c, "publish", nonce=c.approval("release_candidate")["revision_id"])
        jid = r["job_id"]
        a = claim(c, c.s["jobs"][jid])
        c.save()
    prepare_intent(store, pid, jid, a)
    with store.transaction(True) as db:
        register(
            Chain(store, db, pid), lambda point: os._exit(73) if point == when else None
        )


def run(path):
    for when, damage in [
        ("before", None),
        ("after", None),
        ("before", "tamper"),
        ("after", "revoke"),
    ]:
        with tempfile.TemporaryDirectory() as t:
            root = Path(t) / "test"
            shutil.copytree(path, root)
            assert (
                subprocess.run([sys.executable, __file__, str(root), when]).returncode
                == 73
            )
            store = Store(root)
            with store.transaction(True) as db:
                pid = db.execute("select pid from pilot").fetchone()[0]
                c = Chain(store, db, pid, "local")
                assert not catalog(c) and folder(c, 1, True).exists() == (
                    when == "after"
                )
                if damage == "tamper":
                    (folder(c, 1) / "model/asset.glb").write_bytes(b"broken")
                if damage == "revoke":
                    c.review(
                        dict(
                            target_ref=c.h["release_candidate"],
                            gate="publication",
                            decision="revoke",
                            reason="isolated crash test",
                            evidence_refs=[],
                            waived_advisory_codes=[],
                        )
                    )
                    c.save()
            recover(store)
            recover(store)
            with store.transaction() as db:
                c = Chain(store, db, pid)
                if damage:
                    assert not catalog(c)
                    assert (
                        db.execute("select state from intents").fetchone()[0]
                        == "QUARANTINE"
                    )
                else:
                    assert [x["state"] for x in catalog(c)] == ["published"]
                    (folder(c, 1, True) / "model/asset.glb").unlink()
                    assert catalog(c)[0]["state"] == "degraded"
            print("recovery", when, damage, "OK")


if __name__ == "__main__":
    if len(sys.argv) == 3:
        crash(Path(sys.argv[1]), sys.argv[2])
    else:
        run(Path(sys.argv[1]))
