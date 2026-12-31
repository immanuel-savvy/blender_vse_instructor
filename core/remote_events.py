from typing import Dict, Callable, Optional
from .remote_runtime import ObjectRegistry, EchoGuard
from .remote_build import PropertyApplier, DriverBinder
import bpy
import time

class RuntimeState:
    playing = False
    policy = "IMMEDIATE"  # IMMEDIATE | ON_PLAY
    pending: Dict[str, dict] = {}
    event_log: list = []

    @classmethod
    def log(cls, line: str):
        cls.event_log.append(line)
        del cls.event_log[:-50]

class EventEmitter:
    @staticmethod
    def emit(event_id: str, object_id: Optional[str], payload: dict, source: str = "object"):
        from .remote_net import ServiceClient
        ok = ServiceClient.send({"type": "event", "event_id": event_id, "object_id": object_id,
                                "source": source, "payload": payload, "ts": time.time()})
        RuntimeState.log(f"{'>' if ok else 'x'} {source}:{event_id} {object_id or ''}")

class PropertyChangeWatcher:
    @staticmethod
    def on_depsgraph(scene, depsgraph=None):
        if EchoGuard.active() or not RuntimeState.playing:
            return
        for inst in ObjectRegistry.all():
            for ev in inst.record.model.events.values():
                if ev.kind != "property_change" or not ev.property_id:
                    continue
                cur = inst.bl_object.get(ev.property_id)
                if cur != inst.last_values.get(ev.property_id):
                    inst.last_values[ev.property_id] = cur
                    DriverBinder.evaluate(inst, only={ev.property_id})
                    EventEmitter.emit(ev.id, inst.object_id,
                                     {ev.property_id: cur, **{k: inst.bl_object.get(k) for k in ev.payload_props}})
    @staticmethod
    def install():
        if PropertyChangeWatcher.on_depsgraph not in bpy.app.handlers.depsgraph_update_post:
            bpy.app.handlers.depsgraph_update_post.append(PropertyChangeWatcher.on_depsgraph)
    @staticmethod
    def uninstall():
        if PropertyChangeWatcher.on_depsgraph in bpy.app.handlers.depsgraph_update_post:
            bpy.app.handlers.depsgraph_update_post.remove(PropertyChangeWatcher.on_depsgraph)

class MessageRouter:
    handlers: Dict[str, Callable[[dict], None]] = {}

    @classmethod
    def dispatch(cls, msg: dict):
        h = cls.handlers.get(msg.get("type"))
        if h:
            h(msg)
        else:
            print("[RemoteObjects] unhandled:", msg.get("type"))

    @classmethod
    def resubscribe_all(cls):
        for inst in ObjectRegistry.all():
            from .remote_net import ServiceClient
            ServiceClient.send({"type": "subscribe", "object_id": inst.object_id, "rev": inst.rev})

# -- server -> client handlers:
def _on_snapshot(msg):
    inst = ObjectRegistry.get(msg["object_id"])
    if inst:
        inst.rev = msg.get("rev", inst.rev)
        PropertyApplier.apply(inst, msg.get("values", {}))
        inst.sync_status = "running" if RuntimeState.playing else "initialized"
def _on_patch(msg):
    inst = ObjectRegistry.get(msg["object_id"])
    if not inst:
        return
    rev = msg.get("rev", 0)
    if rev <= inst.rev:
        return
    if rev > inst.rev + 1:
        from .remote_net import ServiceClient
        ServiceClient.send({"type": "subscribe", "object_id": inst.object_id, "rev": inst.rev})
        return
    inst.rev = rev
    if RuntimeState.policy == "ON_PLAY" and not RuntimeState.playing:
        RuntimeState.pending.setdefault(inst.object_id, {}).update(msg.get("values", {}))
    else:
        PropertyApplier.apply(inst, msg.get("values", {}))
def _on_error(msg):
    inst = ObjectRegistry.get(msg.get("object_id", ""))
    if inst:
        inst.sync_status, inst.last_error = "error", msg.get("message", "")

MessageRouter.handlers.update({
    "state.snapshot": _on_snapshot,
    "state.patch": _on_patch,
    "error": _on_error,
})