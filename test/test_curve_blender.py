import asyncio
import importlib
import sys
import time
from pathlib import Path

import bpy
from godprotocol_vm import ArrayValue

script_file = globals().get("__file__")
if script_file:
    for candidate in Path(script_file).resolve().parents:
        addon_parent = candidate
        if (addon_parent / "blender_remote").is_dir():
            if str(addon_parent) not in sys.path:
                sys.path.insert(0, str(addon_parent))
            break


def _registered_addon_module():
    for addon in bpy.context.preferences.addons:
        module_name = getattr(addon, "module", None)
        if (
            module_name
            and module_name.rsplit(".", 1)[-1] == "blender_remote"
        ):
            module = sys.modules.get(module_name)
            if module is not None:
                return module

    for module in tuple(sys.modules.values()):
        info = getattr(module, "bl_info", None)
        if (
            isinstance(info, dict)
            and info.get("name") == "Blender Remote"
            and hasattr(module, "__path__")
        ):
            return module
    return importlib.import_module("blender_remote")


_addon_name = _registered_addon_module().__name__
primitives = importlib.import_module(_addon_name + ".primitives")
native_primitives = importlib.import_module(
    _addon_name + ".core.native_primitives",
)
vm_runtime = importlib.import_module(_addon_name + ".core.vm_runtime")
curves = importlib.import_module(_addon_name + ".primitives.curves")
NativePrimitiveValue = native_primitives.NativePrimitiveValue
VMRuntime = vm_runtime.VMRuntime
Curve = curves.Curve
Polyline = curves.Polyline


async def run_aircode(runtime, source):
    modules = await runtime.account.parse(
        {"codes": source, "path": "curve-native-integration.air"},
    )
    assert modules, "Aircode compiler returned no modules"
    await runtime.account.load(
        {"sequence": modules, "path": "curve-native-integration.air"},
    )
    return await runtime.account.run({"config": modules[0]})


def triangle_area(face):
    vertices = face.edge_loop._boundary_vertices()
    first = vertices[0]
    area = 0.0
    for index in range(1, len(vertices) - 1):
        second = vertices[index]
        third = vertices[index + 1]
        area += abs(
            (second.x - first.x) * (third.y - first.y)
            - (second.y - first.y) * (third.x - first.x)
        ) / 2
    return area


async def main():
    runtime = VMRuntime()
    run_id = str(time.time_ns())
    wire_name = "AircodeCurveWire_{}".format(run_id)
    sweep_name = "AircodeCurveSweep_{}".format(run_id)
    fill_name = "AircodeCurveFill_{}".format(run_id)
    collection_name = "AircodeCurveTest_{}".format(run_id)

    try:
        await runtime._initialize()

        async def test_sleep(_delay):
            await asyncio.sleep(0)

        runtime.timer.sleep = test_sleep
        for name in ("Bezier", "Curve", "Nurbs", "Polyline"):
            binding = await runtime.account.vm.callable(name)
            assert binding is not None

        source = """\
path = Polyline([[0, 0, 0], [0, 0, 1], [0, 0, 2]])
bezier = Bezier([[0, 0, 0], [1, 2, 0], [2, 0, 0]])
nurbs = Nurbs([[0, 0, 0], [1, 2, 0], [2, 0, 0]], 2)
curve = Curve([path])
display(curve.splines.len())
display(curve.evaluate(0.5))
display(bezier.evaluate(0.5))
display(nurbs.evaluate(0.5))
wire = path.to_mesh()
wire.name = "{wire_name}"
profile = Polyline([[-1, -1, 0], [1, -1, 0], [1, 1, 0], [-1, 1, 0]])
profile.closed = true
sweep_path = Polyline([[10, 0, 0], [10, 0, 2]])
swept = sweep_path.to_mesh(5, profile, true)
swept.name = "{sweep_name}"
outer = Polyline([[0, 0, 0], [4, 0, 0], [4, 4, 0], [0, 4, 0]])
outer.closed = true
hole = Polyline([[1, 1, 0], [3, 1, 0], [3, 3, 0], [1, 3, 0]])
hole.closed = true
filled = Curve([outer, hole]).to_mesh(8, null, false, true)
filled.name = "{fill_name}"
scene = Scene().current()
scene.auto_draw = true
scene.add(wire)
wire.vertices[0].location["z"] = -1
scene.add(swept)
scene.add(filled)
[wire, swept, filled]
""".format(
            wire_name=wire_name,
            sweep_name=sweep_name,
            fill_name=fill_name,
        )
        result = await run_aircode(
            runtime,
            source,
        )
        assert isinstance(result, ArrayValue)
        assert all(
            isinstance(value, NativePrimitiveValue)
            for value in result.value
        )
        wire, swept, filled = runtime.primitive_bridge.unwrap(result)
        assert all(
            isinstance(value, primitives.Mesh)
            for value in (wire, swept, filled)
        )
        wire_object = bpy.data.objects.get(wire_name)
        assert wire_object is not None
        assert len(wire_object.data.vertices) == 3
        assert len(wire_object.data.edges) == 2
        assert len(wire_object.data.polygons) == 0
        blender_coordinates = {
            tuple(round(component, 6) for component in vertex.co)
            for vertex in wire_object.data.vertices
        }
        primitive_coordinates = {
            tuple(
                round(component, 6)
                for component in (vertex.x, vertex.y, vertex.z)
            )
            for vertex in wire.vertices
        }
        assert blender_coordinates == primitive_coordinates
        swept_object = bpy.data.objects.get(sweep_name)
        assert swept_object is not None
        assert len(swept_object.data.vertices) == 20
        assert len(swept_object.data.polygons) == 20
        _assert_filled_hole(filled)
        assert len(filled._blender_object.data.polygons) == len(filled.faces)

        profile = Polyline(
            [(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)],
            closed=True,
        )
        multi_sweep = Curve([
            Polyline([(0, 5, 0), (0, 5, 2)]),
            Polyline([(5, 5, 0), (5, 5, 2)]),
        ]).to_mesh(5, profile, True)
        assert len(multi_sweep.vertices) == 40
        assert len(multi_sweep.faces) == 40

        two_holes = Curve([
            _rectangle(0, 0, 10, 10),
            _rectangle(1, 1, 3, 3),
            _rectangle(6, 6, 8, 8),
        ]).to_mesh(4, None, False, True)
        assert len(two_holes.faces) == 14
        assert abs(_filled_area(two_holes) - 92.0) < 1e-7

        nested_island = Curve([
            _rectangle(0, 0, 10, 10),
            _rectangle(2, 2, 8, 8),
            _rectangle(4, 4, 6, 6),
        ]).to_mesh(4, None, False, True)
        assert abs(_filled_area(nested_island) - 68.0) < 1e-7

        _assert_fill_rejected(
            Curve([
                _rectangle(0, 0, 4, 4),
                _rectangle(2, -1, 5, 2),
            ]),
        )
        _assert_fill_rejected(Curve([
            Polyline(
                [(0, 0, 0), (2, 0, 0), (2, 2, 0.1), (0, 2, 0)],
                closed=True,
            ),
        ]))
        _assert_fill_rejected(Curve([
            Polyline(
                [(0, 0, 0), (4, 4, 0), (0, 4, 0), (4, 0, 0), (5, 2, 0)],
                closed=True,
            ),
        ]))

        fill_object = filled._blender_object
        assert fill_object is not None
        _present_test_objects(
            (wire_object, swept_object, fill_object),
            collection_name,
        )
        print(
            "Curve Blender integration test passed; visible meshes are in "
            "{}".format(collection_name)
        )
    finally:
        if runtime.manager is not None:
            await runtime._close()


def _present_test_objects(objects, collection_name):
    collection = bpy.data.collections.new(collection_name)
    bpy.context.scene.collection.children.link(collection)
    for selected in bpy.context.selected_objects:
        selected.select_set(False)
    for obj in objects:
        for old_collection in tuple(obj.users_collection):
            old_collection.objects.unlink(obj)
        collection.objects.link(obj)
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]

    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type != "VIEW_3D":
                continue
            region = next(
                (item for item in area.regions if item.type == "WINDOW"),
                None,
            )
            if region is None:
                continue
            with bpy.context.temp_override(
                window=window,
                area=area,
                region=region,
            ):
                bpy.ops.view3d.view_selected(use_all_regions=False)
            return


def _assert_filled_hole(mesh):
    assert len(mesh.faces) == 16
    assert abs(_filled_area(mesh) - 12.0) < 1e-7


def _filled_area(mesh):
    return sum(triangle_area(face) for face in mesh.faces)


def _rectangle(left, bottom, right, top):
    return Polyline(
        [
            (left, bottom, 0),
            (right, bottom, 0),
            (right, top, 0),
            (left, top, 0),
        ],
        closed=True,
    )


def _assert_fill_rejected(curve):
    try:
        curve.to_mesh(8, None, False, True)
    except ValueError:
        return
    raise AssertionError("Invalid planar fill was accepted")


if __name__ == "__main__":
    asyncio.run(main())
