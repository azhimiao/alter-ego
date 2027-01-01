"""Register named source bones to the released male atlas.

Small, fixed component maps are specific to the pinned anatomy GLBs. Landmark
triangles are only used for validation. Thin-plate controls come from the
regularised per-bone ICP, without snapping a nerve to a bone surface.
"""

from __future__ import annotations

# isort: split
# Bootstrap this project’s sibling geometry helpers before importing them.
from atlas import HERE, points

# isort: split
import numpy as np
from audit_geometry import load
from markers import landmarks
from registration import controls
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation
from trimesh.triangles import closest_point


def parts(key, db, dump):
    g = load(dump, "male", key)[0]
    cc = g.components()
    if key.startswith(("spine_", "ribs")):
        idx = np.argsort([-g.p[cc == i, 1].mean() for i in range(cc.max() + 1)])
    elif key == "pelvis":
        idx = [1, 0, 2]
    elif key.startswith(("lower_leg", "forearm")):
        idx = np.argsort([-g.p[cc == i, 1].max() for i in range(cc.max() + 1)])
    elif key == "foot_r":
        idx = [24, 28, 25, 19, 27, 23, 20, 21, 17, 15, 12, 8]
    elif key == "foot_l":
        idx = [0, 1, 2, 6, 3, None, 8, 4, 10, 12, 13, 15]
    elif key == "hand_r":
        idx = [12, 22, 19, 14, 20, 23, 7, 11, 3, 6, 13, 17, 21]
    else:
        idx = [0]
    assert len(idx) == len(landmarks[key])
    for name, i in zip(landmarks[key], idx, strict=True):
        if i is None:
            continue
        yield name, points(db, name), g.subset(cc[g.f[:, 0]] == i)


def nearest(points, g):
    t = g.p[g.f]
    candidates = cKDTree(t.mean(1)).query(points, k=min(14, len(t)))[1]
    q = closest_point(
        t[candidates.ravel()], np.repeat(points, candidates.shape[1], axis=0)
    ).reshape(len(points), -1, 3)
    return q[np.arange(len(q)), np.argmin(((q - points[:, None]) ** 2).sum(2), axis=1)]


def bbox(p):
    return (p.min(0) + p.max(0)) * 0.5


def icp(p, q, rot=None):
    x = p - bbox(p)
    y = q.p
    if rot is None:
        rot = np.eye(3)
    pos = bbox(y) - bbox(x @ rot)
    matrix = rot.copy()
    tree = cKDTree(y)
    for step in range(38):
        moved = x @ matrix + pos
        target = y[tree.query(moved)[1]]
        source = x[cKDTree(moved).query(y)[1]]
        a = np.vstack((x, source))
        b = np.vstack((target, y))
        ac = a.mean(0)
        bc = b.mean(0)
        u, _s, v = np.linalg.svd((a - ac).T @ (b - bc))
        r = u @ v
        assert np.linalg.det(r) > 0
        if step < 28:
            matrix = r
        else:
            reg = 0.0015
            matrix = np.linalg.solve(
                (a - ac).T @ (a - ac) + reg * np.eye(3), (a - ac).T @ (b - bc) + reg * r
            )
        pos = bc - ac @ matrix
    return x @ matrix + pos, r


def fitland(dump):
    db = np.load(HERE / "raw.npz", allow_pickle=False)
    matches = {}
    for key in landmarks:
        for name, p, g in parts(key, db, dump):
            mirror = -1 if name.endswith(".r") else 1
            r = (
                Rotation.from_rotvec([0, mirror * 0.17, 0]).as_matrix().T
                if key.startswith("foot")
                else None
            )
            q, rot = icp(p, g, r)
            if key.startswith(("ribs", "scapula")):
                ids = controls(p, 0.006)
            else:
                ids = controls(p, 0.004)
            surfaces = nearest(q[ids], g)
            if not np.all(np.isfinite(surfaces)):
                raise ValueError(name)
            assert np.linalg.det(rot) > 0
            matches[name] = np.c_[p[ids], q[ids], surfaces]
    db.close()
    return np.vstack(list(matches.values())), len(matches)
