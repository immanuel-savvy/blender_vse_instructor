import json
import sys
from pathlib import Path

import bpy


ADDON_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ADDON_ROOT.parent))

from blender_vse_instructor.core.scene_config_exporter import (
    build_scene_config,
    export_scene_config,
)


scene = bpy.context.scene
for obj in list(scene.objects):
    bpy.data.objects.remove(obj, do_unlink=True)

root = scene.collection
parent_collection = bpy.data.collections.new("Export Test")
child_collection = bpy.data.collections.new("Nested")
second_collection = bpy.data.collections.new("Secondary Membership")
empty_collection = bpy.data.collections.new("Empty Collection")
root.children.link(parent_collection)
parent_collection.children.link(child_collection)
parent_collection.children.link(empty_collection)
root.children.link(second_collection)

mesh = bpy.data.meshes.new("Test Mesh")
mesh.from_pydata(
    [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)],
    [],
    [(0, 1, 2), (0, 1, 3)],
)
mesh.update()
mesh.polygons[1].material_index = 1
parent = bpy.data.objects.new("Parent", mesh)
child = bpy.data.objects.new("Child", None)
child.parent = parent
child.location = (1, 2, 3)
child.rotation_euler = (0.25, 0.5, 0.75)
child.scale = (2, 1, 0.5)
child_collection.objects.link(parent)
child_collection.objects.link(child)
second_collection.objects.link(parent)
parent.hide_render = True
parent["test_custom_property"] = "included by default"
parent.modifiers.new("Bevel", type="BEVEL")
constraint = child.constraints.new("COPY_LOCATION")
constraint.target = parent

camera_data = bpy.data.cameras.new("Test Camera")
camera = bpy.data.objects.new("Test Camera", camera_data)
parent_collection.objects.link(camera)
scene.camera = camera

light_data = bpy.data.lights.new("Test Light", type="AREA")
light = bpy.data.objects.new("Test Light", light_data)
parent_collection.objects.link(light)

curve_data = bpy.data.curves.new("Test Curve", type="CURVE")
curve_data.dimensions = "3D"
spline = curve_data.splines.new("POLY")
spline.points.add(1)
spline.points[1].co = (1, 1, 0, 1)
curve = bpy.data.objects.new("Test Curve", curve_data)
child_collection.objects.link(curve)

text_data = bpy.data.curves.new("Test Text", type="FONT")
text_data.body = "Scene export"
text = bpy.data.objects.new("Test Text", text_data)
child_collection.objects.link(text)

material = bpy.data.materials.new("Test Material")
mesh.materials.append(material)
second_material = bpy.data.materials.new("Second Material")
mesh.materials.append(second_material)

hidden = bpy.data.objects.new("Hidden Object", None)
child_collection.objects.link(hidden)
hidden.hide_set(True)
operand = bpy.data.objects.new("Boolean Operand", mesh.copy())
child_collection.objects.link(operand)
boolean = parent.modifiers.new("Boolean", type="BOOLEAN")
boolean.object = operand
scene.frame_set(12)
parent_collection.hide_render = True

output_path = ADDON_ROOT / "test" / "scene_config_sample.json"
export_scene_config(
    output_path,
    scene,
    bpy.context,
    scope="SCENE",
    detailed_geometry=False,
)

payload = json.loads(output_path.read_text(encoding="utf-8"))
assert payload["schema_version"] == "1.0.0"


def collection_names(collection):
    names = {collection["name"]}
    for child_collection in collection["children"]:
        names.update(collection_names(child_collection))
    return names


assert "Nested" in collection_names(payload["collections"])
assert len(payload["objects"]) == len(scene.objects)
objects_by_name = {obj["name"]: obj for obj in payload["objects"]}
assert objects_by_name["Parent"]["relationships"]["children"][0]["id"]
assert len(objects_by_name["Parent"]["relationships"]["collections"]) == 2
assert objects_by_name["Parent"]["visibility"]["render"] is False
assert objects_by_name["Child"]["transform"]["rotation_unit"] == "radians"
assert objects_by_name["Parent"]["modifiers"][0]["type"] == "BEVEL"
assert any(
    reference["name"] == "Boolean Operand"
    for modifier in objects_by_name["Parent"]["modifiers"]
    for reference in modifier["object_references"].values()
)
assert objects_by_name["Child"]["constraints"][0]["target"]["id"]
assert len(objects_by_name["Parent"]["materials"]) == 2
assert objects_by_name["Parent"]["data"]["polygon_count"] == 2
assert objects_by_name["Parent"]["properties"]["test_custom_property"] == (
    "included by default"
)
detail_payload = build_scene_config(
    scene, bpy.context, scope="SCENE", detailed_geometry=True
)
parent_details = next(obj for obj in detail_payload["objects"] if obj["name"] == "Parent")
assert len(parent_details["data"]["vertices"]) == 4
assert parent_details["data"]["polygons"][1]["material_index"] == 1
filtered_payload = build_scene_config(
    scene,
    bpy.context,
    scope="SCENE",
    include_options={
        "location": False,
        "transform_matrices": False,
        "shape": False,
        "materials": False,
        "modifiers": False,
        "constraints": False,
        "visibility": False,
        "relationships": False,
        "custom_properties": False,
    },
)
filtered_objects = {obj["name"]: obj for obj in filtered_payload["objects"]}
filtered_parent = filtered_objects["Parent"]
assert "location" not in filtered_parent["transform"]
assert "rotation" in filtered_parent["transform"]
assert "scale" in filtered_parent["transform"]
assert "data" not in filtered_parent
assert "materials" not in filtered_parent
assert "modifiers" not in filtered_parent
assert "constraints" not in filtered_parent
assert "visibility" not in filtered_parent
assert "relationships" not in filtered_parent
assert "properties" not in filtered_parent
assert "materials" not in filtered_payload
assert "object_ids" not in filtered_payload["collections"]
assert "visibility" not in filtered_payload["collections"]
assert "properties" in filtered_payload["collections"]
assert "custom" not in filtered_payload["collections"]["properties"]
assert "included_data" in filtered_payload["export_metadata"]
assert any(obj["type"] == "CAMERA" for obj in payload["objects"])
assert any(obj["type"] == "LIGHT" for obj in payload["objects"])
assert any(obj["type"] == "CURVE" for obj in payload["objects"])
assert any(obj["type"] == "FONT" for obj in payload["objects"])
assert "Empty Collection" in collection_names(payload["collections"])
assert "Hidden Object" in objects_by_name

visible_payload = build_scene_config(scene, bpy.context, scope="VISIBLE")
assert "Hidden Object" not in {obj["name"] for obj in visible_payload["objects"]}

for obj in bpy.context.selected_objects:
    obj.select_set(False)
child.select_set(True)
bpy.context.view_layer.objects.active = child
selected_payload = build_scene_config(scene, bpy.context, scope="SELECTED")
assert [obj["name"] for obj in selected_payload["objects"]] == ["Child"]
assert selected_payload["objects"][0]["relationships"]["parent"]["included"] is False
assert selected_payload["objects"][0]["constraints"][0]["target"]["included"] is False

for obj in list(scene.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
empty_scene_payload = build_scene_config(scene, bpy.context)
assert empty_scene_payload["objects"] == []
assert empty_scene_payload["collections"]["children"]

print(f"Scene configuration smoke test passed: {output_path}")
