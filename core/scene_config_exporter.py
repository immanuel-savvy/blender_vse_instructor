import json
import math
import os
import tempfile
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path

import bpy


SCHEMA_VERSION = "1.0.0"
_SCALAR_RNA_TYPES = {"BOOLEAN", "INT", "FLOAT", "STRING", "ENUM"}
_SKIP_RNA_PROPERTIES = {"rna_type"}
_DEFAULT_INCLUDE_OPTIONS = {
    "location": True,
    "rotation": True,
    "scale": True,
    "transform_matrices": True,
    "shape": True,
    "materials": True,
    "modifiers": True,
    "constraints": True,
    "visibility": True,
    "relationships": True,
    "custom_properties": True,
}


def _pointer_key(datablock):
    return datablock.as_pointer()


def _safe_value(value):
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if hasattr(value, "to_list"):
        return _safe_value(value.to_list())
    if isinstance(value, Mapping):
        return {str(key): _safe_value(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_safe_value(item) for item in value]
    try:
        return [_safe_value(item) for item in value]
    except (TypeError, ReferenceError):
        return {"unavailable": "Unsupported Blender value"}


def _custom_properties(datablock):
    properties = {}
    try:
        items = datablock.items()
    except (AttributeError, ReferenceError):
        return properties
    for key, value in items:
        if key == "_RNA_UI":
            continue
        properties[str(key)] = _safe_value(value)
    return properties


def _rna_properties(datablock, excluded=()):
    values = {}
    try:
        properties = datablock.bl_rna.properties
    except (AttributeError, ReferenceError):
        return values
    excluded = set(excluded) | _SKIP_RNA_PROPERTIES
    for prop in properties:
        if prop.identifier in excluded or prop.type not in _SCALAR_RNA_TYPES:
            continue
        try:
            value = getattr(datablock, prop.identifier)
            if getattr(prop, "is_array", False):
                value = list(value)
            values[prop.identifier] = _safe_value(value)
        except (AttributeError, ReferenceError, TypeError, ValueError) as exc:
            values[prop.identifier] = {"unavailable": str(exc)}
    return values


def _identity_sort_key(datablock):
    library = getattr(datablock, "library", None)
    library_path = getattr(library, "filepath", "") if library else ""
    return (getattr(datablock, "name_full", datablock.name), library_path)


def _assign_ids(datablocks, prefix):
    ordered = sorted(datablocks, key=_identity_sort_key)
    return {
        _pointer_key(datablock): f"{prefix}_{index:06d}"
        for index, datablock in enumerate(ordered, start=1)
    }


def _reference(datablock, ids):
    if datablock is None:
        return None
    object_id = ids.get(_pointer_key(datablock))
    return {
        "id": object_id,
        "name": getattr(datablock, "name", None),
        "included": object_id is not None,
    }


def _matrix(matrix):
    return [[_safe_value(value) for value in row] for row in matrix]


def _transform(obj, include_options):
    euler = obj.matrix_basis.to_quaternion().to_euler("XYZ")
    result = {}
    if include_options["location"]:
        result["location"] = _safe_value(obj.location)
    if include_options["rotation"]:
        result.update({
            "rotation": _safe_value(euler),
            "rotation_unit": "radians",
            "rotation_representation": "Euler XYZ converted from the local transform",
            "rotation_mode": obj.rotation_mode,
            "active_rotation": {
                "mode": obj.rotation_mode,
                "value": _safe_value(
                    obj.rotation_quaternion
                    if obj.rotation_mode == "QUATERNION"
                    else obj.rotation_axis_angle
                    if obj.rotation_mode == "AXIS_ANGLE"
                    else obj.rotation_euler
                ),
            },
            "rotation_quaternion": _safe_value(obj.rotation_quaternion),
            "rotation_axis_angle": _safe_value(obj.rotation_axis_angle),
        })
    if include_options["scale"]:
        result["scale"] = _safe_value(obj.scale)
    if include_options["shape"]:
        result.update({
            "dimensions": _safe_value(obj.dimensions),
            "bounding_box_local": _safe_value(obj.bound_box),
        })
    if include_options["transform_matrices"]:
        result.update({
            "world_matrix": _matrix(obj.matrix_world),
            "local_matrix": _matrix(obj.matrix_local),
            "basis_matrix": _matrix(obj.matrix_basis),
        })
    return result


def _object_rna_references(datablock, object_ids):
    references = {}
    try:
        properties = datablock.bl_rna.properties
    except (AttributeError, ReferenceError):
        return references
    for prop in properties:
        if prop.type != "POINTER" or prop.identifier in _SKIP_RNA_PROPERTIES:
            continue
        try:
            value = getattr(datablock, prop.identifier)
        except (AttributeError, ReferenceError, TypeError, ValueError):
            continue
        if isinstance(value, bpy.types.Object):
            references[prop.identifier] = _reference(value, object_ids)
    return references


def _serialize_modifier(modifier, object_ids):
    return {
        "name": modifier.name,
        "type": modifier.type,
        "show_viewport": modifier.show_viewport,
        "show_render": modifier.show_render,
        "show_in_editmode": modifier.show_in_editmode,
        "settings": _rna_properties(modifier, {
            "name", "type", "show_viewport", "show_render", "show_in_editmode",
            "show_on_cage", "is_active",
        }),
        "object_references": _object_rna_references(modifier, object_ids),
    }


def _serialize_constraint(constraint, object_ids):
    values = _rna_properties(constraint, {
        "name", "type", "target", "space_object", "space_subtarget",
    })
    target = getattr(constraint, "target", None)
    return {
        "name": constraint.name,
        "type": constraint.type,
        "influence": _safe_value(constraint.influence),
        "target": _reference(target, object_ids),
        "settings": values,
        "object_references": _object_rna_references(constraint, object_ids),
    }


def _material_color(material):
    color = _safe_value(material.diffuse_color)
    if not getattr(material, "use_nodes", False) or not material.node_tree:
        return color
    for node in material.node_tree.nodes:
        if node.type == "BSDF_PRINCIPLED":
            socket = node.inputs.get("Base Color")
            if socket is not None:
                return _safe_value(socket.default_value)
    return color


def _principled_settings(material):
    if not getattr(material, "use_nodes", False) or not material.node_tree:
        return {}
    for node in material.node_tree.nodes:
        if node.type != "BSDF_PRINCIPLED":
            continue
        settings = {}
        for output_name, input_name in (
            ("base_color", "Base Color"),
            ("metallic", "Metallic"),
            ("roughness", "Roughness"),
            ("alpha", "Alpha"),
        ):
            socket = node.inputs.get(input_name)
            if socket is not None:
                settings[output_name] = _safe_value(socket.default_value)
        return settings
    return {}


def _serialize_material(material, material_ids, include_custom_properties):
    principled = _principled_settings(material)
    base_color = (
        principled["base_color"]
        if "base_color" in principled
        else _material_color(material)
    )
    return {
        "id": material_ids[_pointer_key(material)],
        "name": material.name,
        "base_color": base_color,
        "diffuse_color": _safe_value(material.diffuse_color),
        "metallic": principled.get(
            "metallic", _safe_value(getattr(material, "metallic", None))
        ),
        "roughness": principled.get(
            "roughness", _safe_value(getattr(material, "roughness", None))
        ),
        "alpha": principled.get("alpha", _safe_value(getattr(material, "alpha", None))),
        "use_nodes": bool(getattr(material, "use_nodes", False)),
        **(
            {"properties": _custom_properties(material)}
            if include_custom_properties
            else {}
        ),
    }


def _serialize_mesh(mesh, detailed_geometry, include_materials):
    result = {
        "vertex_count": len(mesh.vertices),
        "edge_count": len(mesh.edges),
        "polygon_count": len(mesh.polygons),
    }
    if detailed_geometry:
        result["vertices"] = [_safe_value(vertex.co) for vertex in mesh.vertices]
        result["edges"] = [_safe_value(edge.vertices) for edge in mesh.edges]
        result["polygons"] = [
            {
                "vertices": _safe_value(polygon.vertices),
                **(
                    {"material_index": polygon.material_index}
                    if include_materials
                    else {}
                ),
            }
            for polygon in mesh.polygons
        ]
    return result


def _serialize_camera(camera):
    return {
        "camera_type": camera.type,
        "lens": _safe_value(camera.lens),
        "sensor_width": _safe_value(camera.sensor_width),
        "sensor_height": _safe_value(camera.sensor_height),
        "sensor_fit": camera.sensor_fit,
        "clip_start": _safe_value(camera.clip_start),
        "clip_end": _safe_value(camera.clip_end),
        "shift_x": _safe_value(camera.shift_x),
        "shift_y": _safe_value(camera.shift_y),
    }


def _serialize_light(light):
    return {
        "light_type": light.type,
        "energy": _safe_value(light.energy),
        "color": _safe_value(light.color),
        "use_shadow": _safe_value(getattr(light, "use_shadow", None)),
        "shape": _safe_value(getattr(light, "shape", None)),
        "size": _safe_value(getattr(light, "size", None)),
        "size_y": _safe_value(getattr(light, "size_y", None)),
        "angle": _safe_value(getattr(light, "angle", None)),
        "spot_size": _safe_value(getattr(light, "spot_size", None)),
        "spot_blend": _safe_value(getattr(light, "spot_blend", None)),
    }


def _serialize_curve(curve):
    return {
        "dimensions": curve.dimensions,
        "bevel_depth": _safe_value(curve.bevel_depth),
        "bevel_resolution": _safe_value(curve.bevel_resolution),
        "resolution_u": _safe_value(curve.resolution_u),
        "splines": [
            {
                "type": spline.type,
                "point_count": (
                    len(spline.bezier_points)
                    if spline.type == "BEZIER"
                    else len(spline.points)
                ),
                "bezier_point_count": len(spline.bezier_points),
                "cyclic": spline.use_cyclic_u,
                "resolution": _safe_value(spline.resolution_u),
            }
            for spline in curve.splines
        ],
    }


def _serialize_armature(armature, obj):
    bones = []
    pose_bones = getattr(getattr(obj, "pose", None), "bones", {})
    for bone in armature.bones:
        pose_bone = pose_bones.get(bone.name) if hasattr(pose_bones, "get") else None
        bones.append({
            "name": bone.name,
            "parent_name": bone.parent.name if bone.parent else None,
            "head_local": _safe_value(bone.head_local),
            "tail_local": _safe_value(bone.tail_local),
            "matrix_local": _matrix(bone.matrix_local),
            "pose_matrix": _matrix(pose_bone.matrix) if pose_bone else None,
        })
    return {"bone_count": len(armature.bones), "bones": bones}


def _serialize_text(text):
    font = text.font
    return {
        "body": text.body,
        "font": getattr(font, "name", None) if font else None,
        "font_filepath": getattr(font, "filepath", None) if font else None,
        "align_x": text.align_x,
        "align_y": text.align_y,
        "size": _safe_value(text.size),
        "extrude": _safe_value(text.extrude),
        "bevel_depth": _safe_value(text.bevel_depth),
        "space_character": _safe_value(text.space_character),
        "space_word": _safe_value(text.space_word),
        "space_line": _safe_value(text.space_line),
    }


def _serialize_object_data(
    obj, detailed_geometry, collection_ids, include_materials,
    include_custom_properties,
):
    data = obj.data
    if obj.type == "EMPTY":
        return {
            "name": None,
            "type": "EMPTY",
            "display_type": obj.empty_display_type,
            "display_size": _safe_value(obj.empty_display_size),
            "instance_collection": _reference(obj.instance_collection, collection_ids),
            "instance_type": obj.instance_type,
        }
    if data is None:
        return None
    result = {"name": data.name, "type": data.bl_rna.identifier}
    if obj.type == "MESH":
        result.update(
            _serialize_mesh(data, detailed_geometry, include_materials)
        )
    elif obj.type == "CAMERA":
        result.update(_serialize_camera(data))
    elif obj.type == "LIGHT":
        result.update(_serialize_light(data))
    elif obj.type in {"CURVE", "FONT"}:
        result.update(_serialize_curve(data))
        if obj.type == "FONT":
            result.update(_serialize_text(data))
    elif obj.type == "ARMATURE":
        result.update(_serialize_armature(data, obj))
    else:
        result["rna_properties"] = _rna_properties(data)
    if include_custom_properties:
        result["properties"] = _custom_properties(data)
    return result


def _object_materials(obj, material_ids):
    entries = []
    slots = getattr(obj, "material_slots", ())
    polygon_counts = {}
    if obj.type == "MESH" and obj.data is not None:
        for polygon in obj.data.polygons:
            polygon_counts[polygon.material_index] = (
                polygon_counts.get(polygon.material_index, 0) + 1
            )
    for index, slot in enumerate(slots):
        material = slot.material
        entries.append({
            "slot": index,
            "material": _reference(material, material_ids),
            "link": slot.link,
            "polygon_count": polygon_counts.get(index, 0),
        })
    return entries


def _collection_tree(collection, parent_id, collection_ids, object_ids,
                      view_layer_collections, include_options):
    collection_id = collection_ids[_pointer_key(collection)]
    layer_collection = view_layer_collections.get(_pointer_key(collection))
    return {
        "id": collection_id,
        "name": collection.name,
        "parent_id": parent_id,
        "children": [
            _collection_tree(child, collection_id, collection_ids, object_ids,
                             view_layer_collections, include_options)
            for child in collection.children
        ],
        **(
            {
                "object_ids": sorted(
                    object_ids[_pointer_key(obj)]
                    for obj in collection.objects
                    if _pointer_key(obj) in object_ids
                ),
            }
            if include_options["relationships"]
            else {}
        ),
        **(
            {
                "visibility": {
                    "viewport": not collection.hide_viewport,
                    "render": not collection.hide_render,
                    "hide_select": collection.hide_select,
                    "layer_excluded": bool(layer_collection.exclude) if layer_collection else None,
                    "layer_viewport_hidden": bool(layer_collection.hide_viewport) if layer_collection else None,
                    "layer_holdout": bool(layer_collection.holdout) if layer_collection else None,
                    "layer_indirect_only": bool(layer_collection.indirect_only) if layer_collection else None,
                },
            }
            if include_options["visibility"]
            else {}
        ),
        "properties": {
            "color_tag": _safe_value(getattr(collection, "color_tag", None)),
            "instance_offset": _safe_value(getattr(collection, "instance_offset", None)),
            **(
                {"custom": _custom_properties(collection)}
                if include_options["custom_properties"]
                else {}
            ),
        },
    }


def _layer_collection_map(layer_collection, result):
    result[_pointer_key(layer_collection.collection)] = layer_collection
    for child in layer_collection.children:
        _layer_collection_map(child, result)


def _viewport_context(context):
    viewports = []
    screen = getattr(context, "screen", None)
    for area in getattr(screen, "areas", ()) if screen else ():
        if area.type != "VIEW_3D":
            continue
        space = area.spaces.active
        region_3d = space.region_3d
        viewports.append({
            "view_perspective": region_3d.view_perspective,
            "view_location": _safe_value(region_3d.view_location),
            "view_rotation": _safe_value(region_3d.view_rotation),
            "view_distance": _safe_value(region_3d.view_distance),
            "view_matrix": _matrix(region_3d.view_matrix),
            "shading_type": space.shading.type,
        })
    return viewports


def _serialize_world(world, include_custom_properties):
    if world is None:
        return None
    background = None
    if getattr(world, "use_nodes", False) and world.node_tree:
        for node in world.node_tree.nodes:
            if node.type == "BACKGROUND":
                background = {
                    "color": _safe_value(node.inputs["Color"].default_value),
                    "strength": _safe_value(node.inputs["Strength"].default_value),
                }
                break
    return {
        "name": world.name,
        "color": _safe_value(world.color),
        "use_nodes": bool(world.use_nodes),
        "background": background,
        **(
            {"properties": _custom_properties(world)}
            if include_custom_properties
            else {}
        ),
    }


def _normalize_include_options(include_options):
    options = dict(_DEFAULT_INCLUDE_OPTIONS)
    if include_options is None:
        return options
    if not isinstance(include_options, Mapping):
        raise TypeError("include_options must be a mapping of data options to booleans.")
    unknown_options = set(include_options) - set(options)
    if unknown_options:
        unknown = ", ".join(sorted(str(option) for option in unknown_options))
        raise ValueError(f"Unsupported scene export data option(s): {unknown}")
    for option, enabled in include_options.items():
        if not isinstance(enabled, bool):
            raise TypeError(f"Scene export option {option!r} must be a boolean.")
        options[option] = enabled
    return options


def build_scene_config(scene, context, scope="SCENE", detailed_geometry=False,
                       include_options=None):
    """Build a plain JSON-compatible representation of the current Blender scene."""
    if scope not in {"SCENE", "VISIBLE", "SELECTED"}:
        raise ValueError(f"Unsupported export scope: {scope}")
    include_options = _normalize_include_options(include_options)
    view_layer = context.view_layer
    scene_objects = list(scene.objects)
    if scope == "VISIBLE":
        objects = [obj for obj in scene_objects if obj.visible_get(view_layer=view_layer)]
    elif scope == "SELECTED":
        selected = {_pointer_key(obj) for obj in context.selected_objects}
        objects = [obj for obj in scene_objects if _pointer_key(obj) in selected]
    else:
        objects = scene_objects

    object_ids = _assign_ids(objects, "object")
    all_collections = []

    def collect_collections(collection):
        all_collections.append(collection)
        for child in collection.children:
            collect_collections(child)

    collect_collections(scene.collection)
    collection_ids = _assign_ids(all_collections, "collection")
    materials = {}
    if include_options["materials"]:
        for obj in objects:
            for slot in getattr(obj, "material_slots", ()):
                if slot.material is not None:
                    materials[_pointer_key(slot.material)] = slot.material
    material_ids = _assign_ids(materials.values(), "material")

    layer_collections = {}
    _layer_collection_map(view_layer.layer_collection, layer_collections)

    serialized_objects = []
    for obj in sorted(objects, key=_identity_sort_key):
        object_id = object_ids[_pointer_key(obj)]
        serialized_object = {
            "id": object_id,
            "name": obj.name,
            "type": obj.type,
        }
        if include_options["shape"]:
            serialized_object["data"] = _serialize_object_data(
                obj,
                detailed_geometry,
                collection_ids,
                include_options["materials"],
                include_options["custom_properties"],
            )
        transform = _transform(obj, include_options)
        if transform:
            serialized_object["transform"] = transform
        if include_options["relationships"]:
            serialized_object["relationships"] = {
                "parent": _reference(obj.parent, object_ids),
                "parent_type": obj.parent_type,
                "parent_bone": obj.parent_bone or None,
                "children": [
                    _reference(child, object_ids) for child in obj.children
                ],
                "collections": [
                    _reference(collection, collection_ids)
                    for collection in obj.users_collection
                    if _pointer_key(collection) in collection_ids
                ],
                "instance_collection": _reference(obj.instance_collection, collection_ids),
            }
        if include_options["visibility"]:
            serialized_object["visibility"] = {
                "viewport": bool(obj.visible_get(view_layer=view_layer)),
                "render": not obj.hide_render,
                "hide_viewport": obj.hide_viewport,
                "hide_get": bool(obj.hide_get(view_layer=view_layer)),
                "display_type": obj.display_type,
                "color": _safe_value(obj.color),
                "display": {
                    "show_name": obj.show_name,
                    "show_axis": obj.show_axis,
                    "show_wire": obj.show_wire,
                    "show_in_front": obj.show_in_front,
                },
            }
        if include_options["modifiers"]:
            serialized_object["modifiers"] = [
                _serialize_modifier(modifier, object_ids)
                for modifier in obj.modifiers
            ]
        if include_options["constraints"]:
            serialized_object["constraints"] = [
                _serialize_constraint(constraint, object_ids)
                for constraint in obj.constraints
            ]
        if include_options["materials"]:
            serialized_object["materials"] = _object_materials(obj, material_ids)
        if include_options["custom_properties"]:
            serialized_object["properties"] = _custom_properties(obj)
        serialized_objects.append(serialized_object)

    serialized_collections = _collection_tree(
        scene.collection, None, collection_ids, object_ids, layer_collections,
        include_options,
    )
    unit_settings = scene.unit_settings
    return {
        "schema_version": SCHEMA_VERSION,
        "export_metadata": {
            "exporter": "Scene Configuration Exporter",
            "blender_version": bpy.app.version_string,
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "coordinate_system": "Blender Z-up, right-handed",
            "length_unit": "Blender units",
            "unit_scale_length": _safe_value(unit_settings.scale_length),
            "rotation_unit": "radians",
            "scope": scope,
            "detailed_geometry": bool(
                detailed_geometry and include_options["shape"]
            ),
            "included_data": include_options,
            "identifier_strategy": (
                "Deterministic IDs assigned from sorted datablock identities; "
                "references are export-local."
            ),
        },
        "scene": {
            "name": scene.name,
            "active_camera": _reference(scene.camera, object_ids),
            "active_object": _reference(view_layer.objects.active, object_ids),
            "selected_objects": [
                _reference(obj, object_ids) for obj in context.selected_objects
            ],
            "frame": scene.frame_current,
            "frame_subframe": _safe_value(scene.frame_subframe),
            "frame_start": scene.frame_start,
            "frame_end": scene.frame_end,
            "render_engine": scene.render.engine,
            "unit_settings": {
                "system": unit_settings.system,
                "system_rotation": unit_settings.system_rotation,
                "length_unit": unit_settings.length_unit,
                "mass_unit": unit_settings.mass_unit,
                "time_unit": unit_settings.time_unit,
                "scale_length": _safe_value(unit_settings.scale_length),
            },
            "render_settings": {
                "resolution_x": scene.render.resolution_x,
                "resolution_y": scene.render.resolution_y,
                "resolution_percentage": scene.render.resolution_percentage,
                "fps": scene.render.fps,
                "fps_base": _safe_value(scene.render.fps_base),
            },
            "active_view_layer": view_layer.name,
            "viewport_context": _viewport_context(context),
            "world": _serialize_world(
                scene.world, include_options["custom_properties"]
            ),
            **(
                {"properties": _custom_properties(scene)}
                if include_options["custom_properties"]
                else {}
            ),
        },
        "collections": serialized_collections,
        "objects": serialized_objects,
        **(
            {
                "materials": [
                    _serialize_material(
                        material,
                        material_ids,
                        include_options["custom_properties"],
                    )
                    for material in sorted(
                        materials.values(), key=_identity_sort_key
                    )
                ],
            }
            if include_options["materials"]
            else {}
        ),
    }


def export_scene_config(path, scene, context, scope="SCENE",
                        detailed_geometry=False, include_options=None):
    """Build and atomically write a scene configuration JSON file."""
    output_path = Path(bpy.path.abspath(str(path))).expanduser()
    if not output_path.name:
        raise ValueError("Select an output filename for the scene configuration.")
    if output_path.suffix.lower() != ".json":
        output_path = output_path.with_suffix(".json")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    payload = build_scene_config(
        scene,
        context,
        scope,
        detailed_geometry,
        include_options,
    )
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=str(output_path.parent),
            prefix=f".{output_path.name}.",
            suffix=".tmp",
            delete=False,
        ) as output_file:
            temporary_path = Path(output_file.name)
            json.dump(payload, output_file, indent=2, ensure_ascii=False, allow_nan=False)
            output_file.write("\n")
        os.replace(str(temporary_path), str(output_path))
    except (OSError, TypeError, ValueError) as exc:
        if temporary_path is not None:
            try:
                temporary_path.unlink()
            except OSError:
                pass
        raise RuntimeError(f"Could not export scene configuration: {exc}") from exc
    return output_path
