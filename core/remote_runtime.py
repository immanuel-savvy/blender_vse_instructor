import bpy
from typing import Any, Dict, Optional, List
from .schema import ObjectRecord

class EchoGuard:
    _depth = 0
    def __enter__(self):
        EchoGuard._depth += 1
    def __exit__(self, *a):
        EchoGuard._depth -= 1
    @classmethod
    def active(cls) -> bool:
        return cls._depth > 0

class ObjectInstance:
    TAG = "ro_object_id"
    def __init__(self, record: ObjectRecord, bl_object: bpy.types.Object):
        self.record = record
        self.bl_object = bl_object
        self.rev = record.rev
        self.last_values: Dict[str, Any] = dict(record.values)
        self.sync_status = "initialized"
        self.last_error = ""
    @property
    def object_id(self):
        return self.record.object_id

class ObjectRegistry:
    _items: Dict[str, ObjectInstance] = {}
    @classmethod
    def add(cls, inst: ObjectInstance):
        cls._items[inst.object_id] = inst
    @classmethod
    def get(cls, oid: str) -> Optional[ObjectInstance]:
        return cls._items.get(oid)
    @classmethod
    def remove(cls, oid: str):
        cls._items.pop(oid, None)
    @classmethod
    def all(cls) -> List[ObjectInstance]:
        return list(cls._items.values())
    @classmethod
    def clear(cls):
        cls._items.clear()