import os

import bpy

from ..core.scene_config_exporter import export_scene_config


class VSE_INSTRUCTOR_OT_ExportSceneConfig(bpy.types.Operator):
    """Export the active scene as a structured JSON configuration."""

    bl_idname = "vse_instructor.export_scene_config"
    bl_label = "Export Scene Configuration"
    bl_options = {"REGISTER"}

    def execute(self, context):
        settings = context.scene.vse_scene_config_settings
        filename = settings.filename.strip()
        if not filename:
            self.report({"ERROR"}, "Enter a filename for the scene configuration.")
            return {"CANCELLED"}

        path = os.path.join(settings.directory, filename)
        include_options = {
            "location": settings.include_location,
            "rotation": settings.include_rotation,
            "scale": settings.include_scale,
            "transform_matrices": settings.include_transform_matrices,
            "shape": settings.include_shape,
            "materials": settings.include_materials,
            "modifiers": settings.include_modifiers,
            "constraints": settings.include_constraints,
            "visibility": settings.include_visibility,
            "relationships": settings.include_relationships,
            "custom_properties": settings.include_custom_properties,
        }
        try:
            output_path = export_scene_config(
                path,
                context.scene,
                context,
                scope=settings.scope,
                detailed_geometry=settings.detailed_geometry,
                include_options=include_options,
            )
        except (OSError, RuntimeError, TypeError, ValueError) as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}

        self.report({"INFO"}, f"Scene configuration exported to {output_path}")
        return {"FINISHED"}
