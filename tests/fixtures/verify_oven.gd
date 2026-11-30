extends SceneTree

func _initialize():
    call_deferred("check")

func check():
    for file in ["forge-original.glb", "forge-export.glb"]:
        var model = load("res://" + file)
        if not model is PackedScene:
            push_error("Forge import failed: " + file)
            quit(1)
            return
        var instance = model.instantiate()
        root.add_child(instance)
        var meshes = instance.find_children("*", "MeshInstance3D", true, false)
        if meshes.size() == 0 or meshes[0].mesh == null:
            push_error("Missing Forge mesh")
            quit(1)
            return
        print("PASS Godot imported ", file, " mesh instances=", meshes.size())
        instance.free()
    for file in ["oven-original.glb", "oven-export.glb"]:
        var model = load("res://" + file)
        if not model is PackedScene:
            push_error("Import failed: " + file)
            quit(1)
            return
        var instance = model.instantiate()
        root.add_child(instance)
        var player = instance.find_children("*", "AnimationPlayer", true, false)[0]
        var hinge = instance.find_child("Door_hinge", true, false)
        if hinge == null:
            hinge = instance.find_child("Door hinge", true, false)
        if hinge == null or player.get_animation_list().size() == 0:
            push_error("Missing animation or hinge")
            quit(1)
            return
        var clip = player.get_animation_list()[0]
        player.play(clip)
        player.advance(0)
        var initial = hinge.quaternion
        player.advance(1.0)
        if initial.is_equal_approx(hinge.quaternion):
            push_error("Animation failed to move hinge")
            quit(1)
            return
        print("PASS Godot imported ", file, " mesh instances=", instance.find_children("*", "MeshInstance3D", true, false).size(), " clip=", clip, " hinge from ", initial, " to ", hinge.quaternion)
        instance.free()
    quit()
