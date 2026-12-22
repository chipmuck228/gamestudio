"""Only used by the isolated restart test."""

import bpy
import time
from pathlib import Path

Path("started").touch()
time.sleep(2)
bpy.ops.wm.save_as_mainfile(filepath=str(Path.cwd() / "old.blend"))
