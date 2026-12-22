"""Blender-only isolated smoke: recolor the mint material in an edit copy."""

import bpy
from pathlib import Path

p = Path(bpy.data.filepath)
assert p.parent.parent.name == "manual" and p.name == "asset.blend"
bpy.data.materials["mint"].node_tree.nodes["Principled BSDF"].inputs[
    "Base Color"
].default_value = (0.4, 0.06, 0.75, 1)
bpy.ops.wm.save_as_mainfile(filepath=str(p))
