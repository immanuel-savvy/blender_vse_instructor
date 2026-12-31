import bpy
from ..core.remote_build import ObjectLoader, PropertyApplier
from ..core.remote_net import ServiceClient, HttpApi, MainThreadDispatcher
from ..core.remote_events import RuntimeState
from ..core.remote_runtime import ObjectRegistry

def _active_instance(context):
    s = context.scene.ro_settings
    if 0 <= s.active_index < len(s.objects):
        return ObjectRegistry.get(s.objects[s.active_index].object_id)
    return None

class RO_OT_connect(bpy.types.Operator):
    bl_idname = "remote_objects.connect"
    bl_label = "Connect"
    def execute(self, context):
        s = context.scene.ro_settings
        try:
            MainThreadDispatcher.start()
            ServiceClient.connect(s.server_ws, s.token)
        except Exception as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        return {"FINISHED"}

class RO_OT_disconnect(bpy.types.Operator):
    bl_idname = "remote_objects.disconnect"
    bl_label = "Disconnect"
    def execute(self, context):
        ServiceClient.disconnect()
        return {"FINISHED"}

class RO_OT_load_object(bpy.types.Operator):
    bl_idname = "remote_objects.load_object"
    bl_label = "Load Object"
    @classmethod
    def poll(cls, context):
        return bool(context.scene.ro_settings.object_id_input.strip())
    def execute(self, context):
        s = context.scene.ro_settings
        oid = s.object_id_input.strip()
        try:
            inst = ObjectLoader.load(oid, HttpApi(s.server_http, s.token))
        except Exception as e:
            self.report({"ERROR"}, f"Load failed: {e}")
            return {"CANCELLED"}
        it = s.objects.add()
        it.object_id, it.model_name = oid, inst.record.model.name
        s.active_index = len(s.objects) - 1
        return {"FINISHED"}

class RO_OT_remove_object(bpy.types.Operator):
    bl_idname = "remote_objects.remove_object"
    bl_label = "Remove Object"
    @classmethod
    def poll(cls, context):
        return _active_instance(context) is not None
    def execute(self, context):
        s = context.scene.ro_settings
        ObjectLoader.unload(s.objects[s.active_index].object_id)
        s.objects.remove(s.active_index)
        s.active_index = max(0, s.active_index - 1)
        return {"FINISHED"}

class RO_OT_refresh_object(bpy.types.Operator):
    bl_idname = "remote_objects.refresh_object"
    bl_label = "Request Snapshot"
    @classmethod
    def poll(cls, context):
        return _active_instance(context) is not None and ServiceClient.status == "connected"
    def execute(self, context):
        inst = _active_instance(context)
        ServiceClient.send({"type": "subscribe", "object_id": inst.object_id, "rev": -1})
        return {"FINISHED"}

class RO_OT_toggle_play(bpy.types.Operator):
    bl_idname = "remote_objects.toggle_play"
    bl_label = "Play / Stop"
    def execute(self, context):
        s = context.scene.ro_settings
        RuntimeState.playing = not RuntimeState.playing
        s.playing = RuntimeState.playing
        for inst in ObjectRegistry.all():
            inst.sync_status = "running" if RuntimeState.playing else "initialized"
        if RuntimeState.playing:
            for oid, vals in RuntimeState.pending.items():
                inst = ObjectRegistry.get(oid)
                if inst:
                    PropertyApplier.apply(inst, vals)
            RuntimeState.pending.clear()
        return {"FINISHED"}

class RO_OT_clear_log(bpy.types.Operator):
    bl_idname = "remote_objects.clear_log"
    bl_label = "Clear Log"
    def execute(self, context):
        RuntimeState.event_log.clear()
        return {"FINISHED"}

classes = (
    RO_OT_connect, RO_OT_disconnect, RO_OT_load_object,
    RO_OT_remove_object, RO_OT_refresh_object,
    RO_OT_toggle_play, RO_OT_clear_log,
)

def register():
    for c in classes:
        bpy.utils.register_class(c)
def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)