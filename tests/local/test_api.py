import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from apps.api.main import build
from packages.storage.local import Store

URL = "http://127.0.0.1:8766"


class Local(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.connect()

    def connect(self):
        self.store = Store(self.root)
        self.c = TestClient(
            build(self.store, 8766), base_url=URL, headers={"Origin": URL}
        )
        self.assertEqual(self.c.get("/projects").status_code, 401)
        token = (self.root / "pair.key").read_text()
        result = self.c.post("/pair", headers={"X-Pair": token})
        self.c.headers.update(
            {"X-CSRF-Token": result.json()["csrf"], "Idempotency-Key": "first"}
        )
        self.assertEqual(
            self.c.post("/pair", headers={"X-Pair": token}).status_code, 401
        )

    def create(self, name="Pilot", key="first"):
        return self.c.post(
            "/projects",
            json={"name": name, "target": "godot4"},
            headers={"Idempotency-Key": key},
        )

    def test_lifecycle(self):
        p = self.create()
        self.assertEqual(p.status_code, 201)
        self.assertEqual(self.create().json(), p.json())
        self.assertEqual(self.create("Other").status_code, 409)
        path = "/projects/" + p.json()["project_id"]
        update = {"name": "Renamed", "expected_row_version": 0}
        self.assertEqual(self.c.patch(path, json=update).headers["etag"], '"1"')
        self.assertEqual(
            self.c.patch(
                path, json=update, headers={"Idempotency-Key": "again"}
            ).status_code,
            409,
        )
        self.connect()
        self.assertEqual(self.c.get(path).json()["name"], "Renamed")
        for tag, status in [('W/"1"', 422), ('"0"', 409), ('"1"', 204), ('"1"', 204)]:
            self.assertEqual(
                self.c.delete(path, headers={"If-Match": tag}).status_code, status
            )
        self.assertEqual(self.c.get("/projects").json()["items"], [])
        with self.store.transaction() as db:
            self.assertEqual(
                tuple(
                    db.execute(
                        "select name,archived,row_version from projects"
                    ).fetchone()
                ),
                ("Renamed", 1, 2),
            )

    def test_security(self):
        path = "/projects/" + self.create().json()["project_id"]
        for h in ("Origin", "Host", "X-CSRF-Token"):
            self.assertEqual(
                self.c.post("/projects", headers={h: "bad"}).status_code, 403
            )
        for obj in (
            {"name": " ", "target": "godot4"},
            {"actor_id": "human", "name": "n", "target": "godot4"},
        ):
            self.assertEqual(self.c.post("/projects", json=obj).status_code, 422)
        with self.store.transaction(True) as db:
            db.execute("update members set actor='other'")
        self.assertEqual(self.c.get(path).status_code, 403)
        self.assertEqual(self.c.get("/projects").json()["items"], [])
        self.assertEqual(
            self.c.delete(path, headers={"If-Match": '"0"'}).status_code, 403
        )

    def test_cursor(self):
        for i in range(21):
            self.create(str(i), str(i))
        page = self.c.get("/projects").json()
        self.assertEqual(len(page["items"]), 20)
        self.assertEqual(
            self.c.get("/projects?cursor=" + page["next_cursor"]).json()["items"][0][
                "name"
            ],
            "20",
        )
        self.assertEqual(self.c.get("/projects?limit=101").status_code, 422)

    def test_probes(self):
        with patch.dict(
            os.environ, BLENDER_PATH="/missing/Blender", GODOT_PATH="/missing/Godot"
        ):
            self.assertFalse(
                any(t["available"] for t in self.c.get("/capabilities").json().values())
            )
        self.assertEqual(self.c.get("/ready").status_code, 200)
        self.store.files.rmdir()
        self.assertEqual(self.c.get("/ready").status_code, 503)
        self.assertEqual(self.c.get("/health").status_code, 200)

    def test_migration(self):
        with self.store.transaction(True) as db:
            db.execute("pragma user_version=99")
        self.assertEqual(self.c.get("/ready").json()["blockers"], ["migration"])
        with self.assertRaises(RuntimeError):
            Store(self.root)

    def test_boundaries(self):
        import json
        from jsonschema import Draft202012Validator

        schema = json.loads(Path("contracts/v0.1/domain.schema.json").read_bytes())
        p = self.create().json()
        Draft202012Validator(schema).validate(p)
        path = "/projects/" + p["project_id"]
        self.assertEqual(
            self.c.request(
                "DELETE", path, json={}, headers={"If-Match": '"0"'}
            ).status_code,
            422,
        )
        self.assertEqual(self.c.get("/projects?limit=1&limit=2").status_code, 422)
        self.assertEqual(self.c.get("/projects/!").status_code, 422)
        with self.store.transaction(True) as db:
            db.execute("update members set role='reader'")
        self.assertEqual(self.c.get(path).status_code, 200)
        self.assertEqual(
            self.c.delete(path, headers={"If-Match": '"0"'}).status_code, 403
        )

    def test_repair(self):
        import time
        from apps.api.pairing import issue, TTL

        path = self.root / "pair.key"

        def redeem(value):
            return self.c.post("/pair", headers={"X-Pair": value}).status_code

        issue(self.root)
        old = path.read_text()
        issue(self.root)
        self.assertEqual(redeem(old), 401)
        expired = path.read_text()
        os.utime(path, (time.time() - TTL - 1,) * 2)
        self.assertEqual(redeem(expired), 401)
        self.assertEqual(self.c.get("/session").status_code, 200)
        with patch("apps.api.main.time.time", return_value=time.time() + 43201):
            self.assertEqual(self.c.get("/session").status_code, 401)
        self.assertEqual(self.c.get("/session").status_code, 401)
        issue(self.root)
        fresh = path.read_text()
        self.assertEqual(redeem(fresh), 200)
        self.assertEqual(redeem(fresh), 401)
        self.assertEqual(self.c.get("/projects").status_code, 200)

    def test_probe_rollback_and_failure(self):
        self.create()
        self.assertEqual(self.c.get("/ready").status_code, 200)
        with self.store.transaction(True) as db:
            self.assertEqual(
                db.execute("select count(*) from receipts").fetchone()[0], 1
            )
            db.execute("""CREATE TRIGGER deny_write BEFORE INSERT ON receipts
                          BEGIN SELECT RAISE(ABORT,'write denied'); END""")
        self.assertEqual(self.c.get("/ready").status_code, 503)
        self.assertEqual(self.c.get("/health").status_code, 200)
        self.assertEqual(len(self.c.get("/projects").json()["items"]), 1)
