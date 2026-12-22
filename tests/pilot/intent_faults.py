"""Fault injection against copies of pilot-smoke's pre-publish workspace."""

import shutil, sys, tempfile, sqlite3, json
from pathlib import Path
from unittest.mock import patch
from packages.storage.local import Store
from packages.pipeline.core import Chain, now
from packages.pipeline.jobs import queue, claim
from packages.pipeline.coordinator import work
from packages.pipeline import release


def exercise(path, case):
    with tempfile.TemporaryDirectory() as t:
        root = Path(t) / "copy"
        shutil.copytree(path, root)
        store = Store(root)
        with store.transaction(True) as db:
            pid = db.execute("select pid from pilot").fetchone()[0]
            c = Chain(store, db, pid)
            r = queue(
                c, "publish", nonce=c.approval("release_candidate")["revision_id"]
            )
            jid = r["job_id"]
            a = claim(c, c.s["jobs"][jid])
            c.save()
        recover = release.recover
        register = release.register

        def inject(c, checkpoint):
            def fault(where):
                if case == "commit" and where == "after":
                    # SQLite validates this FK only at COMMIT.
                    c.db.execute("pragma defer_foreign_keys=on")
                    c.db.execute(
                        "insert into members values('missing','test','reader')"
                    )
                elif where == case:
                    raise RuntimeError("interrupt")

            return register(c, fault)

        errors = []
        with (
            patch.object(release, "register", inject),
            patch(
                "packages.pipeline.coordinator.logging.exception",
                side_effect=lambda *_: errors.append(sys.exc_info()[1]),
            ) as logged,
        ):
            if case in ("prepared", "dependency", "identity"):
                with patch.object(
                    release, "recover", side_effect=RuntimeError("prepared")
                ):
                    work(store, pid, jid, a)
            else:
                work(store, pid, jid, a)
            assert logged.called
            if case == "commit":
                assert isinstance(
                    errors[0], sqlite3.IntegrityError
                ) and "FOREIGN KEY" in str(errors[0])
                assert not (root / "studio.sqlite-journal").exists()
                assert release.folder(c, 1, True).exists()
        with store.transaction(True) as db:
            c = Chain(store, db, pid)
            assert release.catalog(c) == []
            assert db.execute("select state from intents").fetchone()[0] == "PREPARED"
            assert release.folder(c, 1, True).exists() == (case in ("after", "commit"))
            r = c.s["jobs"][jid]["record"]
            assert r["status"] == "running"
            if case == "identity":
                intent = json.loads(
                    db.execute("select body from intents").fetchone()[0]
                )
                intent["fence"] += 1
                db.execute("update intents set body=?", (json.dumps(intent),))
            if case == "dependency":
                c.s["reviews"].pop("style_profile")
            r["attempts"][-1]["lease_expires_at"] = now(-1)
            c.save()

        if case in ("dependency", "identity"):
            recover(store)
            with store.transaction() as db:
                assert not release.catalog(Chain(store, db, pid))
                assert (
                    db.execute("select state from intents").fetchone()[0]
                    == "QUARANTINE"
                )
            print(case, "quarantine OK")
            return

        def second(where):
            if where == "prepared":
                raise RuntimeError("again")

        try:
            recover(store, second)
        except RuntimeError:
            pass
        else:
            raise AssertionError("missing recovery injection")
        recover(store)
        recover(store)
        with store.transaction() as db:
            c = Chain(store, db, pid)
            assert (
                len(c.s["library"]) == 1
                and release.catalog(c)[0]["state"] == "published"
            )
            glb = next(
                a
                for a in c.payload("asset_revision")["artifacts"]
                if a["role"] == "glb"
            )
            (release.folder(c, 1, True) / "model/asset.glb").write_bytes(b"damaged")
            assert release.catalog(c)[0]["state"] == "degraded"
            assert c.blob(glb).startswith(b"glTF")
            assert release.catalog(c)[0]["state"] == "degraded"
        print(case, "OK")


if __name__ == "__main__":
    for case in ("prepared", "marker", "after", "commit", "identity", "dependency"):
        exercise(Path(sys.argv[1]), case)
