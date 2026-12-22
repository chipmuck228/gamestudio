import unittest, tempfile, os
from pathlib import Path
from fastapi.testclient import TestClient
from apps.api.main import build
from packages.storage.local import Store
from packages.pipeline.draft import defaults
from packages.pipeline.core import safe, put, read, sha, Fault
from packages.pipeline.release import rename_exclusive


class Security(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        self.store = Store(self.root)
        url = "http://127.0.0.1:19878"
        self.client = TestClient(
            build(self.store, 19878), base_url=url, headers={"Origin": url}
        )
        self.assertEqual(
            self.client.get("/api/v1/projects/test/assets").status_code, 401
        )
        code = (self.root / "pair.key").read_text()
        csrf = self.client.post("/pair", headers={"X-Pair": code}).json()["csrf"]
        self.client.headers.update({"X-CSRF-Token": csrf, "Idempotency-Key": "pilot"})
        self.pid = self.client.post(
            "/projects", json={"name": "test", "target": "godot4"}
        ).json()["project_id"]
        self.path = "/api/v1/projects/" + self.pid + "/"
        self.body = {"expected_row_version": 0, "draft": defaults()}

    def post(self, path, data, **headers):
        return self.client.post(self.path + path, json=data, headers=headers)

    def test_api(self):
        path = "assets/P05/draft"
        self.assertEqual(
            self.post(path, self.body, **{"X-CSRF-Token": "bad"}).status_code, 403
        )
        first = self.post(path, self.body)
        self.assertEqual(first.status_code, 201)
        self.assertEqual(self.post(path, self.body).json(), first.json())
        self.assertEqual(
            self.post(path, dict(self.body, expected_row_version=1)).status_code, 409
        )
        self.assertEqual(
            self.post(path, self.body, **{"Idempotency-Key": "new"}).status_code, 409
        )
        s = self.client.get(self.path + "assets").json()
        self.assertEqual(
            self.post(
                "records",
                {"command": "new_revision", "payload": {"kind": "asset_revision"}},
            ).status_code,
            422,
        )
        self.assertEqual(
            self.post(
                "reviews", {"command": "submit_review", "payload": {"actor": "human"}}
            ).status_code,
            422,
        )
        self.assertEqual(
            self.post(
                "assets/P05/build",
                {
                    "command": "queue_build",
                    "payload": {
                        "plan_ref": s["heads"]["model_plan"],
                        "rerun_nonce": None,
                    },
                },
            ).status_code,
            409,
        )
        digest = next(iter(s["files"]))
        url = self.path + "artifacts/" + digest + "/content"
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(
            self.client.get(
                self.path + "artifacts/%2e%2e%2fsecret/content"
            ).status_code,
            404,
        )
        with self.store.transaction(True) as db:
            db.execute("update members set role='reader'")
        self.assertEqual(self.post(path, self.body).status_code, 403)
        with self.store.transaction(True) as db:
            db.execute("update members set actor='other'")
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_paths(self):
        (self.root / "link").symlink_to(self.root)
        for part in ["link", "..", "../outside", "/tmp"]:
            with self.assertRaises(Fault):
                safe(self.root, part)
        file = self.root / "test"
        put(file, b"a")
        put(file, b"a")
        with self.assertRaises(Fault):
            put(file, b"b")
        file.write_bytes(b"b")
        with self.assertRaises(Fault):
            read(file, sha(b"a"))
        (self.root / "one").mkdir()
        (self.root / "two").mkdir()
        with self.assertRaises(OSError):
            rename_exclusive(self.root / "one", self.root / "two")

    def test_migration(self):
        with self.store.transaction(True) as db:
            for table in ["pilot", "events", "intents"]:
                db.execute("drop table " + table)
            db.execute("pragma user_version=1")
        with Store(self.root).transaction() as db:
            self.assertEqual(db.execute("pragma user_version").fetchone()[0], 2)
            self.assertEqual(
                db.execute("select project_id from members").fetchone()[0], self.pid
            )
            self.assertEqual(
                db.execute("select count(*) from receipts").fetchone()[0], 1
            )

    def test_lease_restart(self):
        from packages.pipeline.core import Chain, GATES, INPUTS, now
        from packages.pipeline.draft import draft
        from packages.pipeline.jobs import queue, claim, guard
        from packages.pipeline.coordinator import acquire

        with self.store.transaction(True) as db:
            c = Chain(self.store, db, self.pid, "local")
            draft(c, defaults())
            for k in INPUTS:
                c.review(
                    dict(
                        target_ref=c.h[k],
                        gate=GATES[k],
                        reason="test",
                        decision="approve",
                        evidence_refs=[],
                        waived_advisory_codes=[],
                    )
                )
            jid = queue(c)["job_id"]
            j = c.s["jobs"][jid]
            a = claim(c, j)
            a["lease_expires_at"] = now(-1)
            j["process"] = os.getpgrp()
            c.save()
        self.assertIsNone(acquire(self.store))
        with self.store.transaction(True) as db:
            c = Chain(self.store, db, self.pid)
            j = c.s["jobs"][jid]
            self.assertEqual(j["record"]["status"], "running")
            j["process"] = None
            c.save()
        self.assertIsNone(acquire(self.store))
        with self.store.transaction(True) as db:
            c = Chain(self.store, db, self.pid)
            r = c.s["jobs"][jid]["record"]
            self.assertEqual(r["status"], "retry_wait")
            r["not_before"] = now(-1)
            c.save()
        new = acquire(self.store)[2]
        self.assertEqual(new["fence"], 2)
        with self.store.transaction(True) as db:
            c = Chain(self.store, db, self.pid)
            j = c.s["jobs"][jid]
            with self.assertRaises(Fault):
                guard(c, j, a)
            j["record"]["attempts"][-1]["lease_expires_at"] = now(-1)
            c.save()
        self.assertIsNone(acquire(self.store))
        with self.store.transaction() as db:
            self.assertEqual(
                Chain(self.store, db, self.pid).s["jobs"][jid]["record"]["status"],
                "failed",
            )
