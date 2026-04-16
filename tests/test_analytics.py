"""Tests for white-space analysis and graph summary stats."""

from __future__ import annotations

import pandas as pd

from fusiongraph.analytics import find_white_space, graph_stats


def test_graph_stats_shape(synthetic_graph):
    s = graph_stats(synthetic_graph)
    assert s["n_nodes"] == synthetic_graph.number_of_nodes()
    assert s["n_edges"] == synthetic_graph.number_of_edges()
    assert "nodes_by_type" in s and "edges_by_type" in s
    assert s["total_edge_weight"] > 0


def test_white_space_returns_dataframe(synthetic_graph):
    ws = find_white_space(synthetic_graph)
    assert isinstance(ws, pd.DataFrame)
    assert set(ws.columns) == {
        "material_class",
        "dose_bin",
        "temp_bin",
        "n_records",
        "status",
    }


def test_white_space_covers_three_material_classes(synthetic_graph):
    """The synthetic DB has 3 material classes x 9 condition bins = 27 rows."""
    ws = find_white_space(synthetic_graph)
    assert len(ws) == 3 * 9


def test_white_space_status_values(synthetic_graph):
    ws = find_white_space(synthetic_graph)
    assert set(ws["status"].unique()).issubset({"gap", "covered"})
    # The synthetic DB has 4 measured cells — the rest must be gaps.
    assert (ws["status"] == "gap").sum() > 0
    assert (ws["status"] == "covered").sum() > 0
