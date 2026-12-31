import json
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class PropertyDef:
    id: str
    name: str
    type: str  # "float" | "int" | "bool" | "string" | "enum" | "vector3" | "color"
    default: Any = None
    min: Optional[float] = None
    max: Optional[float] = None
    enum_items: List[str] = field(default_factory=list)


@dataclass
class DriverDef:
    property_id: str
    target: str
    scale: float = 1.0
    offset: float = 0.0


@dataclass
class ConnectorPropertyDef:
    name: str
    value: Any = None
    limits: Optional[List[float]] = None

    @classmethod
    def from_value(cls, name: str, value: Any) -> "ConnectorPropertyDef":
        if isinstance(value, dict):
            return cls(name=name, value=value.get("value"), limits=value.get("limits"))
        return cls(name=name, value=value, limits=None)

    def validate(self, candidate: Any) -> bool:
        if self.limits is None:
            return True
        if not isinstance(candidate, (int, float)):
            return False
        lower, upper = self.limits
        return lower <= candidate <= upper


@dataclass
class ConnectorUsagePolicy:
    type: str = "reusable"
    scope: str = "total"
    limit: Optional[int] = None

    @classmethod
    def from_dict(cls, value: Optional[Dict[str, Any]]) -> "ConnectorUsagePolicy":
        if value is None:
            return cls()
        if isinstance(value, cls):
            return value
        return cls(
            type=str(value.get("type", "reusable")).lower(),
            scope=str(value.get("scope", "total")).lower(),
            limit=value.get("limit"),
        )

    def allow_reference(self, role: str, counts: Optional[Dict[str, int]] = None) -> bool:
        counts = counts or {}
        if self.type == "reusable":
            total = sum(int(v) for v in counts.values())
            if self.limit is None:
                return True
            return total < self.limit

        if self.scope == "total":
            return sum(int(v) for v in counts.values()) < 1

        current = int(counts.get(str(role).lower(), 0))
        return current < 1


@dataclass
class MechanismDeclaration:
    model: str
    port: Optional[str] = None
    properties: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_json(cls, value: Optional[Dict[str, Any]]) -> Optional["MechanismDeclaration"]:
        if value is None:
            return None
        return cls(
            model=value.get("model"),
            port=value.get("port"),
            properties=dict(value.get("properties", {})),
        )


@dataclass
class ConnectorDef:
    id: str
    kind: str = "connector"
    ref: Optional[str] = None
    name: Optional[str] = None
    empty: Optional[str] = None
    props: Dict[str, ConnectorPropertyDef] = field(default_factory=dict)
    usage: ConnectorUsagePolicy = field(default_factory=ConnectorUsagePolicy)
    mechanisms: List[MechanismDeclaration] = field(default_factory=list)

    def __post_init__(self):
        if self.name is None:
            self.name = self.id
        if self.id is None or self.id == "":
            self.id = self.name or self.empty or "connector"
        if self.empty is None and self.ref is not None:
            self.empty = self.ref
        if self.ref is None and self.empty is not None:
            self.ref = self.empty
        if self.usage is None:
            self.usage = ConnectorUsagePolicy()

    @classmethod
    def from_manifest(cls, value: Dict[str, Any]) -> "ConnectorDef":
        if not isinstance(value, dict):
            raise TypeError("Connector manifests must be dictionaries.")
        payload = dict(value)
        connector_id = payload.get("id") or payload.get("name") or payload.get("empty") or "connector"
        props = {}
        for raw_name, raw_value in payload.get("props", {}).items():
            props[raw_name] = ConnectorPropertyDef.from_value(raw_name, raw_value)
        usage = ConnectorUsagePolicy.from_dict(payload.get("usage"))
        mechanisms = [MechanismDeclaration.from_json(item) for item in payload.get("mechanisms", [])]
        mechanisms = [item for item in mechanisms if item is not None]
        return cls(
            id=connector_id,
            kind=payload.get("kind", "connector"),
            ref=payload.get("ref", payload.get("empty")),
            name=payload.get("name", connector_id),
            empty=payload.get("empty", payload.get("ref")),
            props=props,
            usage=usage,
            mechanisms=mechanisms,
        )

    @classmethod
    def from_json(cls, value: Dict[str, Any]) -> "ConnectorDef":
        return cls.from_manifest(value)

    def validate_value(self, prop_name: str, value: Any) -> bool:
        prop = self.props.get(prop_name)
        if prop is None:
            return True
        return prop.validate(value)

    def validate_usage(self, role: str, counts: Optional[Dict[str, int]] = None) -> bool:
        return self.usage.allow_reference(role, counts)


@dataclass
class EventDef:
    id: str
    kind: str
    property_id: Optional[str] = None
    payload_props: List[str] = field(default_factory=list)


@dataclass
class AssemblyConnection:
    source: Dict[str, str]
    target: Dict[str, str]

    @classmethod
    def from_json(cls, value: Dict[str, Any]) -> "AssemblyConnection":
        return cls(source=value.get("source", {}), target=value.get("target", {}))


@dataclass
class AssemblyDefinition:
    name: str
    instances: List[Dict[str, Any]] = field(default_factory=list)
    connections: List[AssemblyConnection] = field(default_factory=list)

    @classmethod
    def from_json(cls, value: Dict[str, Any]) -> "AssemblyDefinition":
        return cls(
            name=value.get("name", "assembly"),
            instances=list(value.get("instances", [])),
            connections=[AssemblyConnection.from_json(item) for item in value.get("connections", [])],
        )


@dataclass
class FixtureDefinition:
    id: str
    object_id: str
    connector: Optional[str] = None
    position: Optional[Dict[str, Any]] = None

    @classmethod
    def from_json(cls, value: Dict[str, Any]) -> "FixtureDefinition":
        return cls(
            id=value.get("id"),
            object_id=value.get("object_id") or value.get("object"),
            connector=value.get("connector"),
            position=value.get("position"),
        )


@dataclass
class SceneDefinition:
    name: str
    objects: List[Dict[str, Any]] = field(default_factory=list)
    assemblies: List[AssemblyDefinition] = field(default_factory=list)
    fixtures: List[FixtureDefinition] = field(default_factory=list)

    @classmethod
    def from_json(cls, value: Dict[str, Any]) -> "SceneDefinition":
        return cls(
            name=value.get("name", "scene"),
            objects=list(value.get("objects", [])),
            assemblies=[AssemblyDefinition.from_json(item) for item in value.get("assemblies", [])],
            fixtures=[FixtureDefinition.from_json(item) for item in value.get("fixtures", [])],
        )


@dataclass
class ModelDefinition:
    model_id: str
    name: str
    properties: Dict[str, PropertyDef] = field(default_factory=dict)
    drivers: List[DriverDef] = field(default_factory=list)
    connectors: Dict[str, ConnectorDef] = field(default_factory=dict)
    events: Dict[str, EventDef] = field(default_factory=dict)
    geometry: Optional[dict] = None

    @staticmethod
    def from_json(d: dict) -> "ModelDefinition":
        if "model_id" in d and "id" not in d:
            d = dict(d)
            d["id"] = d["model_id"]

        connectors: Dict[str, ConnectorDef] = {}
        for connector in d.get("connectors", []):
            if isinstance(connector, ConnectorDef):
                parsed = connector
            else:
                parsed = ConnectorDef.from_manifest(connector)
            connectors[parsed.name or parsed.id] = parsed

        return ModelDefinition(
            model_id=d.get("id") or d.get("model_id") or d.get("name"),
            name=d.get("name", d.get("id", d.get("model_id", "model"))),
            properties={p["id"]: PropertyDef(**p) for p in d.get("properties", [])},
            drivers=[DriverDef(**x) for x in d.get("drivers", [])],
            connectors=connectors,
            events={e["id"]: EventDef(**e) for e in d.get("events", [])},
            geometry=d.get("geometry"),
        )

    def get_connector(self, connector_name: str) -> Optional[ConnectorDef]:
        return self.connectors.get(connector_name)


@dataclass
class ObjectRecord:
    object_id: str
    model: ModelDefinition
    values: Dict[str, Any]
    rev: int = 0
    data_source_status: str = "unknown"

    @staticmethod
    def from_json(d: dict) -> "ObjectRecord":
        return ObjectRecord(
            d["id"],
            ModelDefinition.from_json(d["model"]),
            d.get("values", {}),
            d.get("rev", 0),
            d.get("data_source_status", "unknown"),
        )


__all__ = [
    "PropertyDef",
    "DriverDef",
    "ConnectorPropertyDef",
    "ConnectorUsagePolicy",
    "MechanismDeclaration",
    "ConnectorDef",
    "EventDef",
    "AssemblyConnection",
    "AssemblyDefinition",
    "FixtureDefinition",
    "SceneDefinition",
    "ModelDefinition",
    "ObjectRecord",
]