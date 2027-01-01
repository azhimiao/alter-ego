"""Mesh data exchange. Authoring units and output units are metres."""
from __future__ import annotations
from pathlib import Path
from dataclasses import dataclass
import numpy as np
from scipy import sparse

SEXES = ("male", "female")
HEIGHT = {"male": 1.71943, "female": 1.62}


@dataclass
class Geometry:
    p: np.ndarray
    f: np.ndarray
    n: np.ndarray | None = None

    def compact(self):
        ids, ix = np.unique(self.f, return_inverse=True)
        return Geometry(
            self.p[ids], ix.reshape((-1, 3)).astype(np.int32),
            self.n[ids] if self.n is not None else None
        )

    def weld(self, places=6):
        _, ids, index = np.unique(
            np.round(self.p, places), axis=0,
            return_index=True, return_inverse=True
        )
        f = index[self.f].astype(np.int32)
        valid = (np.diff(np.sort(f, axis=1), axis=1) != 0).all(axis=1)
        return Geometry(self.p[ids], f[valid]).compact()

    def subset(self, faces):
        return Geometry(self.p, self.f[faces], self.n).compact()

    def components(self):
        a, b, c = self.f.T
        i, j = np.r_[a, b, c], np.r_[b, c, a]
        adj = sparse.csr_matrix((np.ones(len(i)), (i, j)), shape=(len(self.p),)*2)
        return sparse.csgraph.connected_components(adj, directed=False)[1]

    def interpolate(self, iterations=1, rate=.36):
        a, b, c = self.f.T
        i, j = np.r_[a, b, c], np.r_[b, c, a]
        adj = sparse.csr_matrix((np.ones(len(i)), (i, j)), shape=(len(self.p),)*2)
        adj = adj + adj.T
        mat = sparse.diags(1 / np.maximum(np.asarray(adj.sum(axis=1)).ravel(), 1)) @ adj
        for i in range(iterations):
            self.p += rate * (mat @ self.p - self.p)
        self.n = None
        return self

    def simplify(self, cap):
        import fast_simplification
        if len(self.f) <= cap:
            return self
        p, f = fast_simplification.simplify(
            np.ascontiguousarray(self.p,dtype="f8"),
            np.ascontiguousarray(self.f,dtype="i4"), target_count=int(cap), agg=6
        )
        return Geometry(p, f).compact()

    def normal(self):
        if self.n is not None:
            n = self.n
        else:
            n = np.zeros_like(self.p, dtype="f8")
            a, b, c = self.p[self.f].transpose(1, 0, 2)
            areas = np.cross(b - a, c - a)
            for idx in self.f.T:
                np.add.at(n, idx, areas)
        mag = np.linalg.norm(n, axis=1)
        n = n.copy()
        n[mag < 1e-15] = (0., 1., 0.)
        return n / np.linalg.norm(n, axis=1)[:, None]

    def signed_volume(self):
        a, b, c = self.p[self.f].transpose(1, 0, 2)
        return (a * np.cross(b, c)).sum() / 6

    def write(self, path: Path | str, morph: np.ndarray | None = None):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("wb") as fp:
            np.array([len(self.p), len(self.f)], dtype="<u4").tofile(fp)
            self.p.astype("<f4").tofile(fp)
            self.normal().astype("<f4").tofile(fp)
            self.f.astype("<u4").tofile(fp)
            if morph is not None:
                np.asarray(morph, dtype="<f4").tofile(fp)


def read(path):
    with Path(path).open("rb") as fp:
        n, m = np.fromfile(fp, dtype="<u4", count=2)
        p = np.fromfile(fp, dtype="<f4", count=3*n).reshape((-1, 3)).astype(float)
        normals = np.fromfile(fp, dtype="<f4", count=3*n).reshape((-1, 3)).astype(float)
        f = np.fromfile(fp, dtype="<u4", count=3*m).reshape((-1, 3)).astype(np.int32)
    return Geometry(p, f, normals)


def read_bp(path):
    with Path(path).open(encoding="utf-8") as fp:
        data = fp.readlines()
    p = np.fromstring(
        " ".join(line[2:] for line in data if line.startswith("v ")), sep=" "
    ).reshape(-1, 3)
    faces = np.array([
        [int(k.split("/")[0]) - 1 for k in line.split()[1:]]
        for line in data if line.startswith("f ")
    ], dtype="i4")
    # FJ2810 bounds in BodyParts3D millimetres. Use the same root as the GLBs.
    p = (p[:, [0, 2, 1]] * [1, 1, -1] + [0.647, 78.1112, -100.7677]) * 0.001
    assert len(faces.shape) == 2 and faces.shape[1] == 3
    assert 0 <= faces.min() <= faces.max() < len(p)
    return Geometry(p, faces).weld()


def combine(geometries):
    start, faces, points = 0, [], []
    for geo in geometries:
        points.append(geo.p)
        faces.append(geo.f + start)
        start += len(geo.p)
    return Geometry(np.vstack(points), np.vstack(faces))

