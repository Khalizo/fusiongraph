"""3D plotly figure assembly for a FusionGraph."""

from __future__ import annotations

import math
from typing import Optional

import networkx as nx
import numpy as np
import plotly.graph_objects as go

from fusiongraph.schema import NODE_COLOR, NodeType


# Stratified layout: each NodeType gets its own horizontal Y-layer.
# Layer ordering is bottom -> top: reports → facilities → conditions → properties → materials,
# placing materials at the top so the visual reads as "raw documentation flows up to the
# materials they describe." Adjacent layers are 0.9 apart to keep edges short.
TYPED_Y: dict[NodeType, float] = {
    NodeType.REPORT:     -1.8,
    NodeType.FACILITY:   -0.9,
    NodeType.CONDITION:   0.0,
    NodeType.PROPERTY:    0.9,
    NodeType.MATERIAL:    1.8,
}

# Radius of each disk in the x-z plane — sized to the number of nodes in that layer
# so the layout doesn't collapse where there are few nodes.
TYPED_DISK_R: dict[NodeType, float] = {
    NodeType.MATERIAL:   0.9,    # 21 nodes
    NodeType.PROPERTY:   0.55,   # 12 nodes
    NodeType.CONDITION:  0.5,    # 9 nodes
    NodeType.FACILITY:   1.1,    # 26 nodes
    NodeType.REPORT:     1.7,    # 66 nodes — biggest disk
}


def typed_layout(
    G: nx.Graph,
    z_levels: Optional[dict[NodeType, float]] = None,
    disk_radii: Optional[dict[NodeType, float]] = None,
    jitter: float = 0.04,
    seed: int = 42,
) -> dict[str, np.ndarray]:
    """Stratified-disk layout. Each NodeType lives on its own horizontal Z-plane
    (Z is the up-axis in plotly's default camera). Nodes within a layer are
    spread evenly around a circle of that layer's radius. The result is a stack
    of disks with edges flowing vertically — the schema becomes visible.
    """
    rng = np.random.default_rng(seed)
    z_levels = z_levels or TYPED_Y
    disk_radii = disk_radii or TYPED_DISK_R

    by_type: dict[str, list[str]] = {}
    for node_id, data in G.nodes(data=True):
        by_type.setdefault(data.get("node_type", ""), []).append(node_id)

    pos: dict[str, np.ndarray] = {}
    for type_name, nodes in by_type.items():
        try:
            t = NodeType(type_name)
            z = z_levels[t]
            r = disk_radii[t]
        except (ValueError, KeyError):
            z, r = 0.0, 1.0
        nodes = sorted(nodes)  # deterministic
        n = max(len(nodes), 1)
        for i, node_id in enumerate(nodes):
            theta = 2.0 * math.pi * i / n
            x = r * math.cos(theta)
            y = r * math.sin(theta)
            j = rng.uniform(-jitter, jitter, size=3)
            # tiny z-jitter so labels don't perfectly overlap when viewed edge-on
            pos[node_id] = np.array([x + j[0], y + j[1], z + 0.05 * j[2]])
    return pos


def compute_layout(
    G: nx.Graph,
    layout: str = "spring",
    seed: int = 42,
    k: float = 1.8,
    iterations: int = 120,
) -> dict[str, np.ndarray]:
    """Compute 3D node positions.

    layout="spring" — force-directed (natural clustering by connectivity).
    layout="typed"  — concentric shells by NodeType (clean schema view).
    """
    if layout == "typed":
        return typed_layout(G, seed=seed)
    if layout != "spring":
        raise ValueError(f"Unknown layout {layout!r}; use 'spring' or 'typed'.")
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
    layout: str = "spring",
) -> go.Figure:
    """Build a plotly 3D scatter figure.

    Nodes are coloured by ``NodeType``; size encodes degree + n_records.
    Edges are drawn as grey line segments with opacity scaled by weight.
    """
    if pos is None:
        pos = compute_layout(G, layout=layout)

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

    # Initial camera is layout-aware: spring uses an organic angle, typed sits
    # back further with a slight tilt so the stratified disks are visible.
    if layout == "typed":
        camera = dict(eye=dict(x=2.4, y=2.4, z=0.8), up=dict(x=0, y=0, z=1))
        aspectmode = "data"   # preserve the stretched-vertical proportions
    else:
        camera = dict(eye=dict(x=1.6, y=1.6, z=0.7), up=dict(x=0, y=0, z=1))
        aspectmode = "cube"

    fig.update_layout(
        title=dict(text=title, x=0.5, font=dict(color="#EEEEEE", size=20)),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        scene=dict(
            xaxis=dict(visible=False),
            yaxis=dict(visible=False),
            zaxis=dict(visible=False),
            bgcolor="#0B1021",
            aspectmode=aspectmode,
            camera=camera,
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


__all__ = ["compute_layout", "typed_layout", "build_figure", "TYPED_Y", "TYPED_DISK_R"]
