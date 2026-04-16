"""3D plotly figure assembly for a FusionGraph."""

from __future__ import annotations

from typing import Optional

import networkx as nx
import numpy as np
import plotly.graph_objects as go

from fusiongraph.schema import NODE_COLOR, NodeType


def compute_layout(
    G: nx.Graph,
    seed: int = 42,
    k: float = 0.5,
    iterations: int = 80,
) -> dict[str, np.ndarray]:
    """3D spring layout. Deterministic for a given seed."""
    # spring_layout accepts MultiDiGraph but treats edges as undirected for
    # force calculation. That matches the physical intuition we want.
    return nx.spring_layout(
        G, dim=3, seed=seed, k=k, iterations=iterations, weight="weight"
    )


def _node_size(degree: int, n_records: int) -> float:
    """Map (degree, record count) -> marker size in px."""
    # Log-scale n_records so a few massive nodes don't dwarf the rest.
    base = 6.0
    return base + 2.5 * np.sqrt(max(degree, 1)) + 1.2 * np.log1p(max(n_records, 0))


def build_figure(
    G: nx.MultiDiGraph,
    pos: Optional[dict[str, np.ndarray]] = None,
    title: str = "FusionGraph",
    width: int = 900,
    height: int = 900,
) -> go.Figure:
    """Build a plotly 3D scatter figure.

    Nodes are coloured by ``NodeType``; size encodes degree + n_records.
    Edges are drawn as grey line segments with opacity scaled by weight.
    """
    if pos is None:
        pos = compute_layout(G)

    # -------- edges --------
    edge_x: list[Optional[float]] = []
    edge_y: list[Optional[float]] = []
    edge_z: list[Optional[float]] = []
    for u, v, _ in G.edges(data=True):
        if u not in pos or v not in pos:
            continue
        x0, y0, z0 = pos[u]
        x1, y1, z1 = pos[v]
        edge_x.extend([x0, x1, None])
        edge_y.extend([y0, y1, None])
        edge_z.extend([z0, z1, None])

    edge_trace = go.Scatter3d(
        x=edge_x,
        y=edge_y,
        z=edge_z,
        mode="lines",
        line=dict(color="rgba(180,180,180,0.25)", width=1.5),
        hoverinfo="skip",
        name="edges",
        showlegend=False,
    )

    # -------- nodes (one trace per type -> legend + correct colours) --------
    traces: list[go.Scatter3d] = [edge_trace]

    degree_map = dict(G.degree())

    for node_type in NodeType:
        xs, ys, zs, colors, sizes, texts = [], [], [], [], [], []
        for node_id, data in G.nodes(data=True):
            if data.get("node_type") != node_type.value:
                continue
            if node_id not in pos:
                continue
            x, y, z = pos[node_id]
            xs.append(x)
            ys.append(y)
            zs.append(z)
            colors.append(NODE_COLOR[node_type])
            deg = degree_map.get(node_id, 0)
            nrec = int(data.get("n_records", 0))
            sizes.append(_node_size(deg, nrec))
            label = data.get("label", node_id)
            texts.append(
                f"<b>{label}</b><br>"
                f"type: {node_type.value}<br>"
                f"degree: {deg}<br>"
                f"records: {nrec}"
            )
        if not xs:
            continue
        traces.append(
            go.Scatter3d(
                x=xs,
                y=ys,
                z=zs,
                mode="markers",
                marker=dict(
                    size=sizes,
                    color=colors,
                    line=dict(color="rgba(255,255,255,0.35)", width=0.5),
                    opacity=0.95,
                ),
                text=texts,
                hoverinfo="text",
                name=node_type.value,
            )
        )

    fig = go.Figure(data=traces)
    fig.update_layout(
        title=dict(text=title, x=0.5, font=dict(color="#EEEEEE", size=20)),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        scene=dict(
            xaxis=dict(visible=False),
            yaxis=dict(visible=False),
            zaxis=dict(visible=False),
            bgcolor="#0B1021",
            aspectmode="cube",
        ),
        legend=dict(
            font=dict(color="#EEEEEE"),
            bgcolor="rgba(0,0,0,0)",
            x=0.02,
            y=0.98,
        ),
        margin=dict(l=0, r=0, t=40, b=0),
        width=width,
        height=height,
    )
    return fig


__all__ = ["compute_layout", "build_figure"]
