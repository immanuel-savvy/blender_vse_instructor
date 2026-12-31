import asyncio
import sys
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

    try:
        await runtime._initialize()
        runtime.timer.sleep = lambda _delay: asyncio.sleep(0)

        result = await run_aircode(
            runtime,
            'cube = Cube(2, 3, 4)\n'
            'cube.vertices[0].location["x"] = -2\n'
            'cube',
            "native-primitive-return.air",
        )
        assert isinstance(result, NativePrimitiveValue)
        cube = runtime.primitive_bridge.unwrap(result)
        assert type(cube).__name__ == "Cube"
        cube_object = cube._blender_object
        assert cube_object is not None
        assert bpy.data.objects.get(cube_object.name) is cube_object
        assert len(cube_object.data.vertices) == 8
        assert len(cube_object.data.polygons) == 6
        assert min(vertex.co.x for vertex in cube_object.data.vertices) == -2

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


asyncio.run(main())
