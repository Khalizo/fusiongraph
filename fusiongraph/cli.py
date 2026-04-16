"""FusionGraph command-line interface."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import click
import networkx as nx

from fusiongraph.analytics import find_white_space, graph_stats
from fusiongraph.builder import FusionGraphBuilder


_DEFAULT_DB = "/Users/khalizo/Documents/coding_projects/fusion_energy/data/fusionmatdb.sqlite"


def _load_graph(db: str) -> nx.MultiDiGraph:
    return FusionGraphBuilder.from_sqlite(db).build()


@click.group(help="FusionGraph — 3D knowledge graph of fusion materials irradiation data.")
@click.version_option("0.1.0", prog_name="fusiongraph")
def main() -> None:  # pragma: no cover - entry point
    pass


@main.command("build", help="Build the graph and cache to GraphML.")
@click.option("--db", default=_DEFAULT_DB, show_default=True, help="Path to FusionMatDB SQLite.")
@click.option("--output", "-o", default="fusiongraph.graphml", show_default=True)
def build_cmd(db: str, output: str) -> None:
    G = _load_graph(db)
    # MultiDiGraph -> GraphML works, but we flatten to a DiGraph for portability.
    H = nx.DiGraph()
    for n, d in G.nodes(data=True):
        H.add_node(n, **{k: v for k, v in d.items() if v is not None})
    for u, v, d in G.edges(data=True):
        # Keep weight + relation only (GraphML scalars).
        H.add_edge(
            u,
            v,
            weight=int(d.get("weight", 1)),
            relation=str(d.get("relation", "")),
        )
    out = Path(output)
    out.parent.mkdir(parents=True, exist_ok=True)
    nx.write_graphml(H, out)
    click.echo(f"Wrote graph: {out}  ({len(G.nodes)} nodes, {len(G.edges)} edges)")


_LAYOUT_CHOICES = click.Choice(["spring", "typed"], case_sensitive=False)


@main.command("render", help="Export an interactive HTML graph.")
@click.option("--db", default=_DEFAULT_DB, show_default=True)
@click.option("--html", "html_path", default=None, help="Output HTML path (default: figures/fusiongraph_<layout>.html)")
@click.option("--layout", type=_LAYOUT_CHOICES, default="spring", show_default=True,
              help="spring = force-directed (organic clusters); typed = concentric shells by node type.")
def render_cmd(db: str, html_path: str | None, layout: str) -> None:
    from fusiongraph.viz.html_export import export_html

    G = _load_graph(db)
    if html_path is None:
        html_path = f"figures/fusiongraph_{layout}.html"
    out = export_html(G, html_path, layout=layout)
    click.echo(f"Wrote HTML ({layout} layout): {out}")


@main.command("gif", help="Render a rotating GIF of the graph.")
@click.option("--db", default=_DEFAULT_DB, show_default=True)
@click.option("--output", "-o", default="figures", show_default=True, help="Output directory.")
@click.option("--frames", default=60, show_default=True, type=int)
@click.option("--fps", default=20, show_default=True, type=int)
@click.option("--size", default=700, show_default=True, type=int, help="Frame pixel size.")
@click.option("--layout", type=_LAYOUT_CHOICES, default="spring", show_default=True,
              help="spring = force-directed; typed = concentric shells by node type.")
def gif_cmd(db: str, output: str, frames: int, fps: int, size: int, layout: str) -> None:
    from fusiongraph.viz.gif_export import render_hero_png, render_rotating_gif

    out_dir = Path(output)
    out_dir.mkdir(parents=True, exist_ok=True)
    G = _load_graph(db)

    gif_path = out_dir / f"fusiongraph_rotating_{layout}.gif"
    png_path = out_dir / f"fusiongraph_hero_{layout}.png"

    click.echo(f"Rendering {frames}-frame GIF ({layout} layout) -> {gif_path}")
    render_rotating_gif(G, gif_path, frames=frames, fps=fps, size_px=size, layout=layout)
    size_mb = gif_path.stat().st_size / (1024 * 1024)
    click.echo(f"GIF written: {gif_path}  ({size_mb:.2f} MB)")

    click.echo(f"Rendering hero PNG ({layout} layout) -> {png_path}")
    render_hero_png(G, png_path, layout=layout)
    click.echo(f"PNG written: {png_path}")


@main.command("stats", help="Print node / edge counts by type.")
@click.option("--db", default=_DEFAULT_DB, show_default=True)
@click.option("--json", "as_json", is_flag=True, help="Emit machine-readable JSON.")
def stats_cmd(db: str, as_json: bool) -> None:
    G = _load_graph(db)
    s = graph_stats(G)
    if as_json:
        click.echo(json.dumps(s, indent=2))
        return
    click.echo(f"FusionGraph: {s['n_nodes']} nodes · {s['n_edges']} edges · "
               f"total edge weight {s['total_edge_weight']:,}")
    click.echo("\nNodes by type:")
    for k, v in sorted(s["nodes_by_type"].items()):
        click.echo(f"  {k:12s} {v:>5d}")
    click.echo("\nEdges by type:")
    for k, v in sorted(s["edges_by_type"].items()):
        click.echo(f"  {k:15s} {v:>5d}")


@main.command("gaps", help="Print material x condition combinations with zero records.")
@click.option("--db", default=_DEFAULT_DB, show_default=True)
@click.option("--csv", "csv_path", default=None, help="Optional path to save the full table.")
def gaps_cmd(db: str, csv_path: str | None) -> None:
    G = _load_graph(db)
    ws = find_white_space(G)
    gaps = ws[ws["status"] == "gap"]
    click.echo(f"White-space analysis: {len(gaps)} of {len(ws)} (material_class x condition) cells empty")
    click.echo()
    # Group-by material to make it readable.
    for cls, sub in gaps.groupby("material_class"):
        bins = ", ".join(f"{r.dose_bin}/{r.temp_bin}" for r in sub.itertuples())
        click.echo(f"  {cls:22s} -> {bins}")
    if csv_path:
        out = Path(csv_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        ws.to_csv(out, index=False)
        click.echo(f"\nFull table written: {out}")


if __name__ == "__main__":  # pragma: no cover
    main()
