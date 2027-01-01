"""Signed clearance to the decoded body. libigl is a build-time tool only."""

from __future__ import annotations

import json

# isort: split
# Bootstrap this project’s sibling geometry helpers before importing them.
from atlas import ROOT

# isort: split
import igl
import numpy as np
from audit_geometry import load
from modelio import combine
from scipy.ndimage import gaussian_filter1d
from scipy.optimize import minimize
from scipy.sparse import coo_matrix, eye, vstack
from scipy.spatial import cKDTree
from scipy.spatial.distance import cdist


def base(dump, sex, dt=0):
    d = ROOT / "packages/shared-schema"
    bones = [
        e["key"]
        for e in json.loads((d / "anatomy.json").read_text(encoding="utf-8-sig"))
        if e["system"] == "skeleton"
    ]
    obs = []
    for name in bones + ["skin"]:
        g, q = load(dump, sex, name)
        g.p += dt * q
        if name == "skin":
            cc = g.components()
            g = g.subset(cc[g.f[:, 0]] == np.bincount(cc).argmax())
            skin = g
        else:
            obs.append(g)
    return (
        combine(obs),
        skin,
        np.concatenate(
            [np.repeat(k, len(g.f)) for k, g in zip(bones, obs, strict=True)]
        ),
    )


def unit(x):
    return x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12)


class Barrier:
    def __init__(self, g, sign):
        self.sign = sign
        self.v = g.p
        self.f = g.f.astype(np.int64)
        self.tree = igl.AABB()
        self.tree.init(self.v, self.f)

        self.bvh = igl.FastWindingNumberBVH()
        self.bvh.init(self.v, self.f)

    def query(self, p, wind=False):
        d, _i, q = self.tree.squared_distance(self.v, self.f, p)
        keep = np.ones(len(d), bool) if wind else d < 0.009**2
        score = np.repeat(float(self.sign), len(p))
        w = self.bvh.winding_number(p[keep])
        score[keep] = np.where(abs(w) > 0.5, -1.0, 1.0)
        d = np.linalg.norm(p - q, axis=1)
        n = unit(p - q) * score[:, None]
        return d * score * self.sign, n * self.sign


def check(q, bone, skin, r, wind=False):
    d1, n1 = bone.query(q, wind)
    d2, n2 = skin.query(q, wind)
    return np.minimum(d1, d2) - r, np.where((d1 < d2)[:, None], n1, n2)


def position(x, rad, sex, bone, names):
    """Choose a continuous low-displacement corridor at the rib heads.

    At each source sample, compare the original position with lateral and
    anterior candidates on the same horizontal plane. Penalise large shifts
    and abrupt changes. This is an initialisation for the joint solve, not
    an additional nerve or a reconstructed anatomical connection.
    """
    out = x.copy()
    for side in ["l", "r"]:
        ii = np.flatnonzero(names == "Sympathetic trunk." + side + "#0")
        q = x[ii]
        step = 0.00048
        dx, dz = np.mgrid[-3:15, -3:15].reshape(2, -1)
        moves = np.c_[dx * (1 if side == "l" else -1), np.zeros_like(dx), dz] * step
        moves = moves[np.linalg.norm(moves, axis=1) < 0.0065]
        cand = q[:, None, :] + moves
        d, _n = bone.query(cand.reshape(-1, 3))
        dist = d.reshape(len(ii), -1) - rad[ii, None]
        cost = (
            np.maximum(0.00048 - dist, 0) ** 2 * 8500.0
            + np.linalg.norm(moves, axis=1) ** 2
        )
        cost *= 1.0e6
        gap = cdist(moves, moves, "sqeuclidean") * 1.0e6
        score = cost[0]
        trace = []
        ds = np.linalg.norm(np.diff(q, axis=0), axis=1)
        for i, row in enumerate(cost[1:]):
            value = score[:, None] + gap * (0.006 / max(ds[i], 0.00050)) ** 2
            trace.append(value.argmin(0))
            score = value.min(0) + row
        j = score.argmin()
        order = [j]
        for row in trace[::-1]:
            j = row[j]
            order.append(j)
        u = moves[order[::-1]]
        z = gaussian_filter1d(u, 1.8, axis=0)
        y = q + z
        d, _ = bone.query(y, True)
        d -= rad[ii]
        print(
            "dynamic",
            sex,
            side,
            round(np.linalg.norm(z, axis=1).max() * 1e3, 2),
            round(d.min() * 1000, 2),
            np.sum(d < 0),
            np.sum(d < 0.0001),
            flush=True,
        )
        out[ii] = y
        # Every retained sympathetic branch starts on the author's trunk.
        # Carry it with that point and taper the correction down its own spline.
        tree = cKDTree(q)
        for key in np.unique(
            names[np.char.startswith(names, "Sympathetic nerves." + side + "#")]
        ):
            k = names == key
            curve = x[k]
            distance, index = tree.query(curve[0])
            if distance > 0.000003:
                raise ValueError(key + " source junction mismatch")
            arc = np.r_[0, np.cumsum(np.linalg.norm(np.diff(curve, axis=0), axis=1))]
            out[k] += np.exp(-0.5 * (arc[:, None] / 0.007) ** 2) * z[index]
        # The plantar path belongs below the tarsal surface. Initialise the
        # local optimiser towards the sole, avoiding the upper side of a bone.
        k = names == ("Medial plantar nerve." + side + "#0")
        if np.any(k):
            curve = x[k]
            down = np.arange(0, 0.005, 0.000125)
            stations = curve[:, None, :] - down[None, :, None] * [0, 1, 0]
            distance, _ = bone.query(stations.reshape(-1, 3))
            gap = distance.reshape(len(curve), -1) - rad[k, None]
            if np.any(gap.max(axis=1) < 0.00025):
                raise ValueError("Plantar path outside the selected corridor")
            needed = down[np.argmax(gap > 0.00025, axis=1)]
            if np.any(needed):
                arc = np.r_[
                    0, np.cumsum(np.linalg.norm(np.diff(curve, axis=0), axis=1))
                ]
                correction = np.max(
                    needed[None, :] - 0.28 * np.abs(arc[None, :] - arc[:, None]), axis=1
                )
                correction[0] = 0.0
                out[k, 1] -= correction
    return out


# Constrained visual fit. Exact coincident points share their displacement.
# Penalise magnitude, first and second differences. Check interpolated stations
# too, since sampling only the rings can miss a narrow ridge on a rib or foot.
def optimize(source, radii, names, dump, sex):
    g, skin, labels = base(dump, sex)
    # Split potentially overlapping parts near the curves into separate obstacles
    b = Barrier(g, 1)
    s = Barrier(skin, -1)
    x = position(source, radii, sex, b, names)
    mask = check(x, b, s, radii, True)[0] < 0.004
    active = np.flatnonzero(mask)
    reach = 0.0057
    from scipy.sparse.csgraph import connected_components

    # Near-coincident original spline junctions differ by round-off in the
    # independently stored Blender transforms. Share their clearance updates.
    links = cKDTree(x).query_pairs(0.000003, output_type="ndarray")
    graph = coo_matrix((np.ones(len(links)), links.T), shape=(len(x),) * 2).tocsr()
    _, inv = connected_components(graph, directed=False)
    ix = np.unique(inv, return_index=True)[1]
    p = x[ix]
    r = np.zeros(len(p))
    np.maximum.at(r, inv, radii)
    us = np.flatnonzero(cKDTree(x[active]).query(p)[0] < 0.021)
    index = np.full(len(p), -1)
    index[us] = np.arange(len(us))
    lookup = index[inv]
    step = np.diff(x, axis=0)
    ds = np.linalg.norm(step, axis=1)
    edges = np.flatnonzero((names[:-1] == names[1:]) & (ds > 0.00001))
    w = 0.006 / np.maximum(ds[edges], 0.0005)
    fd = coo_matrix(
        (
            np.r_[-w, w],
            (np.tile(np.arange(len(edges)), 2), np.r_[inv[edges], inv[edges + 1]]),
        ),
        shape=(len(edges), len(p)),
    ).tocsr()
    ee = np.flatnonzero(np.diff(edges) == 1)
    bend = fd[ee] - fd[ee + 1]
    smooth = fd.T @ fd + 4.0 * (bend.T @ bend)
    smooth = smooth.tocsr()[us][:, us]
    blockers = []
    keep = (lookup[edges] >= 0) & (lookup[edges + 1] >= 0) & (ds[edges] > 0.00065)
    inside = edges[keep]
    lerp = []
    for t in [0.33, 0.67]:
        interp = coo_matrix(
            (
                np.repeat([1 - t, t], len(inside)),
                (
                    np.tile(np.arange(len(inside)), 2),
                    np.r_[lookup[inside], lookup[inside + 1]],
                ),
            ),
            shape=(len(inside), len(us)),
        )
        lerp.append(interp)
    A = vstack([eye(len(us)), *lerp], format="csr")
    q = A @ p[us]
    rad = A @ r[us]

    def add(mesh, sign):
        lo = mesh.p.min(0) - reach
        hi = mesh.p.max(0) + reach
        idx = np.flatnonzero(
            ((q >= lo - rad[:, None]) & (q <= hi + rad[:, None])).all(axis=1)
        )
        if not len(idx):
            return
        bb = Barrier(mesh, sign)
        d, _ = bb.query(q[idx], True)
        ii = idx[d < reach + rad[idx]]
        if len(ii):
            blockers.append((bb, ii))

    add(skin, -1)
    for key in np.unique(labels):
        h = load(dump, sex, key)[0]
        if key.startswith(
            ("foot", "spine", "ribs", "intervertebral", "hand", "forearm", "lower_leg")
        ):
            cc = h.components()
            for j in range(cc.max() + 1):
                add(h.subset(cc[h.f[:, 0]] == j), 1)
        else:
            add(h, 1)
    print("obs", len(blockers), sum(len(t) for _, t in blockers), len(us), flush=True)
    margin = 0.00023

    def fg(z, weight):
        shift = z.reshape(-1, 3)
        pos = q + A @ shift
        gh = np.zeros_like(q)
        grad = shift + smooth @ shift
        loss = (grad * shift).sum()
        for bb, ii in blockers:
            d, n = bb.query(pos[ii])
            d = np.minimum(d - rad[ii] - margin, 0)
            gh[ii] += n * (weight * d[:, None])
            loss += weight * d @ d
        return 0.5 * loss, (grad + A.T @ gh).ravel()

    z = np.zeros((len(us), 3))
    for weight, nit in [(65, 65), (700, 80), (6000, 90)]:
        res = minimize(
            fg,
            z.ravel(),
            args=(weight,),
            jac=True,
            method="L-BFGS-B",
            options={"maxiter": nit, "ftol": 1e-14, "gtol": 1e-8},
        )
        z = res.x.reshape(-1, 3)
        print(
            sex,
            weight,
            res.fun,
            round(np.linalg.norm(z, axis=1).max() * 1e3, 2),
            res.nit,
            flush=True,
        )
    delta = np.zeros_like(p)
    delta[us] = z
    y = x + delta[inv]
    d, _n = check(y, b, s, radii, True)
    mag = np.linalg.norm(y - source, axis=1)
    for key in np.unique(names[(d < 0.00008) | (mag > 0.0038)]):
        k = names == key
        print(
            key,
            round(d[k].min() * 1e3, 3),
            round(mag[k].max() * 1e3, 3),
            int((d[k] < 0.00008).sum()),
        )
    if not np.isfinite(y).all() or np.min(d) < 0.0001 or np.max(mag) > 0.0065:
        raise ValueError(
            "Check signed distances and high-displacement paths before exporting"
        )
    return y, d
