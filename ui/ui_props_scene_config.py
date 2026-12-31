import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty
from bpy.types import PropertyGroup


class SceneConfigExportSettings(PropertyGroup):
    directory: StringProperty(
        name="Export Folder",
        description="Folder where the scene configuration JSON is written",
        subtype="DIR_PATH",
        default="//",
    )
    filename: StringProperty(
        name="Filename",
        description="Name of the exported JSON file",
        default="scene_config.json",
    )
    scope: EnumProperty(
        name="Scope",
        description="Which scene objects to export",
        items=[
            ("SCENE", "Entire Scene", "Include every object in the active scene"),
            ("VISIBLE", "Viewport Visible", "Include objects visible in the active view layer"),
            ("SELECTED", "Selected Objects", "Include only selected objects"),
        ],
        default="SCENE",
    )
    detailed_geometry: BoolProperty(
        name="Detailed Mesh Geometry",
        description="Include mesh vertex, edge, and polygon data",
        default=False,
    )
    include_location: BoolProperty(
        name="Location",
        description="Include object locations",
        default=True,
    )
    include_rotation: BoolProperty(
        name="Rotation",
        description="Include object rotations",
        default=True,
    )
    include_scale: BoolProperty(
        name="Scale",
        description="Include object scales",
        default=True,
    )
    include_transform_matrices: BoolProperty(
        name="Transform Matrices",
        description="Include local, basis, and world transform matrices",
        default=True,
    )
    include_shape: BoolProperty(
        name="Shape / Object Data",
        description="Include mesh, camera, light, curve, and other object data",
        default=True,
    )
    include_materials: BoolProperty(
        name="Materials",
        description="Include material slots, assignments, and material data",
        default=True,
    )
    include_modifiers: BoolProperty(
        name="Modifiers",
        description="Include object modifiers and their settings",
        default=True,
    )
    include_constraints: BoolProperty(
        name="Constraints",
        description="Include object constraints and their settings",
        default=True,
    )
    include_visibility: BoolProperty(
        name="Visibility",
        description="Include object and collection visibility settings",
        default=True,
    )
    include_relationships: BoolProperty(
        name="Relationships",
        description="Include object parent, child, and collection links",
        default=True,
    )
    include_custom_properties: BoolProperty(
        name="Custom Properties",
        description="Include custom properties on objects and related data",
        default=True,
    )
