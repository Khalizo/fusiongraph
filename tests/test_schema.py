"""Unit tests for the graph schema models."""

from __future__ import annotations

import pytest

from fusiongraph.schema import (
    ConditionNode,
    EdgeType,
    FacilityNode,
    MaterialNode,
    NODE_COLOR,
    NodeType,
    PropertyNode,
    ReportNode,
)


def test_node_type_enum_values():
    assert {t.value for t in NodeType} == {
        "material",
        "property",
        "condition",
        "facility",
        "report",
    }


def test_edge_type_enum_values():
    assert {t.value for t in EdgeType} == {
        "tested_at",
        "exhibits",
        "measured_under",
        "documented_in",
    }


def test_node_color_table_complete():
    """Every node type must have a colour — rendering assumes this."""
    for t in NodeType:
        assert t in NODE_COLOR
        assert NODE_COLOR[t].startswith("#")


def test_material_node_valid():
    node = MaterialNode(
        id="material:rafm_steel",
        label="RAFM steel",
        material_class="RAFM_steel",
        n_records=5512,
        n_alloys=18,
    )
    assert node.node_type == NodeType.MATERIAL
    assert node.n_records == 5512


def test_property_node_serialises_to_dict():
    node = PropertyNode(
        id="property:yield_strength",
        label="yield strength",
        property_key="yield_strength",
        unit="MPa",
        n_records=2267,
    )
    d = node.model_dump(mode="json")
    assert d["node_type"] == "property"
    assert d["unit"] == "MPa"


def test_condition_node_carries_bins():
    c = ConditionNode(
        id="condition:mid_dose__mid_T",
        label="mid_dose / mid_T",
        dose_bin="mid_dose",
        temp_bin="mid_T",
    )
    assert c.dose_bin == "mid_dose"
    assert c.temp_bin == "mid_T"


def test_facility_node_and_report_node():
    f = FacilityNode(id="facility:HFIR", label="HFIR", family="fission", n_records=2590)
    assert f.family == "fission"
    r = ReportNode(id="report:ornl_vol_42", label="ornl_vol_42", source="ornl_vol_42", year=2020)
    assert r.year == 2020


def test_schema_rejects_missing_required_fields():
    with pytest.raises(Exception):
        MaterialNode(id="x", label="y")  # missing material_class
