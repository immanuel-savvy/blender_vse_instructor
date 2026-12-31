import bpy
from bpy.props import BoolProperty, CollectionProperty, EnumProperty, IntProperty, StringProperty, PointerProperty
from bpy.types import PropertyGroup


def update_policy(self, context):
    from ..core.remote_events import RuntimeState

    RuntimeState.policy = self.update_policy

class RO_LoadedObjectItem(PropertyGroup):
    object_id: StringProperty()
    model_name: StringProperty()
    status: StringProperty(default="initialized")

class RO_Settings(PropertyGroup):
    server_http: StringProperty(name="HTTP URL", default="http://localhost:8000")
    server_ws: StringProperty(name="WebSocket URL", default="ws://localhost:8000/ws")
    token: StringProperty(name="Token", subtype="PASSWORD")
    object_id_input: StringProperty(name="Object ID")
    objects: CollectionProperty(type=RO_LoadedObjectItem)
    active_index: IntProperty()
    update_policy: EnumProperty(
        name="Updates",
        items=[("IMMEDIATE", "Immediate", "Apply remote updates right away"),
               ("ON_PLAY", "On Play", "Queue remote updates until Play")],
        update=update_policy,
    )
    playing: BoolProperty(name="Running", default=False)

def register():
    bpy.utils.register_class(RO_LoadedObjectItem)
    bpy.utils.register_class(RO_Settings)
    bpy.types.Scene.ro_settings = PointerProperty(type=RO_Settings)

def unregister():
    if hasattr(bpy.types.Scene, "ro_settings"):
        del bpy.types.Scene.ro_settings
    bpy.utils.unregister_class(RO_Settings)
    bpy.utils.unregister_class(RO_LoadedObjectItem)