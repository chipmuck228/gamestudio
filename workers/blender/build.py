"""Only the reviewed box operation is supported. No expressions or callbacks."""

import bpy, sys, json, math
from pathlib import Path
from mathutils import Vector

root = Path(sys.argv[-1])
params = json.loads((root / "input.json").read_bytes())
out = root / "output"
mode = sys.argv[-2]
bpy.ops.wm.read_factory_settings(use_empty=True)
if mode == "roundtrip":
    bpy.ops.import_scene.gltf(filepath=str(out / "asset.glb"))
elif mode == "manual":
    bpy.ops.wm.open_mainfile(
        filepath=str(root / "manual.blend"), load_ui=False, use_scripts=False
    )
    if (
        bpy.data.libraries
        or bpy.data.texts
        or bpy.utils.blend_paths()
        or any(
            x.type != "MESH" or x.modifiers or x.animation_data
            for x in bpy.data.objects
        )
    ):
        raise ValueError("Unsupported manual dependencies")
else:
    materials = {}
    for m in params["plan"]["materials"]:
        mat = bpy.data.materials.new(m["material_id"])
        mat.use_nodes = True
        node = mat.node_tree.nodes.get("Principled BSDF")
        node.inputs["Base Color"].default_value = [
            (int(m["base_color"][i : i + 2], 16) / 255) ** 2.2 for i in (1, 3, 5)
        ] + [1]
        node.inputs["Roughness"].default_value = m["roughness"]
        node.inputs["Metallic"].default_value = m["metallic"]
        materials[m["material_id"]] = mat
    for op in params["plan"]["operations"]:
        if op["op"] != "box":
            raise ValueError("unknown operation")
        bpy.ops.mesh.primitive_cube_add(size=1, location=op["location_m"])
        obj = bpy.context.object
        obj.name = op["component_id"] + "__" + op["op_id"]
        obj.scale = op["params"]["size_m"]
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        obj.data.materials.append(materials[op["material_id"]])
scene = bpy.context.scene
scene.unit_settings.system = "METRIC"
scene.unit_settings.scale_length = 1
verts = []
triangles = 0
components = set()
minimum_area = float("inf")
minimum_det = float("inf")
materials = set()
panel = []
for obj in scene.objects:
    if obj.type != "MESH":
        raise ValueError("only static geometry")
    if obj.matrix_world.to_3x3().determinant() <= 0 or any(x <= 0 for x in obj.scale):
        raise ValueError("transform")
    mesh = obj.data
    mesh.calc_loop_triangles()
    if not mesh.loop_triangles or any(t.area < 1e-10 for t in mesh.loop_triangles):
        raise ValueError("degenerate")
    if not mesh.materials or any(
        m is None
        or not m.use_nodes
        or any(n.type in ("TEX_IMAGE", "SCRIPT", "GROUP") for n in m.node_tree.nodes)
        for m in mesh.materials
    ):
        raise ValueError("material")
    minimum_area = min(minimum_area, min(t.area for t in mesh.loop_triangles))
    minimum_det = min(minimum_det, obj.matrix_world.to_3x3().determinant())
    materials.update(m.name for m in mesh.materials)
    if obj.name.startswith("panel__"):
        panel.append(list(obj.matrix_world.translation))
    components.add(obj.name.split("__")[0])
    triangles += len(mesh.loop_triangles)
    verts.extend(obj.matrix_world @ v.co for v in mesh.vertices)
if not all(math.isfinite(x) for v in verts for x in v):
    raise ValueError("nonfinite")
stats = dict(
    min=[min(v[i] for v in verts) for i in range(3)],
    max=[max(v[i] for v in verts) for i in range(3)],
    triangles=triangles,
    minimum_area=minimum_area,
    minimum_det=minimum_det,
    materials=sorted(materials),
    right_front=any(x > 0.1 and y < -0.32 for x, y, z in panel),
    components=sorted(components),
    version=bpy.app.version_string,
)
(out / (mode + ".json")).write_text(json.dumps(stats))
if mode != "roundtrip":
    bpy.ops.wm.save_as_mainfile(filepath=str(out / "asset.blend"))
    bpy.ops.export_scene.gltf(
        filepath=str(out / "asset.glb"),
        export_format="GLB",
        export_yup=True,
        export_cameras=False,
        export_lights=False,
    )
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 12
    scene.cycles.use_denoising = True
    scene.render.resolution_percentage = 100
    scene.render.resolution_x = 512
    scene.render.resolution_y = 640
    scene.world = bpy.data.worlds.new("Studio")
    scene.world.color = (0.45, 0.48, 0.55)
    for point, power in [((-3, -4, 5), 550), ((3, 1, 4), 450)]:
        bpy.ops.object.light_add(type="AREA", location=point)
        lamp = bpy.context.object
        lamp.data.energy = power
        lamp.data.size = 4
        lamp.rotation_euler = (
            (Vector((0, 0, 1)) - lamp.location).to_track_quat("-Z", "Y").to_euler()
        )
    bpy.ops.object.camera_add(location=(2, -5, 2.45))
    scene.camera = cam = bpy.context.object
    cam.rotation_euler = (
        (Vector((0, 0, 0.91)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    )
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = 2.45
    for name, location in [
        ("preview", (2, -5, 2.45)),
        ("front", (0, -5, 0.91)),
        ("right", (5, 0, 0.91)),
        ("top", (0, 0, 5)),
    ]:
        cam.location = location
        cam.rotation_euler = (
            (Vector((0, 0, 0.91)) - cam.location).to_track_quat("-Z", "Y").to_euler()
        )
        if name != "preview":
            scene.render.resolution_percentage = 50
            scene.cycles.samples = 4
        scene.render.filepath = str(out / (name + ".png"))
        bpy.ops.render.render(write_still=True)
