import sys, uuid

sys.path.insert(0, "tests/local")
import test_api


def sample():
    return dict(
        name="Spring",
        art_direction="Dawn",
        negative_constraints=["No logos"],
        palette=["#eebbaa"],
        geometry_style="soft",
        material_style="flat",
        character_heads=None,
        camera=dict(pitch_degrees=45, yaw_degrees=0, projection="orthographic"),
        unit="m",
        target="godot4",
        reference_images=[],
        budgets=[
            dict(
                category="prop",
                max_triangles=1200,
                max_texture_edge=512,
                lod_required=False,
            )
        ],
    )


class Styles(test_api.unittest.TestCase):
    connect = test_api.Local.connect
    create = test_api.Local.create

    def setUp(self):
        test_api.Local.setUp(self)
        self.pid = self.create().json()["project_id"]
        self.url = f"/api/v1/projects/{self.pid}/styles"

    def read(self):
        r = self.c.get(self.url)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def post(self, path, cmd, p, status=200, confirm="", key=None):
        r = self.c.post(
            self.url + "/" + path,
            json=dict(command=cmd, payload=p),
            headers={"Idempotency-Key": key or uuid.uuid4().hex, "X-Confirm": confirm},
        )
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def save(self, v, ref=None, status=200, **changes):
        self.post(
            "records",
            "new_revision",
            dict(
                kind="style_profile",
                entity_id=ref and ref["entity_id"],
                base_ref=ref,
                input_refs=[],
                expected_row_version=v,
                payload={**sample(), **changes},
            ),
            status,
        )

    def review(self, t, v, d="approve", status=200):
        self.post(
            "reviews",
            "submit_review",
            dict(
                target_ref=t,
                decision=d,
                gate="style",
                reason="checked",
                evidence_refs=[],
                waived_advisory_codes=[],
                expected_row_version=v,
            ),
            status,
            "budget-production-" + t["content_sha256"],
        )

    def test_lifecycle(self):
        self.save(0)
        t = self.read()["history"][0]["ref"]

        def select(v, status=200):
            self.post(
                "select",
                "select_style",
                dict(target_ref=t, expected_row_version=v),
                status,
            )

        select(1, 409)
        self.review(t, 1)
        select(2)
        self.save(3)
        self.connect()
        self.assertEqual(self.read()["current"], t)
        self.review(t, 4, "revoke")
        self.assertIsNone(self.read()["current"])
        self.review(t, 5)
        select(6)
        self.save(7, t, name="New")
        self.review(t, 8, status=409)
        self.assertIsNone(self.read()["current"])
        self.assertEqual(len(self.read()["heads"]), 2)
        self.assertEqual(self.read()["history"][0]["record"]["payload"], sample())

    def test_validation(self):
        for change in [
            dict(palette=["red"]),
            dict(extra=True),
            dict(budgets=sample()["budgets"] * 2),
            dict(reference_images=[{}]),
        ]:
            self.save(0, status=422, **change)
        self.save(1, status=409)

    def test_isolation(self):
        self.save(0)
        t = self.read()["history"][0]["ref"]
        self.url = self.url.replace(
            self.pid, self.create(key="other").json()["project_id"]
        )
        self.review(t, 0, status=409)

    def test_gateway(self):
        from packages.pipeline import style_jobs as jobs
        from unittest.mock import patch

        p = dict(brief="春天", source_artifacts=[])
        self.post("suggest", "suggest_style", p, 409)
        with patch.dict("os.environ", STYLE_PROVIDER="synthetic", STYLE_TEST="1"):
            first = self.post("suggest", "suggest_style", p, key="stable")
            self.assertEqual(
                first, self.post("suggest", "suggest_style", p, key="stable")
            )
            self.post(
                "suggest", "suggest_style", dict(p, brief="other"), 409, key="stable"
            )
            jobs.tick(self.store, jobs.Synthetic())
            self.assertEqual(self.read()["jobs"][0]["record"]["status"], "succeeded")
            self.assertIsNone(self.read()["current"])
            self.post("suggest", "suggest_style", p)
            with patch.object(
                jobs.Synthetic, "generate", side_effect=TimeoutError("secret")
            ):
                jobs.tick(self.store, jobs.Synthetic())
            jobs.tick(self.store, jobs.Synthetic())
            last = self.read()["jobs"][-1]
            self.assertEqual(last["record"]["status"], jobs.UNKNOWN)
            self.assertIsNone(last["actual"])
            self.assertNotIn("secret", str(last))
            self.post("suggest", "suggest_style", p)
            self.post("suggest", "suggest_style", p, 409)

    def test_crash_and_reconcile(self):
        from packages.pipeline import style_jobs as jobs
        from unittest.mock import patch

        with patch.dict("os.environ", STYLE_PROVIDER="synthetic", STYLE_TEST="1"):
            self.post(
                "suggest", "suggest_style", dict(brief="sun", source_artifacts=[])
            )
            with patch.object(jobs, "settle", side_effect=RuntimeError):
                with self.assertRaises(RuntimeError):
                    jobs.tick(self.store, jobs.Synthetic())
            self.connect()
            with self.store.transaction(True) as db:
                j = jobs.jobs(db)[0]
                j["record"]["attempts"][0]["lease_expires_at"] = jobs.now(-10)
                db.execute("UPDATE style_jobs SET body=?", (jobs.encode(j),))
                jobs.claim(db)
                with self.assertRaises(jobs.Fault):
                    jobs.guarded(db, j)
            r = self.read()["jobs"][0]["record"]
            self.assertEqual(r["status"], jobs.UNKNOWN)
            p = dict(
                job_id=r["job_id"],
                action="reconcile",
                expected_row_version=r["row_version"],
                reason="receipt",
                evidence_refs=[],
                rerun_nonce=None,
            )
            self.post("action", "job_action", p)
            self.post("action", "job_action", p, 409)
            self.assertEqual(len(self.read()["heads"]), 0)
            self.assertEqual(self.read()["jobs"][0]["record"]["status"], "failed")
            self.assertEqual(
                self.read()["jobs"][0]["record"]["error_code"], "expired_attempt"
            )

    def test_invalid_output(self):
        from packages.providers.style import parse, OpenAI
        from packages.pipeline.core import Fault, encode

        for content in [
            "{",
            encode(dict(sample(), approve=True)).decode(),
            encode(dict(sample(), budgets=[])).decode(),
        ]:
            with self.assertRaises((Fault, ValueError)):
                parse(content)
        for reason in ("length", "stop"):
            provider = OpenAI(
                "offline",
                lambda *a, **kw: dict(
                    choices=[dict(finish_reason=reason, message=dict(refusal="no"))]
                ),
            )
            with self.assertRaises(Fault):
                provider.generate("test", "id")

    def test_v2_reopen(self):
        with self.store.transaction(True) as db:
            for table in ("modules", "style_events", "style_jobs"):
                db.execute("DROP TABLE " + table)
            db.execute("INSERT INTO pilot VALUES(?,?)", (self.pid, "{}"))
            db.execute("INSERT INTO intents VALUES(?,1,'PREPARED','{}')", (self.pid,))
        self.connect()
        self.save(0)
        self.connect()
        with self.store.transaction() as db:
            self.assertEqual(db.execute("SELECT state FROM pilot").fetchone()[0], "{}")
            self.assertEqual(
                db.execute("SELECT state FROM intents").fetchone()[0], "PREPARED"
            )
            self.assertEqual(
                db.execute("SELECT count(*) FROM receipts").fetchone()[0], 2
            )
        self.assertEqual(self.read()["version"], 1)

    def test_tamper(self):
        self.save(0)
        with self.store.transaction(True) as db:
            db.execute("UPDATE style_events SET data=x'00'")
        self.assertEqual(self.c.get(self.url).status_code, 409)

    def test_budget_race(self):
        from concurrent.futures import ThreadPoolExecutor
        from unittest.mock import patch

        def submit(_):
            return self.c.post(
                self.url + "/suggest",
                json=dict(
                    command="suggest_style",
                    payload=dict(brief="garden", source_artifacts=[]),
                ),
                headers={"Idempotency-Key": uuid.uuid4().hex},
            ).status_code

        with (
            patch.dict("os.environ", STYLE_PROVIDER="synthetic", STYLE_TEST="1"),
            ThreadPoolExecutor(4) as pool,
        ):
            self.assertEqual(sorted(pool.map(submit, range(4))), [200, 200, 409, 409])

    def test_fenced_on_edit(self):
        from packages.pipeline import style_jobs as jobs
        from unittest.mock import patch

        self.save(0)
        t = self.read()["history"][0]["ref"]
        self.review(t, 1)
        self.post("select", "select_style", dict(target_ref=t, expected_row_version=2))
        with patch.dict("os.environ", STYLE_PROVIDER="synthetic", STYLE_TEST="1"):
            self.post(
                "suggest", "suggest_style", dict(brief="town", source_artifacts=[])
            )
            with self.store.transaction(True) as db:
                j = jobs.claim(db)
            self.save(3, t, name="New")
            with self.store.transaction() as db, self.assertRaises(jobs.Fault):
                jobs.guarded(db, j)
            self.assertEqual(self.read()["jobs"][0]["record"]["status"], "superseded")

    def test_review_transitions(self):
        self.save(0)
        t = self.read()["history"][0]["ref"]
        key = t["entity_id"]

        def decision(v, d):
            self.review(t, v, d)
            return self.read()["reviews"][key]["decision"]

        self.assertEqual(decision(1, "approve"), "approve")
        self.post("select", "select_style", dict(target_ref=t, expected_row_version=2))
        self.assertEqual(self.read()["current"], t)
        self.assertEqual(decision(3, "revoke"), "revoke")
        self.assertIsNone(self.read()["current"])
        self.assertEqual(decision(4, "approve"), "approve")
        self.post("select", "select_style", dict(target_ref=t, expected_row_version=5))
        self.assertEqual(self.read()["current"], t)
        self.assertEqual(decision(6, "revoke"), "revoke")
        self.assertEqual(decision(7, "reject"), "reject")
        self.assertEqual(decision(8, "approve"), "approve")
        self.assertEqual(decision(9, "revoke"), "revoke")
        self.assertEqual(decision(10, "request_changes"), "request_changes")
        self.assertEqual(decision(11, "approve"), "approve")
