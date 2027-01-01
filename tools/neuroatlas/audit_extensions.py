"""Audit the actual exported glTFs after decoding and applying the breathe morph."""

from __future__ import annotations

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from igl.copyleft import cgal
from scipy.spatial import cKDTree

# isort: split
# Bootstrap this project’s sibling geometry helpers before importing them.
from atlas import HERE, ROOT, curves, entries

# isort: split
from audit_geometry import load
from breath import displacement
from build import validate
from build_extensions import call
from clearance import Barrier, base
from modelio import SEXES, Geometry, combine


def topology(geometry, labels):
    i = geometry.f.astype(np.int64)
    cc = geometry.components()
    component = cc[i[:, 0]]
    a, b, c = geometry.p[i].transpose(1, 0, 2)
    volume = np.bincount(component, np.sum(a * np.cross(b, c), axis=1))
    if np.any(volume <= 0):
        raise ValueError(
            "Inverted path: " + str(np.unique(labels[volume[component] <= 0]))
        )
    pairs = cgal.remesh_self_intersections(geometry.p, i, detect_only=True)[2]
    same = component[pairs[:, 0]] == component[pairs[:, 1]]
    if same.any():
        raise ValueError(
            "Intersecting faces on a single path: "
            + str(np.unique(labels[pairs[same, 0]], return_counts=True))
        )
    # Junctions intentionally touch, as do some independent paths from the
    # source atlas. Those contacts are not tested as disjoint structures.
    return len(volume), len(pairs)


def verify_junctions(paths, p):
    gaps = []
    for suffix in ("l", "r"):

        def get(name, suffix=suffix):
            return p[paths.records[name + "." + suffix + "#0"]]

        trunk = get("Sciatic nerve")
        tibial = get("Tibial nerve")
        fibular = get("Common fibular nerve")
        plantar = get("Medial plantar nerve")
        for left, right in [(trunk, tibial), (trunk, fibular), (tibial, plantar)]:
            if left[0, 1] <= left[-1, 1]:
                raise ValueError("Unexpected source axis")
            gaps.append(np.linalg.norm(left[-1] - right[0]))
        chain = get("Sympathetic trunk")
        tree = cKDTree(chain)
        for key, sl in paths.records.items():
            if key.startswith("Sympathetic nerves." + suffix + "#"):
                gaps.append(tree.query(p[sl][0])[0])
    print("max source-junction separation (mm)", max(gaps) * 1000)
    if max(gaps) > 0.000004:
        raise ValueError("A selected source junction no longer meets")


def audit(root):
    paths = curves()
    with TemporaryDirectory(prefix="z-audit-") as folder:
        dump = Path(folder)
        call(HERE / "verify.cjs", root, dump)
        for sex in SEXES:
            with np.load(HERE / "fit.npz", allow_pickle=False) as fit:
                verify_junctions(paths, fit[sex])
            parts = {row.key: load(dump, sex, row.key) for row in entries()}
            labels = np.concatenate(
                [np.repeat(name, len(obj.f)) for name, (obj, _) in parts.items()]
            )
            for name, (obj, delta) in parts.items():
                if not np.array_equal(displacement(obj.p, sex).astype("<f4"), delta):
                    raise ValueError(name + " inconsistent relative morph")
                for dt in (0.0, 1.0):
                    validate(Geometry(obj.p + dt * delta, obj.f), name)
            for weight in (0.0, 0.5, 1.0):
                mesh = combine(
                    [Geometry(g.p + weight * d, g.f) for g, d in parts.values()]
                )
                n, contacts = topology(mesh, labels)
                if n != len(paths.records):
                    raise ValueError("Disconnected component count")
                print(
                    sex,
                    "breathe",
                    weight,
                    "paths",
                    n,
                    "other-path face contacts",
                    contacts,
                    flush=True,
                )
                bones, skin, groups = base(dump, sex, weight)
                for name, geo, sign in [("skeleton", bones, 1), ("skin", skin, -1)]:
                    pairs = cgal.intersect_other(
                        mesh.p,
                        mesh.f.astype(np.int64),
                        geo.p,
                        geo.f.astype(np.int64),
                        detect_only=True,
                    )[0]
                    if len(pairs):
                        print(
                            "intersections",
                            name,
                            np.unique(labels[pairs[:, 0]], return_counts=True),
                        )
                        if name == "skeleton":
                            print(np.unique(groups[pairs[:, 1]], return_counts=True))
                        raise ValueError("Surface crossings")
                    distance, _ = Barrier(geo, sign).query(mesh.p, True)
                    print(
                        name,
                        "0 crossings, smallest sampled gap (mm)",
                        round(float(distance.min()) * 1000, 6),
                        flush=True,
                    )
                    if np.any(distance <= 0):
                        raise ValueError(
                            "At least one vertex on the wrong side of " + name
                        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    audit(parser.parse_args().root.resolve())
