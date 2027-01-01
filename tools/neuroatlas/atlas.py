"""Load only extracted curve data, convert Blender Z-up to atlas Y-up metres."""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from items import entries

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE.parent / d) for d in ("anatomy", "nerves")]


@dataclass
class Paths:
    records: dict[str, slice]
    points: np.ndarray
    radii: np.ndarray

    def names(self):
        return np.concatenate(
            [np.repeat(name, sl.stop - sl.start) for name, sl in self.records.items()]
        )


def matrix(db, name):
    m = db[name + "@matrix"].astype(float)
    return m[:, :3][:, [0, 2, 1]] * [1, 1, -1]


def points(db, name):
    m = matrix(db, name)
    return db[name + "@markers"] @ m[:3] + m[3]


def segments(handles, radii, step=0.00245):
    runs = []
    for i in range(len(handles) - 1):
        p = np.vstack([handles[i, 1:], handles[i + 1, :2]])
        length = np.linalg.norm(np.diff(p, axis=0), axis=1).sum()
        count = max(4, int(np.ceil(length / step)))
        t = np.arange(count + (i == len(handles) - 2)) / count
        positions = (
            np.column_stack(
                [(1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t * t, t**3]
            )
            @ p
        )
        radius = (1 - t) * radii[i] + t * radii[i + 1]
        runs.append(np.column_stack([positions, radius]))
    x = np.vstack(runs)
    x = x[np.r_[True, np.linalg.norm(np.diff(x[:, :3], axis=0), axis=1) > 1.0e-5]]
    if len(x) < 2 or np.min(x[:, 3]) <= 0:
        raise ValueError("Degenerate sampled spline")
    return x


def curves(filename=HERE / "raw.npz"):
    with np.load(filename, allow_pickle=False) as db:
        records = {}
        samples = []
        total = 0
        for item in entries():
            name = item.source
            m = matrix(db, name)
            if not np.isclose(np.linalg.det(m[:3]), -1 if item.side == "left" else 1):
                raise ValueError(name + " unexpected source transform")
            bevel = float(db[name + "@bevel"])
            found = []
            for key in db.files:
                if not key.startswith(name + "#"):
                    continue
                idx = int(key.split("#")[-1])
                if item.indices is not None and idx not in item.indices:
                    continue
                raw = db[key].astype(float)
                handles = raw[:, :9].reshape(-1, 3, 3) @ m[:3] + m[3]
                part = segments(handles, raw[:, 9] * bevel)
                records[key] = slice(total, total + len(part))
                found.append(idx)
                total += len(part)
                samples.append(part)
            if not found or (item.indices is not None and tuple(found) != item.indices):
                raise ValueError(name + " missing selected spline")
    data = np.vstack(samples)
    return Paths(records, data[:, :3].copy(), data[:, 3].copy())
