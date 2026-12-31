import bpy
from .op_import_instruction import IMPORT_INSTRUCTION_OT_Operator
from .op_apply_instruction import APPLY_INSTRUCTION_OT_Operator
from .op_render_sequence import RENDER_SEQUENCE_OT_Operator, VSE_INSTRUCTOR_OT_UploadRender
from .op_start_server import VSE_INSTRUCTOR_OT_ServerToggle
from .op_export_json import SEQUENCER_OT_export_json
from .op_export_scene_config import VSE_INSTRUCTOR_OT_ExportSceneConfig
from .op_stream import VSE_INSTRUCTOR_OT_StreamStop
from .ui_ops_remote import (
    RO_OT_connect,
    RO_OT_disconnect,
    RO_OT_load_object,
    RO_OT_remove_object,
    RO_OT_refresh_object,
    RO_OT_toggle_play,
    RO_OT_clear_log,
)
from .op_profile_auth import classes as profile_auth_classes
from .op_vm_aircode import BLENDER_REMOTE_OT_RunAircode

classes = [
    IMPORT_INSTRUCTION_OT_Operator,
    APPLY_INSTRUCTION_OT_Operator,
    RENDER_SEQUENCE_OT_Operator,
    VSE_INSTRUCTOR_OT_UploadRender,
    VSE_INSTRUCTOR_OT_ServerToggle,
    SEQUENCER_OT_export_json,
    VSE_INSTRUCTOR_OT_ExportSceneConfig,
    VSE_INSTRUCTOR_OT_StreamStop,
    RO_OT_connect,
    RO_OT_disconnect,
    RO_OT_load_object,
    RO_OT_remove_object,
    RO_OT_refresh_object,
    RO_OT_toggle_play,
    RO_OT_clear_log,
    BLENDER_REMOTE_OT_RunAircode,
] + list(profile_auth_classes)

def register():
    for cls in classes:
        if not hasattr(bpy.types, cls.__name__):
            bpy.utils.register_class(cls)

def unregister():
    for cls in reversed(classes):
        if hasattr(bpy.types, cls.__name__):
            bpy.utils.unregister_class(cls)

# Make these functions explicitly available at module level
__all__ = ["register", "unregister"]
