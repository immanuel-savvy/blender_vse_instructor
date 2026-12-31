# Paste this file into Blender's Text Editor and run it.
# It exercises Aircode scenes, primitives, transforms, and materials, then
# selects and frames the generated geometry in the viewport.

import time

import bpy

from blender_remote.core.vm_runtime import vm_runtime

RUN_ID = str(time.time_ns())
SCENE_NAME = "AircodeShowcase_{}".format(RUN_ID)
OBJECT_NAMES = {
    "cube": "AircodeCube_{}".format(RUN_ID),
    "cylinder": "AircodeCylinder_{}".format(RUN_ID),
    "sphere": "AircodeSphere_{}".format(RUN_ID),
}

SOURCE = """\
scene = Scene().create("{scene}", true)
scene.auto_draw = true

display("Starting VM clock wait (1 second)")
wait(1000)
display("VM clock wait complete; continuing with primitive creation")

cube = Cube(2, 2, 2, [-4, 0, 0])
cube.name = "{cube}"
cube.transform.translate([1, 0, 1])
cube.transform.rotate([0, 0, 15])
cube.material = Material("AircodeRed_{id}", [0.8, 0.1, 0.1, 1], 0.2, 0.3)

cylinder = Cylinder(1, 3, 12, [0, 0, 0])
cylinder.name = "{cylinder}"
cylinder.transform.scale([1, 1, 1.5])
cylinder.material = Material("AircodeBlue_{id}", [0.1, 0.2, 0.9, 1], 0.1, 0.4)

sphere = Sphere(1.5, 12, 8, [4, 0, 0])
sphere.name = "{sphere}"
sphere.transform.translate([0, 0, 1])
sphere.material = Material("AircodeGold_{id}", [0.9, 0.6, 0.1, 1], 0.5, 0.25)

display(scene.name)
display(cube.faces.len())
display(cylinder.faces.len())
display(sphere.faces.len())
sphere
""".format(
    scene=SCENE_NAME,
    cube=OBJECT_NAMES["cube"],
    cylinder=OBJECT_NAMES["cylinder"],
    sphere=OBJECT_NAMES["sphere"],
    id=RUN_ID,
)

result = bpy.ops.blender_remote.run_aircode(
    source=SOURCE,
    path="viewport-aircode-showcase.air",
)
if "CANCELLED" in result:
    raise RuntimeError("Blender Remote rejected the viewport showcase")

print("Aircode queued; waiting for scene {}".format(SCENE_NAME))
deadline = time.monotonic() + 20


def fail(message):
    print("[ERROR] {}".format(message))
    return None


def reveal_showcase():
    if vm_runtime.is_executing:
        if time.monotonic() >= deadline:
            return fail("Aircode execution did not finish before the showcase timeout")
        return 0.1

    scene = bpy.data.scenes.get(SCENE_NAME)
    if scene is None or any(
        bpy.data.objects.get(name) is None for name in OBJECT_NAMES.values()
    ):
        if time.monotonic() >= deadline:
            return fail("Aircode did not create the showcase scene and objects")
        return 0.1

    objects = {
        key: bpy.data.objects.get(name)
        for key, name in OBJECT_NAMES.items()
    }
    if any(obj.name not in scene.objects for obj in objects.values()):
        return fail("A generated primitive is not linked to the Aircode scene")
    if bpy.context.scene is not scene:
        return fail("Aircode created the scene but did not make it active")

    expected_meshes = {
        "cube": (
            8, 6, "AircodeRed_{}".format(RUN_ID),
            (0.8, 0.1, 0.1, 1.0), 0.2, 0.3,
        ),
        "cylinder": (
            24, 14, "AircodeBlue_{}".format(RUN_ID),
            (0.1, 0.2, 0.9, 1.0), 0.1, 0.4,
        ),
        "sphere": (
            86, 96, "AircodeGold_{}".format(RUN_ID),
            (0.9, 0.6, 0.1, 1.0), 0.5, 0.25,
        ),
    }
    if len(scene.objects) != len(objects):
        return fail("The Aircode scene contains an unexpected object count")
    for key, (
        vertex_count,
        face_count,
        material_name,
        color,
        metallic,
        roughness,
    ) in expected_meshes.items():
        obj = objects[key]
        if obj.type != "MESH":
            return fail("{} is not a mesh object".format(obj.name))
        if (len(obj.data.vertices), len(obj.data.polygons)) != (vertex_count, face_count):
            return fail("Unexpected topology for {}".format(obj.name))
        if not obj.data.materials or obj.data.materials[0].name != material_name:
            return fail("Material assignment did not reach {}".format(obj.name))
        material = obj.data.materials[0]
        if any(
            abs(actual - expected) > 1e-5
            for actual, expected in zip(material.diffuse_color, color)
        ):
            return fail("Material color did not reach {}".format(obj.name))
        principled = (
            material.node_tree.nodes.get("Principled BSDF")
            if material.use_nodes and material.node_tree is not None
            else None
        )
        if principled is None:
            return fail("Principled material shader missing on {}".format(obj.name))
        if abs(principled.inputs["Metallic"].default_value - metallic) > 1e-5:
            return fail("Material metallic value did not reach {}".format(obj.name))
        if abs(principled.inputs["Roughness"].default_value - roughness) > 1e-5:
            return fail("Material roughness did not reach {}".format(obj.name))

    cube_center_z = sum(vertex.co.z for vertex in objects["cube"].data.vertices) / 8
    cylinder_max_z = max(vertex.co.z for vertex in objects["cylinder"].data.vertices)
    sphere_center_z = sum(vertex.co.z for vertex in objects["sphere"].data.vertices) / 86
    if abs(cube_center_z - 1) > 1e-5:
        return fail("Cube translation/rotation did not synchronize to its mesh")
    if abs(cylinder_max_z - 2.25) > 1e-5:
        return fail("Cylinder scaling did not synchronize to its mesh")
    if abs(sphere_center_z - 1) > 1e-5:
        return fail("Sphere translation did not synchronize to its mesh")

    for selected in bpy.context.selected_objects:
        selected.select_set(False)
    for obj in objects.values():
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects["cube"]

    screen = bpy.context.screen
    if screen is not None:
        for area in screen.areas:
            if area.type != "VIEW_3D":
                continue
            region = next(
                (item for item in area.regions if item.type == "WINDOW"),
                None,
            )
            if region is None:
                continue
            with bpy.context.temp_override(
                window=bpy.context.window,
                area=area,
                region=region,
            ):
                bpy.ops.view3d.view_selected(use_all_regions=False)
            print(
                "[INFO] Aircode scene, Cube, Cylinder, Sphere, topology, "
                "transforms, and material shader values verified; objects "
                "selected and framed"
            )
            return None

    print("[WARNING] Showcase passed, but no 3D View area was found")
    return None


bpy.app.timers.register(reveal_showcase, first_interval=0.1)
