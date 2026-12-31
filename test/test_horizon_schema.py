import importlib.util
from pathlib import Path

FILE = Path(__file__).resolve().parents[1] / "core" / "schema.py"
SPEC = importlib.util.spec_from_file_location("horizon_schema", FILE)
mod = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mod)

ConnectorDef = mod.ConnectorDef
ModelDefinition = mod.ModelDefinition
ConnectorUsagePolicy = mod.ConnectorUsagePolicy


def test_connector_manifest_parses_props_and_usage():
    connector = ConnectorDef.from_manifest(
        {
            "name": "mounting_surface",
            "empty": "MountingSurface",
            "props": {
                "x": {"value": 0, "limits": [-2, 2]},
                "y": {"value": 1, "limits": [0, 3]},
            },
            "usage": {"type": "consumable", "scope": "per_role"},
        }
    )

    assert connector.name == "mounting_surface"
    assert connector.empty == "MountingSurface"
    assert connector.props["x"].value == 0
    assert connector.props["x"].limits == [-2, 2]
    assert connector.usage.type == "consumable"
    assert connector.usage.scope == "per_role"


def test_model_definition_reads_horizon_connectors():
    model = ModelDefinition.from_json(
        {
            "id": "table_top",
            "name": "table_top",
            "connectors": [
                {"name": "front_left", "empty": "connector_front_left"},
                {
                    "name": "mounting_surface",
                    "empty": "MountingSurface",
                    "usage": {"type": "reusable", "limit": 4},
                },
            ],
        }
    )

    assert "front_left" in model.connectors
    assert model.connectors["front_left"].empty == "connector_front_left"
    assert model.connectors["mounting_surface"].usage.limit == 4


def test_connector_usage_enforces_limits_and_consumption():
    connector = ConnectorDef.from_manifest(
        {
            "name": "single_attachment",
            "empty": "AttachmentPoint",
            "props": {
                "x": {"value": 0, "limits": [-2, 2]},
            },
            "usage": {"type": "consumable", "scope": "total"},
        }
    )

    assert connector.validate_value("x", 0.5) is True
    assert connector.validate_value("x", 99) is False

    usage = ConnectorUsagePolicy(type="consumable", scope="total")
    assert usage.allow_reference("source", {"source": 0, "target": 0}) is True
    assert usage.allow_reference("source", {"source": 1, "target": 0}) is False
    assert usage.allow_reference("target", {"source": 0, "target": 1}) is False

    reuse = ConnectorUsagePolicy(type="reusable", limit=2)
    assert reuse.allow_reference("source", {"source": 1, "target": 0}) is True
    assert reuse.allow_reference("target", {"source": 1, "target": 2}) is False
