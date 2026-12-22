import tempfile, unittest
from pathlib import Path
from packages.pipeline.core import Chain, Fault, INPUTS, GATES
from packages.pipeline.jobs import queue
from packages.pipeline.coordinator import acquire, work
from packages.pipeline.draft import defaults, draft
from packages.storage.local import Store


class Measurements(unittest.TestCase):
    def test_actual_wrong_width(self):
        with tempfile.TemporaryDirectory() as t:
            store = Store(Path(t))
            with store.transaction(True) as db:
                db.execute("insert into projects values('demo','demo','today',0,0)")
                c = Chain(store, db, "demo", "local")
                d = defaults()
                d["dimensions_m"]["width"] = 1.05
                draft(c, d)
                for k in INPUTS:
                    c.review(
                        dict(
                            target_ref=c.h[k],
                            gate=GATES[k],
                            reason="isolated negative",
                            decision="approve",
                            evidence_refs=[],
                            waived_advisory_codes=[],
                        )
                    )
                queue(c)
                c.save()
            work(store, *acquire(store))
            with store.transaction() as db:
                c = Chain(store, db, "demo", "local")
                report = c.payload("technical")
                checks = {x["code"]: x for x in report["checks"]}
                self.assertEqual(report["summary"], "blocked")
                self.assertEqual(
                    [k for k, v in checks.items() if v["result"] == "fail"],
                    ["DIMENSIONS"],
                )
                self.assertEqual(checks["UV"]["result"], "not_applicable")
                self.assertEqual(checks["LOD"]["result"], "not_applicable")
                self.assertTrue(all(v["evidence"] for v in checks.values()))
                self.assertAlmostEqual(c.s["stats"]["size"][0], 0.95)
                with self.assertRaises(Fault) as error:
                    c.review(
                        dict(
                            target_ref=c.h["asset_revision"],
                            gate="model",
                            reason="isolated negative",
                            decision="approve",
                            evidence_refs=[c.h["technical"], c.h["godot"]],
                            waived_advisory_codes=[],
                        )
                    )
                self.assertEqual(error.exception.code, "missing_checks_technical")
                with self.assertRaises(Fault):
                    queue(c, "release_prepare")
