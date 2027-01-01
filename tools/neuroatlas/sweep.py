"""Tessellate selected source paths with parallel-transport circular sections."""

from __future__ import annotations

import numpy as np

# isort: split
# Bootstrap this project’s sibling geometry helpers before importing them.
from atlas import Paths

# isort: split
from modelio import Geometry, combine


def unit(a):
    magnitude = np.linalg.norm(a, axis=-1, keepdims=True)
    if magnitude.min() < 1.0e-12:
        raise ValueError("Degenerate direction in a selected path")
    return a / magnitude


def tube(x, radius, sides=8):
    """Use endpoint caps so each spline can be tested as a closed component.

    Limit the *display* radius at a sharp corner to prevent neighbouring
    rings passing through one another. Input center lines stay unchanged.
    """
    step = np.diff(x, axis=0)
    lengths = np.linalg.norm(step, axis=1)
    dirs = unit(step)
    tangent = unit(np.vstack([dirs[0], dirs[:-1] + dirs[1:], dirs[-1]]))
    cos_half = np.sum(tangent[:-1] * dirs, axis=1)
    if np.any(cos_half <= 0):
        raise ValueError("Path reverses direction")
    tan_half = np.sqrt(np.maximum(0, 1 - cos_half[1:] ** 2)) / cos_half[1:]
    limit = 0.40 * np.minimum(lengths[1:], lengths[:-1]) / np.maximum(1e-12, tan_half)
    width = radius.copy()
    width[1:-1] = np.minimum(width[1:-1], limit)
    # Propagate the curvature limit across neighbouring rings. An isolated
    # infinitesimal ring would not keep the inside of a sharp bend separate.
    arc = np.r_[0, np.cumsum(lengths)]
    for i in np.flatnonzero(width < radius):
        width = np.minimum(width, width[i] + 0.18 * np.abs(arc - arc[i]))
    # Avoid twisting the display ribbon around piecewise curves.
    axis = np.empty_like(tangent)
    seed = np.eye(3)[abs(tangent[0]).argmin()]
    axis[0] = unit(np.cross(tangent[0], seed))
    for i in range(1, len(tangent)):
        a, b = tangent[i - 1], tangent[i]
        # Minimal rotation of a transported, perpendicular direction.
        axis[i] = axis[i - 1] - ((axis[i - 1] @ b) / (1 + a @ b)) * (a + b)
    axis = unit(axis)
    normal = unit(np.cross(tangent, axis))
    angle = np.arange(sides) * 2 * np.pi / sides
    ring = (
        axis[:, None] * np.cos(angle)[None, :, None]
        + normal[:, None] * np.sin(angle)[None, :, None]
    )
    surface = x[:, None, :] + width[:, None, None] * ring
    p = np.vstack((surface.reshape(-1, 3), x[0], x[-1]))
    a = np.arange((len(x) - 1) * sides, dtype=np.int32)
    b = a + 1 - (a % sides == sides - 1) * sides
    strip = np.vstack(
        (np.column_stack((a, b, a + sides)), np.column_stack((b, b + sides, a + sides)))
    )
    start, end = len(p) - 2, len(p) - 1
    first = np.column_stack((np.repeat(start, sides), b[:sides], a[:sides]))
    last = np.column_stack(
        (np.repeat(end, sides), a[-sides:] + sides, b[-sides:] + sides)
    )
    obj = Geometry(p, np.vstack((strip, first, last)).astype(np.int32))
    if obj.signed_volume() <= 0:
        raise ValueError("Unexpected tube orientation")
    return obj, width


def objects(paths: Paths, rows, x):
    result = {}
    widths = []
    for item in rows:
        parts = []
        for name, sl in paths.records.items():
            if not name.startswith(item.source + "#"):
                continue
            g, r = tube(
                x[sl], paths.radii[sl], 12 if paths.radii[sl].max() > 0.002 else 8
            )
            parts.append(g)
            widths.append(r)
        result[item.key] = combine(parts)
    return result, np.concatenate(widths)
