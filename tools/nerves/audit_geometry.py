"""Check the shipped, decoded GLBs together, without rendering a scene."""

from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import tempfile

import numpy as np
from scipy.spatial import cKDTree

from build import ROOT, HERE, select, validate
from modelio import Geometry
from breath import displacement


def load(directory, sex, key):
    with (directory / f"{sex}-{key}.bin").open("rb") as fp:
        n, m = np.fromfile(fp, "<u4", 2)
        p, delta = np.fromfile(fp, "<f4", 6 * n).reshape(2, n, 3).astype(float)
        faces = np.fromfile(fp, "<u4", 3 * m).reshape(m, 3).astype(np.int32)
    return Geometry(p, faces), delta


def axis_hits(points, tris, axis, pitch=.010):
    """Positive and negative ray hit counts on a binned triangle projection."""
    order = [(axis + 1) % 3, (axis + 2) % 3, axis]
    p = points[:, order]
    t = tris[:, :, order]
    lo = np.floor(np.min(t[:, :, :2], axis=1) / pitch).astype(int)
    hi = np.floor(np.max(t[:, :, :2], axis=1) / pitch).astype(int)
    bins = {}
    for i, ((x0, y0), (x1, y1)) in enumerate(zip(lo, hi)):
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                bins.setdefault(x * 4096 + y, []).append(i)
    xy = np.floor(p[:, :2] / pitch).astype(int)
    key = xy[:, 0] * 4096 + xy[:, 1]
    order = np.argsort(key)
    hits = np.zeros((len(p), 2), dtype=np.int32)
    for group in np.split(order, np.flatnonzero(np.diff(key[order])) + 1):
        ids = bins.get(key[group[0]])
        if not ids:
            continue
        origin = t[ids, 0]
        u, v = t[ids, 1] - origin, t[ids, 2] - origin
        den = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
        den[np.abs(den) < 1.e-14] = np.nan
        for start in range(0, len(group), 512):
            idx = group[start:start + 512]
            dx = p[idx, 0, None] - origin[:, 0]
            dy = p[idx, 1, None] - origin[:, 1]
            a = (dx * v[:, 1] - dy * v[:, 0]) / den
            b = (dy * u[:, 0] - dx * u[:, 1]) / den
            z = origin[:, 2] + a * u[:, 2] + b * v[:, 2]
            inside = (a >= 0) & (b >= 0) & (a + b < 1)
            hits[idx, 0] = np.sum(inside & (z > p[idx, 2, None]), axis=1)
            hits[idx, 1] = np.sum(inside, axis=1) - hits[idx, 0]
    return hits


def check_shell(directory, sex, parts, weight):
    skin, motion = load(directory, sex, "skin")
    skin.p += weight * motion
    # Decorative lens inserts on the training mask are separate components.
    components = skin.components()
    skin = skin.subset(components[skin.f[:, 0]] == np.bincount(components).argmax())
    points = np.vstack([g.p + weight * d for g, d in parts.values()])
    labels = np.concatenate([np.repeat(key, len(g.p)) for key, (g, _) in parts.items()])
    tri = skin.p[skin.f]
    hits = np.column_stack([axis_hits(points, tri, a) for a in range(3)])
    even = ((hits % 2 == 0).sum(axis=1) >= 4)
    exposed = even & np.any(hits == 0, axis=1)
    print(sex, "morph", weight, "even parity", even.sum(),
          "visible on one or more axes", exposed.sum())
    if exposed.any():
        print("Review aperture candidates:", dict(zip(*np.unique(labels[exposed],
                                                                 return_counts=True))))
    # The mask has eyes and a mouth. Report all aperture candidates without
    # treating an opening as a cutaneous crossing. Flag all other sites.
    facial = np.array([k.split("_nerve_")[0] in ("lingual", "glossopharyngeal", "maxillary")
                       for k in labels])
    aperture = facial & (np.abs(points[:, 0]) <= .036) & (points[:, 2] > .012)
    if np.any(exposed & ~aperture):
        raise ValueError("Review exposed geometry outside the mask openings")


def compare(parts, targets):
    for left, right in [
        ("vagus_nerve_l", "brainstem"), ("vagus_nerve_r", "brainstem"),
        ("phrenic_nerve_l", "diaphragm"), ("recurrent_laryngeal_nerve_l", "vagus_nerve_l"),
        ("recurrent_laryngeal_nerve_r", "vagus_nerve_r"),
        ("accessory_nerve_l", "trapezius_l"), ("accessory_nerve_r", "trapezius_r"),
    ] + [(f"cervical_nerve_{n}_l", "spinal_cord") for n in range(1, 9)]:
        a, b = parts[left][0], (targets | parts)[right][0]
        distance = float(cKDTree(a.p).query(b.p)[0].min() * 1000)
        print("  nearest vertices (mm)", left, right, round(distance, 3))


def audit(root):
    with tempfile.TemporaryDirectory(prefix="nerve-check-") as temp:
        subprocess.run(["node", str(HERE / "verify.cjs"), str(root), temp], check=True)
        directory = Path(temp)
        for sex in ("male", "female"):
            parts = {row.key: load(directory, sex, row.key) for row in select()}
            targets = {key: load(directory, sex, key) for key in
                       ("spinal_cord", "brainstem", "trapezius_l", "trapezius_r", "diaphragm")}
            for key, (geo, delta) in parts.items():
                validate(geo, key)
                validate(Geometry(geo.p + delta, geo.f), key)
                if not np.allclose(displacement(geo.p, sex), delta, atol=1e-8, rtol=0):
                    raise ValueError("Inconsistent breathing target on " + key)
            compare(parts, targets)
            for morph in (0., 1.):
                check_shell(directory, sex, parts, morph)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=ROOT)
    audit(parser.parse_args().root.resolve())
