import bpy


class VIEW3D_PT_vse_instructor_scene_config(bpy.types.Panel):
    bl_label = "Scene Configuration"
    bl_idname = "VIEW3D_PT_vse_instructor_scene_config"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "VSE Instructor"

    def draw(self, context):
        layout = self.layout
        settings = context.scene.vse_scene_config_settings

        layout.prop(settings, "directory")
        layout.prop(settings, "filename")
        layout.prop(settings, "scope")
        layout.separator()
        layout.label(text="Data to Include")
        transforms = layout.column(align=True)
        transforms.label(text="Transforms")
        transforms.prop(settings, "include_location")
        transforms.prop(settings, "include_rotation")
        transforms.prop(settings, "include_scale")
        transforms.prop(settings, "include_transform_matrices")

        data = layout.column(align=True)
        data.label(text="Object Data")
        data.prop(settings, "include_shape")
        detail_row = data.row()
        detail_row.enabled = settings.include_shape
        detail_row.prop(settings, "detailed_geometry")
        data.prop(settings, "include_materials")

        extras = layout.column(align=True)
        extras.label(text="Other Data")
        extras.prop(settings, "include_modifiers")
        extras.prop(settings, "include_constraints")
        extras.prop(settings, "include_visibility")
        extras.prop(settings, "include_relationships")
        extras.prop(settings, "include_custom_properties")
        layout.operator(
            "vse_instructor.export_scene_config",
            text="Export Scene Configuration",
            icon="EXPORT",
        )
