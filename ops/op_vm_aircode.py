import bpy
from bpy.props import StringProperty

from ..core.logger import Logger


class BLENDER_REMOTE_OT_RunAircode(bpy.types.Operator):
    bl_idname = "blender_remote.run_aircode"
    bl_label = "Run Aircode"
    bl_description = "Compile and execute Aircode through the addon VM"

    source: StringProperty(
        name="Aircode Source",
        default="",
    )
    path: StringProperty(
        name="Source Path",
        default="text-editor.air",
    )
    def execute(self, context):
        source = self.source.strip()
        if not source:
            self.report({"ERROR"}, "Enter Aircode source")
            return {"CANCELLED"}

        from ..core.vm_runtime import vm_runtime

        vm_runtime.start()
        vm_runtime.run_source(
            source,
            path=self.path,
        )
        Logger.info("Queued Aircode execution for {}".format(self.path))
        self.report({"INFO"}, "Aircode execution queued")
        return {"FINISHED"}
