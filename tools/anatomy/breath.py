"""Shared, smooth, illustrative inspiration field. Coordinates in metres."""

from __future__ import annotations

import numpy as np


def smoothstep(edge0, edge1, x):
    t = np.clip((x - edge0) / (edge1 - edge0), 0.0, 1.0)
    return (3.0 - 2.0 * t) * t**2


def displacement(points, sex):
    """Return the glTF breathe target as a displacement, never absolute XYZ.

    This is a display animation. It does not estimate pulmonary volumes or
    movement in any person. All structures see the same continuous field.
    """
    points = np.asarray(points, dtype=np.float64)
    if points.ndim != 2 or points.shape[1] != 3:
        raise ValueError("Expected an N by 3 vertex array.")
    if sex not in ("male", "female"):
        raise ValueError("Expected a model key.")
    s = 1.0 if sex == "male" else 1.62 / 1.71943
    x, y, z = (points / s).T

    # Keep distal limbs, head and pelvis fixed. Gently carry the shoulders.
    trunk = (
        smoothstep(0.94, 1.12, y)
        * (1 - smoothstep(1.405, 1.535, y))
        * (1 - smoothstep(0.14, 0.238, np.abs(x)))
    )
    chest = np.exp(-((y - 1.288) / 0.174) ** 2)
    waist = np.exp(-((y - 1.101) / 0.139) ** 2)
    forward = smoothstep(-0.068, 0.090, z)
    lateral = np.tanh(x / 0.103)
    # The central dome descends while the lower thoracic wall expands.
    dome = np.exp(
        -((y - 1.205) / 0.093) ** 2
        - (x / 0.108) ** 4
        - ((z - 0.012) / 0.076) ** 4
    )
    shoulder = np.exp(-((y - 1.39) / 0.120) ** 2)
    dx = (0.0048 * chest + 0.0012 * waist) * lateral
    dy = 0.0042 * shoulder * (0.35 + 0.65 * forward) - 0.0130 * dome
    dz = (0.0069 * chest + 0.0040 * waist) * forward - 0.0012 * chest * (1 - forward)
    return np.column_stack((dx, dy, dz)) * (trunk * s)[:, None]
