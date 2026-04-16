"""Graph analytics — white-space analysis and summary statistics.

``find_white_space`` enumerates every (material_class x condition_bin) pair
and flags those the database has never observed. These are experimental gaps
— opportunities for Bayesian active learning (see FusionGuide) to recommend
the next experiment.
"""

from __future__ import annotations

from collections import Counter
from typing import Iterable

import networkx as nx
import pandas as pd

from fusiongraph.builder import DOSE_BINS, TEMP_BINS
from fusiongraph.schema import EdgeType, NodeType


def _material_classes(G: nx.Graph) -> list[str]:
    return [
        d["material_class"]
        for _, d in G.nodes(data=True)
        if d.get("node_type") == NodeType.MATERIAL.value
    ]


def _condition_pairs() -> list[tuple[str, str]]:
    return [(d, t) for d, *_ in DOSE_BINS for t, *_ in TEMP_BINS]


def find_white_space(G: nx.MultiDiGraph) -> pd.DataFrame:
    """Return a DataFrame of (material_class, dose_bin, temp_bin) slots.

    Columns:
        material_class: str
        dose_bin: str
        temp_bin: str
        n_records: int  (0 means unexplored — a research opportunity)
        status: "gap" if n_records == 0 else "covered"
    """
    materials = _material_classes(G)
    observed: dict[tuple[str, str, str], int] = {}
    for u, v, data in G.edges(data=True):
        if data.get("relation") != EdgeType.MEASURED_UNDER.value:
            continue
        src = G.nodes[u]
        dst = G.nodes[v]
        if src.get("node_type") != NodeType.MATERIAL.value:
            continue
        if dst.get("node_type") != NodeType.CONDITION.value:
            continue
        key = (src["material_class"], dst["dose_bin"], dst["temp_bin"])
        observed[key] = observed.get(key, 0) + int(data.get("weight", 0))

    rows: list[dict] = []
    for cls in sorted(set(materials)):
        for dose_bin, temp_bin in _condition_pairs():
            n = observed.get((cls, dose_bin, temp_bin), 0)
            rows.append(
                {
                    "material_class": cls,
                    "dose_bin": dose_bin,
                    "temp_bin": temp_bin,
                    "n_records": n,
                    "status": "gap" if n == 0 else "covered",
                }
            )
    return pd.DataFrame(rows).sort_values(
        ["status", "material_class", "dose_bin", "temp_bin"], ascending=[False, True, True, True]
    ).reset_index(drop=True)


def graph_stats(G: nx.MultiDiGraph) -> dict:
    """Summary of node/edge counts by type."""
    node_counts = Counter(d.get("node_type") for _, d in G.nodes(data=True))
    edge_counts = Counter(d.get("relation") for _, _, d in G.edges(data=True))
    total_weight = sum(int(d.get("weight", 0)) for _, _, d in G.edges(data=True))
    return {
        "n_nodes": G.number_of_nodes(),
        "n_edges": G.number_of_edges(),
        "nodes_by_type": dict(node_counts),
        "edges_by_type": dict(edge_counts),
        "total_edge_weight": total_weight,
    }


__all__ = ["find_white_space", "graph_stats"]
