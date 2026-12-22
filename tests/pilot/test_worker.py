import unittest, tempfile, sys
from pathlib import Path
from packages.pipeline.worker import check, execute, Fault
from packages.pipeline.draft import defaults, PARTS


class Worker(unittest.TestCase):
    def test_limits(self):
        for field, value in [
            ("op", "python"),
            ("component_id", "alien"),
            ("material_id", "missing"),
            ("location_m", [float("inf"), 0, 0]),
        ]:
            d = defaults()
            d["required_components"] = PARTS
            d["plan"]["operations"][0][field] = value
            with self.assertRaises(Fault):
                check(d["plan"], d)

    def test_process(self):
        with tempfile.TemporaryDirectory() as t:
            for code, timeout in [
                ("raise SystemExit(1)", 3),
                ("import time;time.sleep(5)", 0.1),
            ]:
                with self.assertRaises(Fault):
                    execute(
                        [sys.executable, "-c", code],
                        Path(t),
                        Path(t) / "log",
                        lambda pid: None,
                        timeout,
                    )

    def test_cancel_and_disk(self):
        import os

        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            pids = []

            def stop(pid):
                pids.append(pid)
                raise Fault(409, "fenced")

            with self.assertRaises(Fault):
                execute(
                    [sys.executable, "-c", "import time;time.sleep(15)"],
                    root,
                    root / "log",
                    stop,
                )
            with self.assertRaises(ProcessLookupError):
                os.kill(pids[0], 0)
            with (root / "large").open("wb") as f:
                f.truncate(129 * 1024**2)
            with self.assertRaises(Fault) as err:
                execute(
                    [sys.executable, "-c", "import time;time.sleep(15)"],
                    root,
                    root / "log",
                    lambda pid: None,
                )
            self.assertEqual(err.exception.code, "disk_limit")
