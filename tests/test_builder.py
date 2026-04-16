"""Tests for FusionGraphBuilder against a synthetic SQLite fixture."""

from __future__ import annotations

from collections import Counter

import networkx as nx
import pytest

from fusiongraph.builder import (
    FusionGraphBuilder,
    _bin_dose,
    _bin_temp,
    _canonicalise_facility,
    _report_label,
)
from fusiongraph.schema import EdgeType, NodeType


def test_from_sqlite_loads_dataframes(synthetic_db):
    b = FusionGraphBuilder.from_sqlite(synthetic_db)
    assert len(b.materials) == 3
    assert len(b.irradiation) == 4
    assert len(b.mechanical) == 5
    assert len(b.papers) == 2


def test_build_produces_multidigraph(synthetic_graph):
    assert isinstance(synthetic_graph, nx.MultiDiGraph)
    assert synthetic_graph.number_of_nodes() > 0
    assert synthetic_graph.number_of_edges() > 0


def test_build_has_all_five_node_types(synthetic_graph):
    types = Counter(d["node_type"] for _, d in synthetic_graph.nodes(data=True))
    for t in NodeType:
        assert types.get(t.value, 0) > 0, f"missing nodes of type {t.value}"


def test_build_has_all_four_edge_types(synthetic_graph):
    rels = Counter(d.get("relation") for _, _, d in synthetic_graph.edges(data=True))
    for t in EdgeType:
        assert rels.get(t.value, 0) > 0, f"missing edges of type {t.value}"


def test_edges_carry_weight(synthetic_graph):
    for _, _, d in synthetic_graph.edges(data=True):
        assert "weight" in d
        assert isinstance(d["weight"], int)
        assert d["weight"] >= 1


def test_facility_canonicalisation():
    # All these should collapse to FFTF.
    assert _canonicalise_facility("FFTF/MOTA 2B") == "FFTF"
    assert _canonicalise_facility("Fast Flux Test Facility") == "FFTF"
    # Others
    assert _canonicalise_facility("ion beam") == "ion_beam"
    assert _canonicalise_facility("HFIR") == "HFIR"
    assert _canonicalise_facility(None) is None
    assert _canonicalise_facility("") is None


def test_dose_and_temp_binning():
    assert _bin_dose(0.1) == "low_dose"
    assert _bin_dose(5.0) == "mid_dose"
    assert _bin_dose(100.0) == "high_dose"
    assert _bin_dose(None) is None
    assert _bin_temp(100.0) == "low_T"
    assert _bin_temp(400.0) == "mid_T"
    assert _bin_temp(800.0) == "high_T"


def test_report_label_from_ornl_url():
    canon, src = _report_label(
        "https://fmp.ornl.gov/semiannual-progress-reports/fusion-materials-semiannual-progress-report-42.pdf",
        "ornl_42",
    )
    assert canon == "report:ornl_vol_42"
    assert src == "ornl_vol_42"


def test_report_label_from_paper_id_string():
    canon, src = _report_label(None, "ornl_10")
    assert canon == "report:ornl_vol_10"
    assert src == "ornl_vol_10"

    canon, src = _report_label(None, "sdc_ic_iter")
    assert canon == "report:sdc_ic"
    assert src == "sdc_ic"


def test_missing_sqlite_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        FusionGraphBuilder.from_sqlite(tmp_path / "nope.sqlite")


def test_build_on_real_db_if_available(real_db):
    g = FusionGraphBuilder.from_sqlite(real_db).build()
    # The real DB should produce a graph with thousands of edges.
    assert g.number_of_nodes() > 50
    assert g.number_of_edges() > 500
