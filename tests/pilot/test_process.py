"""Kill the coordinating Python process, never a recovered PID."""

import sys, os, time, tempfile, subprocess, unittest
from pathlib import Path
from packages.pipeline.core import Chain, now, INPUTS, GATES
from packages.pipeline.draft import draft, defaults
from packages.pipeline.jobs import queue, action
from packages.pipeline.coordinator import pulses, acquire
from packages.pipeline.worker import execute, tool
from packages.storage.local import Store


def init(path):
    store = Store(path)
    with store.transaction(True) as db:
        db.execute("insert into projects values('demo','demo','today',0,0)")
        c = Chain(store, db, "demo", "local")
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
        queue(c)
        c.save()
    return store


def child(path, case):
    store = Store(path)
    pid, jid, a = acquire(store)
    pulse = pulses(store, pid, jid, a)
    marker = path / "started"

    def starting():
        pulse.starting()
        if case == "before":
            os._exit(77)

    def beat(group):
        if case == "unregistered":
            os._exit(77)
        pulse(group)
        if case == "registered":
            os._exit(77)
        if marker.exists():
            if case == "cancel":
                with store.transaction(True) as db:
                    c = Chain(store, db, pid)
                    r = c.s["jobs"][jid]["record"]
                    action(
                        c,
                        dict(
                            job_id=jid,
                            reason="test",
                            action="cancel",
                            expected_row_version=r["row_version"],
                            evidence_refs=[],
                        ),
                    )
                    c.save()
            os._exit(77)

    beat.starting = starting
    args = [
        sys.executable,
        "-c",
        "from pathlib import Path;import time;Path('started').touch();time.sleep(2)",
    ]
    if case == "blender":
        args = [
            tool("Blender"),
            "-b",
            "--factory-startup",
            "--disable-autoexec",
            "--python-exit-code",
            "1",
            "--python",
            str(Path(__file__).with_name("restart_blender.py").resolve()),
        ]
    execute(args, path, path / "worker.log", beat)


class Restart(unittest.TestCase):
    def exercise(self, case):
        with tempfile.TemporaryDirectory() as t:
            path = Path(t)
            init(path)
            result = subprocess.run(
                [sys.executable, __file__, t, case],
                env=dict(os.environ, PYTHONPATH=str(Path.cwd())),
                timeout=25,
            )
            self.assertEqual(result.returncode, 77)
            store = Store(path)
            with store.transaction(True) as db:
                c = Chain(store, db, "demo")
                j = next(iter(c.s["jobs"].values()))
                j["record"]["attempts"][-1]["lease_expires_at"] = now(-1)
                self.assertEqual(
                    j["launch"]["phase"],
                    "starting" if case in ("before", "unregistered") else "registered",
                )
                c.save()
            running = case in ("live", "cancel", "blender")
            self.assertEqual((path / "started").exists(), running)
            if running:
                self.assertIsNone(acquire(store))
                with store.transaction() as db:
                    self.assertEqual(
                        Chain(store, db, "demo").s["jobs"][j["record"]["job_id"]][
                            "record"
                        ]["active_attempt_id"],
                        j["record"]["active_attempt_id"],
                    )
            for _ in range(100):
                acquire(store)
                with store.transaction(True) as db:
                    c = Chain(store, db, "demo")
                    r = c.s["jobs"][j["record"]["job_id"]]["record"]
                    if not r["active_attempt_id"]:
                        if case == "cancel":
                            self.assertEqual(r["status"], "cancelled")
                            return
                        self.assertEqual(r["status"], "retry_wait")
                        r["not_before"] = now(-1)
                        c.save()
                        break
                time.sleep(0.1)
            self.assertEqual(acquire(store)[2]["fence"], 2)
            if case == "blender":
                self.assertTrue(
                    (path / "old.blend").read_bytes().startswith(b"BLENDER")
                )
            if not running:
                self.assertFalse((path / "started").exists())

    def test_before(self):
        self.exercise("before")

    def test_unregistered(self):
        self.exercise("unregistered")

    def test_registered(self):
        self.exercise("registered")

    def test_live(self):
        self.exercise("live")

    def test_cancel(self):
        self.exercise("cancel")

    def test_blender(self):
        self.exercise("blender")

    def test_unknown_identity(self):
        with tempfile.TemporaryDirectory() as t:
            store = init(Path(t))
            pid, jid, a = acquire(store)
            for group in [os.getpgrp(), None]:
                with store.transaction(True) as db:
                    c = Chain(store, db, pid)
                    j = c.s["jobs"][jid]
                    j["launch"].update(
                        phase="registered", pgid=os.getpgrp(), token="test"
                    )
                    j["process"] = group
                    j["record"]["attempts"][-1]["lease_expires_at"] = now(-1)
                    c.save()
                self.assertIsNone(acquire(store))
                os.killpg(os.getpgrp(), 0)


if __name__ == "__main__":
    child(Path(sys.argv[1]), sys.argv[2])
