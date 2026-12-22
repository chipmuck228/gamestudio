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
    print("PILOT ",JSON.stringify({"size":[bounds.size.x,bounds.size.y,bounds.size.z],"center":[bounds.get_center().x,bounds.get_center().y,bounds.get_center().z],"collision_size":[collider.shape.size.x,collider.shape.size.y,collider.shape.size.z],"collision_center":[collider.position.x,collider.position.y,collider.position.z],"triangles":faces,"right_front":right,"base":bounds.position.y}))
    # Report measurements even on mismatch; each gate is evaluated by the coordinator.
    quit(0)
