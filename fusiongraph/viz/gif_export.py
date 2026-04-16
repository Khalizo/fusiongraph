"""Render a rotating 3D FusionGraph as an animated GIF (+ a hero PNG).

Uses ``kaleido`` to rasterise each plotly frame (camera is rotated around the
z-axis). ``imageio`` then stitches the PNG frames into a looping GIF.
"""

from __future__ import annotations

import io
import math
from pathlib import Path
from typing import Optional

import imageio.v2 as imageio
import networkx as nx
import numpy as np
import plotly.graph_objects as go
from PIL import Image

from fusiongraph.viz.plot_3d import build_figure, compute_layout


# Per-layout orbit radius + camera elevation. The stratified ("typed") layout
# is taller (z range ~ ±1.8) and needs a wider orbit + slightly tilted-up eye
# so all the disks fit in frame.
_CAMERA_PRESETS: dict[str, dict[str, float]] = {
    "spring": dict(radius=1.8, elevation=0.35),
    "typed":  dict(radius=2.8, elevation=0.55),
}


def _camera(angle_deg: float, radius: float = 1.8, elevation: float = 0.35) -> dict:
    """Camera eye position for a z-axis rotation at ``angle_deg``."""
    a = math.radians(angle_deg)
    return dict(
        eye=dict(
            x=radius * math.cos(a),
            y=radius * math.sin(a),
            z=elevation,
        ),
        up=dict(x=0, y=0, z=1),
        center=dict(x=0, y=0, z=0),
    )


def _frame_bytes(fig: go.Figure, angle_deg: float, size_px: int,
                 radius: float, elevation: float) -> bytes:
    fig.update_layout(scene_camera=_camera(angle_deg, radius=radius, elevation=elevation))
    return fig.to_image(format="png", width=size_px, height=size_px, engine="kaleido")


def render_rotating_gif(
    G: nx.MultiDiGraph,
    output_path: str | Path,
    frames: int = 60,
    size_px: int = 700,
    fps: int = 20,
    title: str = "FusionGraph",
    max_bytes: int = 8 * 1024 * 1024,
    layout: str = "spring",
) -> Path:
    """Render a 360° rotating GIF of ``G``. Returns the output path.

    If the first attempt exceeds ``max_bytes``, automatically re-renders at
    600 px to hit the target size.
    """
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)

    pos = compute_layout(G, layout=layout)
    fig = build_figure(G, pos=pos, title=title, width=size_px, height=size_px)
    cam = _CAMERA_PRESETS.get(layout, _CAMERA_PRESETS["spring"])

    def _build_frames(px: int) -> list[np.ndarray]:
        out: list[np.ndarray] = []
        for i in range(frames):
            angle = 360.0 * i / frames
            png = _frame_bytes(fig, angle, px, radius=cam["radius"], elevation=cam["elevation"])
            img = Image.open(io.BytesIO(png)).convert("RGB")
            # quantize to 256 colours so imageio doesn't bloat the palette.
            img = img.quantize(colors=128, method=Image.FASTOCTREE).convert("RGB")
            out.append(np.array(img))
        return out

    arrays = _build_frames(size_px)
    imageio.mimsave(output, arrays, format="GIF", fps=fps, loop=0)

    # Down-scale if we blew past the size budget.
    if output.stat().st_size > max_bytes and size_px > 600:
        arrays = _build_frames(600)
        imageio.mimsave(output, arrays, format="GIF", fps=fps, loop=0)

    return output


def render_hero_png(
    G: nx.MultiDiGraph,
    output_path: str | Path,
    angle_deg: float = 45.0,
    size_px: int = 1200,
    title: str = "FusionGraph",
    pos: Optional[dict] = None,
    layout: str = "spring",
) -> Path:
    """Render a single high-resolution hero PNG."""
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    if pos is None:
        pos = compute_layout(G, layout=layout)
    fig = build_figure(G, pos=pos, title=title, width=size_px, height=size_px)
    cam = _CAMERA_PRESETS.get(layout, _CAMERA_PRESETS["spring"])
    fig.update_layout(scene_camera=_camera(angle_deg, radius=cam["radius"], elevation=cam["elevation"]))
    fig.write_image(str(output), width=size_px, height=size_px, engine="kaleido")
    return output


__all__ = ["render_rotating_gif", "render_hero_png"]
