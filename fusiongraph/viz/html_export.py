"""Export an interactive standalone HTML page of the graph."""

from __future__ import annotations

from pathlib import Path

import networkx as nx

from fusiongraph.viz.plot_3d import build_figure


def export_html(
    G: nx.MultiDiGraph,
    output_path: str | Path,
    title: str = "FusionGraph",
    include_plotlyjs: str = "cdn",
    layout: str = "spring",
) -> Path:
    """Write the graph as a self-contained HTML file."""
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    fig = build_figure(G, title=title, layout=layout)
    fig.write_html(str(output), include_plotlyjs=include_plotlyjs, full_html=True)
    return output


__all__ = ["export_html"]
