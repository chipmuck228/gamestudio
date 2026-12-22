extends SceneTree

func _initialize():
    verify.call_deferred()

func verify():
    var packed = load("res://asset.glb")
    if not packed:
        quit(1)
        return
    var model = packed.instantiate()
    var wrapper = StaticBody3D.new()
    root.add_child(wrapper)
    wrapper.add_child(model)
    var bounds = AABB()
    var first = true
    var right = false
    var faces = 0
    for node in model.find_children("*", "MeshInstance3D", true, false):
        var box = node.global_transform * node.get_aabb()
        bounds = box if first else bounds.merge(box)
        first = false
        if node.name.begins_with("panel") and box.get_center().x > 0.1 and box.get_center().z > 0.32:
            right = true
        for i in node.mesh.get_surface_count():
            var mat = node.get_active_material(i)
            if not mat or not mat is StandardMaterial3D or mat.albedo_texture:
                quit(2)
                return
        faces += node.mesh.get_faces().size() / 3
    var collider = CollisionShape3D.new()
    collider.shape = BoxShape3D.new()
    collider.shape.size = bounds.size
    collider.position = bounds.get_center()
    wrapper.add_child(collider)
    print("PILOT ",JSON.stringify({"size":[bounds.size.x,bounds.size.y,bounds.size.z],"triangles":faces,"right_front":right,"base":bounds.position.y}))
    if not right or not bounds.get_center().is_equal_approx(Vector3(0,bounds.size.y/2,0)) or not collider.shape.size.is_equal_approx(bounds.size) or not collider.position.is_equal_approx(bounds.get_center()):
        quit(3)
        return
    quit(0)
