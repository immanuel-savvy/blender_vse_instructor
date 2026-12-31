import asyncio
import sys
import time
from pathlib import Path

import bpy

ADDON_PARENT = Path(__file__).resolve().parents[2]
if str(ADDON_PARENT) not in sys.path:
    sys.path.insert(0, str(ADDON_PARENT))

from blender_remote.core.native_primitives import NativePrimitiveValue
from blender_remote.core.vm_runtime import VMRuntime
from blender_remote import primitives


async def run_aircode(runtime, source, path):
    modules = await runtime.account.parse({"codes": source, "path": path})
    assert modules, "Aircode compiler returned no modules"
    await runtime.account.load({"sequence": modules, "path": path})
    return await runtime.account.run({"config": modules[0]})


def assert_color_close(actual, expected):
    assert all(abs(got - want) < 1e-5 for got, want in zip(actual, expected))


async def verify_aircode_scene_primitives(runtime):
    run_id = str(time.time_ns())
    scene_name = "AircodeSceneTest_{}".format(run_id)
    cube_name = "AircodeCubeTest_{}".format(run_id)
    cylinder_name = "AircodeCylinderTest_{}".format(run_id)
    sphere_name = "AircodeSphereTest_{}".format(run_id)
    source = """\
scene = Scene().create("{scene}", false)
scene.auto_draw = true

cube = Cube(2, 2, 2, [-4, 0, 0])
Scene().remove(cube)
scene.add(cube)
cube.name = "{cube}"
cube.transform.translate([1, 0, 1])
cube.transform.rotate([0, 0, 15])
cube.material = Material("AircodeRed_{id}", [0.8, 0.1, 0.1, 1], 0.2, 0.3)

cylinder = Cylinder(1, 3, 12, [0, 0, 0])
Scene().remove(cylinder)
scene.add(cylinder)
cylinder.name = "{cylinder}"
cylinder.transform.scale([1, 1, 1.5])
cylinder.material = Material("AircodeBlue_{id}", [0.1, 0.2, 0.9, 1], 0.1, 0.4)

sphere = Sphere(1.5, 12, 8, [4, 0, 0])
Scene().remove(sphere)
scene.add(sphere)
sphere.name = "{sphere}"
sphere.transform.translate([0, 0, 1])
sphere.material = Material("AircodeGold_{id}", [0.9, 0.6, 0.1, 1], 0.5, 0.25)

display(scene.name)
display(cube.faces.len())
display(cylinder.faces.len())
display(sphere.faces.len())
sphere
""".format(
        scene=scene_name,
        cube=cube_name,
        cylinder=cylinder_name,
        sphere=sphere_name,
        id=run_id,
    )

    previous_ticks = runtime.manager.tick_count
    result = await run_aircode(
        runtime,
        source,
        "native-scene-primitives-{}.air".format(run_id),
    )
    stats = runtime.account.vm.last_execution_stats
    scene_clock_ticks = runtime.manager.tick_count - previous_ticks
    assert stats is not None
    assert stats["clock_yields"] > 0
    assert scene_clock_ticks > 1
    print(
        "Scene VM stats: {} steps, {} cooperative yields, {} clock ticks".format(
            stats["steps"],
            stats["clock_yields"],
            scene_clock_ticks,
        )
    )
    assert isinstance(result, NativePrimitiveValue)
    assert type(runtime.primitive_bridge.unwrap(result)).__name__ == "Sphere"

    scene = bpy.data.scenes.get(scene_name)
    assert scene is not None
    assert len(scene.objects) == 3
    expected = {
        cube_name: (8, 6, "AircodeRed_{}".format(run_id)),
        cylinder_name: (24, 14, "AircodeBlue_{}".format(run_id)),
        sphere_name: (86, 96, "AircodeGold_{}".format(run_id)),
    }
    objects = {}
    for name, (vertex_count, face_count, material_name) in expected.items():
        obj = bpy.data.objects.get(name)
        assert obj is not None
        assert obj.name in scene.objects
        assert obj.type == "MESH"
        assert len(obj.data.vertices) == vertex_count
        assert len(obj.data.polygons) == face_count
        assert len(obj.data.materials) == 1
        material = obj.data.materials[0]
        assert material.name == material_name
        objects[name] = obj

    cube = objects[cube_name]
    cube_center_z = sum(vertex.co.z for vertex in cube.data.vertices) / 8
    assert abs(cube_center_z - 1) < 1e-5
    assert_color_close(
        cube.data.materials[0].diffuse_color,
        (0.8, 0.1, 0.1, 1.0),
    )
    cube_shader = cube.data.materials[0].node_tree.nodes["Principled BSDF"]
    assert abs(cube_shader.inputs["Metallic"].default_value - 0.2) < 1e-5
    assert abs(cube_shader.inputs["Roughness"].default_value - 0.3) < 1e-5

    cylinder = objects[cylinder_name]
    cylinder_max_z = max(vertex.co.z for vertex in cylinder.data.vertices)
    assert abs(cylinder_max_z - 2.25) < 1e-5
    assert_color_close(
        cylinder.data.materials[0].diffuse_color,
        (0.1, 0.2, 0.9, 1.0),
    )
    cylinder_shader = cylinder.data.materials[0].node_tree.nodes["Principled BSDF"]
    assert abs(cylinder_shader.inputs["Metallic"].default_value - 0.1) < 1e-5
    assert abs(cylinder_shader.inputs["Roughness"].default_value - 0.4) < 1e-5

    sphere = objects[sphere_name]
    sphere_center_z = sum(vertex.co.z for vertex in sphere.data.vertices) / 86
    assert abs(sphere_center_z - 1) < 1e-5
    assert_color_close(
        sphere.data.materials[0].diffuse_color,
        (0.9, 0.6, 0.1, 1.0),
    )
    sphere_shader = sphere.data.materials[0].node_tree.nodes["Principled BSDF"]
    assert abs(sphere_shader.inputs["Metallic"].default_value - 0.5) < 1e-5
    assert abs(sphere_shader.inputs["Roughness"].default_value - 0.25) < 1e-5
    return scene_name


async def verify_scene_cleanup(runtime):
    bridge = runtime.primitive_bridge
    scene_data = bpy.data.scenes.new("NativePrimitiveCleanupTest")
    scene = primitives.Scene(scene_data)
    bridge.wrap(scene)
    scene.auto_draw = True

    try:
        removable = primitives.Cube(1, 1, 1)
        scene.add(removable)
        removable_object = removable._blender_object
        object_name = removable_object.name
        mesh_name = removable_object.data.name
        await bridge.call_member(scene, "remove", (bridge.wrap(removable),))
        assert bpy.data.objects.get(object_name) is None
        assert bpy.data.meshes.get(mesh_name) is None

        cleared = primitives.Cube(1, 1, 1)
        scene.add(cleared)
        cleared_object = cleared._blender_object
        object_name = cleared_object.name
        mesh_name = cleared_object.data.name
        await bridge.call_member(scene, "clear", ())
        assert bpy.data.objects.get(object_name) is None
        assert bpy.data.meshes.get(mesh_name) is None
        assert cleared._blender_object is None
        assert cleared._scene is None

        context_cleared = primitives.Cube(1, 1, 1)
        scene.add(context_cleared)
        context_object = context_cleared._blender_object
        object_name = context_object.name
        mesh_name = context_object.data.name
        await bridge.call_member(scene._draw_context, "clear", ())
        assert bpy.data.objects.get(object_name) is None
        assert bpy.data.meshes.get(mesh_name) is None
        assert context_cleared._blender_object is None

        deleted = primitives.Cube(1, 1, 1)
        scene.add(deleted)
        deleted_object = deleted._blender_object
        object_name = deleted_object.name
        mesh_name = deleted_object.data.name
        await bridge.call_member(deleted, "delete", ())
        assert bpy.data.objects.get(object_name) is None
        assert bpy.data.meshes.get(mesh_name) is None
    finally:
        if bpy.data.scenes.get(scene_data.name) is scene_data:
            bpy.data.scenes.remove(scene_data)


async def main():
    runtime = VMRuntime()
    existing_objects = {obj.as_pointer() for obj in bpy.data.objects}
    existing_scenes = {scene.as_pointer() for scene in bpy.data.scenes}
    existing_materials = {material.as_pointer() for material in bpy.data.materials}
    timer_delays = []

    try:
        await runtime._initialize()

        async def test_sleep(delay):
            timer_delays.append(delay)
            await asyncio.sleep(0)

        runtime.timer.sleep = test_sleep
        wait_binding = await runtime.account.vm.callable("wait")
        assert wait_binding["callable"] == runtime._wait

        previous_ticks = runtime.manager.tick_count
        await runtime._run_source("40 + 2", path="native-execution-stats.air")
        execution_stats = runtime.account.vm.last_execution_stats
        assert execution_stats["success"]
        assert execution_stats["steps"] > 0
        assert runtime.manager.tick_count - previous_ticks == 1

        queued_wait = runtime.run_source(
            "wait(25)\n42",
            path="blender-wait-timer.air",
        )
        assert runtime.is_executing
        assert await queued_wait == 42
        await asyncio.sleep(0)
        assert not runtime.is_executing
        assert 25.0 in timer_delays

        result = await run_aircode(
            runtime,
            'cube = Cube(3, 2, 4, [4, 0, 0])\n'
            'cube.name = "NativePrimitiveViewportTest"\n'
            'cube.vertices[0].location["z"] = -3\n'
            'display(cube.name)\n'
            'display(cube.vertices.len())\n'
            'display(cube.faces.len())\n'
            'cube',
            "native-primitive-return.air",
        )
        assert isinstance(result, NativePrimitiveValue)
        cube = runtime.primitive_bridge.unwrap(result)
        assert type(cube).__name__ == "Cube"
        cube_object = cube._blender_object
        assert cube_object is not None
        assert cube_object.name == "NativePrimitiveViewportTest"
        assert bpy.data.objects.get(cube_object.name) is cube_object
        assert len(cube_object.data.vertices) == 8
        assert len(cube_object.data.polygons) == 6
        assert min(vertex.co.x for vertex in cube_object.data.vertices) == 2.5
        assert min(vertex.co.z for vertex in cube_object.data.vertices) == -3

        face_count = await run_aircode(
            runtime,
            "topology_cube = Cube(1, 1, 1)\n"
            "topology_cube.faces.len()",
            "native-primitive-topology.air",
        )
        assert face_count == 6

        scene_result = await run_aircode(
            runtime,
            "Scene().current()",
            "native-scene-method-return.air",
        )
        scene = runtime.primitive_bridge.unwrap(scene_result)
        assert type(scene).__name__ == "Scene"

        scene_name = await verify_aircode_scene_primitives(runtime)
        assert bpy.data.scenes.get(scene_name) is not None

        object_value = runtime.primitive_bridge.wrap(cube_object)
        worker_read = asyncio.create_task(
            asyncio.to_thread(
                lambda: asyncio.run(object_value.get("name"))
            )
        )
        while not worker_read.done():
            runtime.primitive_bridge.dispatcher.drain()
            await asyncio.sleep(0.001)
        assert await worker_read == cube_object.name

        await verify_scene_cleanup(runtime)
        print("Native primitive Blender smoke test passed")
    finally:
        if runtime.manager is not None:
            await runtime._close()
        for obj in list(bpy.data.objects):
            if obj.as_pointer() not in existing_objects:
                mesh = obj.data if obj.type == "MESH" else None
                bpy.data.objects.remove(obj, do_unlink=True)
                if mesh is not None and mesh.users == 0:
                    bpy.data.meshes.remove(mesh)
        for scene in list(bpy.data.scenes):
            if scene.as_pointer() not in existing_scenes:
                bpy.data.scenes.remove(scene)
        for material in list(bpy.data.materials):
            if (
                material.as_pointer() not in existing_materials
                and material.users == 0
            ):
                bpy.data.materials.remove(material)


asyncio.run(main())
