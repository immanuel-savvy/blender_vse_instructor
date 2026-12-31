import bpy
import json
from typing import Any, Dict, Optional, Set
from .schema import ObjectRecord, ModelDefinition
from .remote_runtime import ObjectInstance, ObjectRegistry, EchoGuard
from .remote_net import ServiceClient, HttpApi

class PropertyApplier:
    @staticmethod
    def define(obj: bpy.types.Object, model: ModelDefinition):
        with EchoGuard():
            for p in model.properties.values():
                obj[p.id] = p.default
                try:
                    ui = obj.id_properties_ui(p.id)
                    kw = {"description": p.name}
                    if p.min is not None: kw["min"] = p.min
                    if p.max is not None: kw["max"] = p.max
                    ui.update(**kw)
                except Exception:
                    pass

    @staticmethod
    def apply(inst: ObjectInstance, values: Dict[str, Any]):
        model = inst.record.model
        with EchoGuard():
            for pid, v in values.items():
                pdef = model.properties.get(pid)
                if not pdef:
                    inst.last_error = f"unknown property '{pid}'"
                    continue
                if pdef.min is not None and isinstance(v, (int, float)):
                    v = max(pdef.min, v)
                if pdef.max is not None and isinstance(v, (int, float)):
                    v = min(pdef.max, v)
                inst.bl_object[pid] = v
                inst.last_values[pid] = v
            DriverBinder.evaluate(inst, only=set(values))

class DriverBinder:
    @staticmethod
    def evaluate(inst: ObjectInstance, only: Optional[Set[str]] = None):
        for d in inst.record.model.drivers:
            if only is not None and d.property_id not in only:
                continue
            v = inst.bl_object.get(d.property_id)
            if v is None: continue
            try:
                head, _, last = d.target.rpartition(".")
                target = inst.bl_object.path_resolve(head) if head else inst.bl_object
                val = v * d.scale + d.offset if isinstance(v, (int, float)) else v
                setattr(target, last, val)
            except Exception as e:
                inst.last_error = f"driver '{d.target}': {e}"

class ConnectorBuilder:
    @staticmethod
    def register(inst: ObjectInstance):
        inst.bl_object["ro_connectors"] = json.dumps(
            {c.id: {"kind": c.kind, "ref": c.ref} for c in inst.record.model.connectors.values()}
        )

class ModelBuilder:
    @staticmethod
    def build(record: ObjectRecord) -> bpy.types.Object:
        mesh = bpy.data.meshes.new(f"RO_{record.object_id}")
        obj = bpy.data.objects.new(f"RO_{record.object_id}", mesh)
        bpy.context.scene.collection.objects.link(obj)
        obj[ObjectInstance.TAG] = record.object_id
        obj["ro_model_id"] = record.model.model_id
        # TODO: GeometryCompiler.build(record.model.geometry, mesh)
        return obj

class ObjectLoader:
    @staticmethod
    def load(object_id: str, api: HttpApi) -> ObjectInstance:
        if ObjectRegistry.get(object_id):
            raise RuntimeError(f"{object_id} already loaded")
        record = api.get_object(object_id)
        obj = ModelBuilder.build(record)
        PropertyApplier.define(obj, record.model)
        inst = ObjectInstance(record, obj)
        ConnectorBuilder.register(inst)
        ObjectRegistry.add(inst)
        PropertyApplier.apply(inst, record.values)
        ServiceClient.send({"type": "subscribe", "object_id": object_id, "rev": inst.rev})
        return inst

    @staticmethod
    def unload(object_id: str):
        inst = ObjectRegistry.get(object_id)
        if not inst:
            return
        ServiceClient.send({"type": "unsubscribe", "object_id": object_id})
        if inst.bl_object and inst.bl_object.name in bpy.data.objects:
            bpy.data.objects.remove(inst.bl_object, do_unlink=True)
        ObjectRegistry.remove(object_id)