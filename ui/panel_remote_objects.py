import bpy
from bpy.types import Panel, UIList
from ..core.remote_net import ServiceClient
from ..core.remote_events import RuntimeState
from ..core.remote_runtime import ObjectRegistry

def _active_instance(context):
    s = context.scene.ro_settings
    if 0 <= s.active_index < len(s.objects):
        return ObjectRegistry.get(s.objects[s.active_index].object_id)
    return None

class RO_UL_objects(UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        row = layout.row(align=True)
        row.label(text=item.object_id, icon="OBJECT_DATA")
        row.label(text=item.model_name)
        inst = ObjectRegistry.get(item.object_id)
        row.label(text=inst.sync_status if inst else "gone")

class _RO_Panel:
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Remote"

class RO_PT_connection(_RO_Panel, Panel):
    bl_label = "Connection"
    bl_idname = "RO_PT_connection"
    def draw(self, context):
        s, lay = context.scene.ro_settings, self.layout
        col = lay.column()
        col.prop(s, "server_http")
        col.prop(s, "server_ws")
        col.prop(s, "token")
        row = lay.row()
        row.label(text=f"Status: {ServiceClient.status}",
            icon="CHECKMARK" if ServiceClient.status == "connected" else "ERROR")
        row = lay.row(align=True)
        row.operator("remote_objects.connect")
        row.operator("remote_objects.disconnect")

class RO_PT_objects(_RO_Panel, Panel):
    bl_label = "Objects"
    bl_idname = "RO_PT_objects"
    def draw(self, context):
        s, lay = context.scene.ro_settings, self.layout
        row = lay.row(align=True)
        row.prop(s, "object_id_input", text="")
        row.operator("remote_objects.load_object", text="Load", icon="IMPORT")
        lay.template_list("RO_UL_objects", "", s, "objects", s, "active_index", rows=3)
        row = lay.row(align=True)
        row.operator("remote_objects.refresh_object", icon="FILE_REFRESH")
        row.operator("remote_objects.remove_object", icon="X")

class RO_PT_properties(_RO_Panel, Panel):
    bl_label = "Properties"
    bl_idname = "RO_PT_properties"
    @classmethod
    def poll(cls, context):
        return _active_instance(context) is not None
    def draw(self, context):
        inst, lay = _active_instance(context), self.layout
        obj = inst.bl_object
        for pdef in inst.record.model.properties.values():
            lay.prop(obj, f'["{pdef.id}"]', text=pdef.name)
        if inst.last_error:
            lay.label(text=inst.last_error, icon="ERROR")

class RO_PT_runtime(_RO_Panel, Panel):
    bl_label = "Runtime"
    bl_idname = "RO_PT_runtime"
    def draw(self, context):
        s, lay = context.scene.ro_settings, self.layout
        lay.prop(s, "update_policy")
        lay.operator("remote_objects.toggle_play",
            text="Stop" if s.playing else "Play",
            icon="PAUSE" if s.playing else "PLAY", depress=s.playing)
        if RuntimeState.pending:
            lay.label(text=f"{len(RuntimeState.pending)} object(s) have queued updates", icon="TIME")

class RO_PT_model_info(_RO_Panel, Panel):
    bl_label = "Model Info"
    bl_idname = "RO_PT_model_info"
    bl_options = {"DEFAULT_CLOSED"}
    @classmethod
    def poll(cls, context):
        return _active_instance(context) is not None
    def draw(self, context):
        inst, lay = _active_instance(context), self.layout
        m = inst.record.model
        lay.label(text=f"Model: {m.name} ({m.model_id})")
        lay.label(text=f"Data source: {inst.record.data_source_status}")
        lay.label(text=f"Rev: {inst.rev}")

        box = lay.box(); box.label(text="Drivers")
        for d in m.drivers:
            box.label(text=f"{d.property_id} -> {d.target}")

        box = lay.box(); box.label(text="Connectors")
        if not m.connectors:
            box.label(text="No connectors defined")
        for c in m.connectors.values():
            connector_box = box.box()
            connector_box.label(text=f"{c.name or c.id}")
            if c.empty:
                connector_box.label(text=f"Empty: {c.empty}")
            if c.kind:
                connector_box.label(text=f"Kind: {c.kind}")
            if c.props:
                props_box = connector_box.box()
                props_box.label(text="Properties")
                for pname, prop in c.props.items():
                    if prop.limits is not None:
                        props_box.label(text=f"- {pname}: {prop.value} | limits={prop.limits}")
                    else:
                        props_box.label(text=f"- {pname}: {prop.value}")
            usage = c.usage
            if usage is not None:
                usage_text = f"Usage: {usage.type}"
                if usage.type == "reusable" and usage.limit is not None:
                    usage_text += f" limit={usage.limit}"
                elif usage.scope:
                    usage_text += f" scope={usage.scope}"
                connector_box.label(text=usage_text)
            if c.mechanisms:
                mech_box = connector_box.box()
                mech_box.label(text="Mechanisms")
                for mech in c.mechanisms:
                    text = f"- {mech.model}"
                    if mech.port:
                        text += f" via port '{mech.port}'"
                    if mech.properties:
                        text += f" props={mech.properties}"
                    mech_box.label(text=text)

        box = lay.box(); box.label(text="Events")
        for e in m.events.values():
            box.label(text=f"{e.id} [{e.kind}]")

class RO_PT_event_log(_RO_Panel, Panel):
    bl_label = "Event Log"
    bl_idname = "RO_PT_event_log"
    bl_options = {"DEFAULT_CLOSED"}
    def draw(self, context):
        lay = self.layout
        lay.operator("remote_objects.clear_log", icon="TRASH")
        for line in RuntimeState.event_log[-12:]:
            lay.label(text=line)

classes = (
    RO_UL_objects,
    RO_PT_connection, RO_PT_objects, RO_PT_properties, RO_PT_runtime,
    RO_PT_model_info, RO_PT_event_log,
)
def register():
    for c in classes:
        bpy.utils.register_class(c)
def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)