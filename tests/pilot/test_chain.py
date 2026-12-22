import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from packages.storage.local import Store
from packages.pipeline.core import Chain, INPUTS, GATES, Fault, now
from packages.pipeline.draft import draft, defaults
from packages.pipeline.jobs import queue, claim, guard


class Pilot(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = Store(Path(temp.name))
        ctx = self.store.transaction(True)
        db = ctx.__enter__()
        self.addCleanup(ctx.__exit__, None, None, None)
        db.execute("insert into projects values('demo','demo','today',0,0)")
        self.c = Chain(self.store, db, "demo", "local")
        draft(self.c, defaults())

    def approve(self):
        for k in INPUTS:
            self.c.review(
                dict(
                    target_ref=self.c.h[k],
                    gate=GATES[k],
                    reason="isolated test",
                    decision="approve",
                    evidence_refs=[],
                    waived_advisory_codes=[],
                )
            )

    def test_gate(self):
        c = self.c
        with self.assertRaises(Fault):
            queue(c)
        c.actor = "automation"
        with self.assertRaises(Fault):
            self.approve()
        with self.assertRaises(Fault):
            c.record(dict(c.h["asset_spec"], content_sha256="0" * 64))
        with self.assertRaises(Fault):
            Chain(self.store, c.db, "other").record(c.h["asset_spec"])

    def test_job(self):
        c = self.c
        self.approve()
        r = queue(c)
        self.assertEqual(queue(c), r)
        j = c.s["jobs"][r["job_id"]]
        a = claim(c, j)
        c.save()
        self.assertIsNone(claim(c, j))
        guard(c, j, a)
        with self.assertRaises(Fault):
            guard(c, j, dict(a, fence=0))
        a["lease_expires_at"] = now(-1)
        with self.assertRaises(Fault):
            guard(c, j, a)
        draft(c, dict(defaults(), name="new"))
        with self.assertRaises(Fault):
            queue(c)

    def test_expiry_and_state(self):
        from packages.pipeline.jobs import action, finish

        c = self.c
        self.approve()
        r = queue(c)
        j = c.s["jobs"][r["job_id"]]

        def send(op):
            return action(
                c,
                dict(
                    job_id=r["job_id"],
                    reason="test",
                    action=op,
                    expected_row_version=r["row_version"],
                    evidence_refs=[],
                ),
            )

        send("pause")
        self.assertIsNone(claim(c, j))
        send("resume")
        a = claim(c, j)
        send("cancel")
        with self.assertRaises(Fault):
            guard(c, j, a)
        finish(c, j, "cancelled")
        with self.assertRaises(Fault):
            send("resume")
        c.save()

    def test_invalidation(self):
        c = self.c
        self.approve()
        r = queue(c)
        j = c.s["jobs"][r["job_id"]]
        a = claim(c, j)
        d = defaults()
        d["plan"]["notes"] = "edited"
        draft(c, d)
        self.assertTrue(c.approval("asset_spec"))
        self.assertFalse(c.approval("model_plan"))
        with self.assertRaises(Fault):
            guard(c, j, a)

    def test_pause_budget(self):
        from packages.pipeline.jobs import action, finish

        self.approve()
        c = self.c
        r = queue(c)
        j = c.s["jobs"][r["job_id"]]

        def send(op):
            return action(
                c,
                dict(
                    job_id=r["job_id"],
                    action=op,
                    expected_row_version=r["row_version"],
                    reason="test",
                    evidence_refs=[],
                    rerun_nonce="fresh",
                ),
            )

        for _ in range(3):
            send("pause")
            send("resume")
        self.assertEqual(r["attempts"], [])
        claim(c, j)
        send("pause")
        finish(c, j, "paused")
        send("resume")
        claim(c, j)
        with self.assertRaises(Fault):
            send("pause")
        finish(c, j, "failed")
        self.assertIsNone(claim(c, j))
        self.assertEqual(len(r["attempts"]), r["max_attempts"])
        new = send("retry")
        self.assertNotEqual(new["job_id"], r["job_id"])
        self.assertEqual(new["attempts"], [])
        self.assertEqual(r["status"], "failed")
