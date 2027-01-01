"""Optional reconstruction of the female registration parameters.

Inputs are paired, decoded open-anatomy-3d 0.1.0 meshes, before editing.
No vertex ordering is assumed identical between the two model files.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from scipy.interpolate import RBFInterpolator
from scipy.sparse import coo_array
from scipy.spatial import cKDTree

from build import load_objects
from modelio import read


def correspondences(a, b, count):
    """Keep only unique, common three-ring neighbourhood signatures."""
    faces = np.concatenate((a, b + count))
    edges = faces[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2)
    graph = coo_array(
        (np.ones(len(edges), np.uint8), (edges[:, 0], edges[:, 1])),
        shape=(count * 2,) * 2
    ).tocsr()
    graph = (graph + graph.T).astype(bool).astype("uint64")
    colour = np.diff(graph.indptr).astype("uint64")
    for _ in range(3):
        code = colour * np.uint64(0x9E3779B97F4A7C15)
        code ^= code >> 27
        code *= np.uint64(0xBECF4EA06BA61F9F)
        colour = graph @ code + code * np.uint64(0x94D049BB133111EB)

    def unique(values):
        value, idx, sizes = np.unique(values, return_index=True, return_counts=True)
        return value[sizes == 1], idx[sizes == 1]

    ac, ia = unique(colour[:count])
    bc, ib = unique(colour[count:])
    _, ma, mb = np.intersect1d(ac, bc, assume_unique=True, return_indices=True)
    return ia[ma], ib[mb]


def fit_samples(raw):
    for f in sorted((raw / "male").glob("*.bin")):
        g = raw / "female" / f.name
        if not g.exists() or f.stem == "skin":
            continue
        a, b = read(f), read(g)
        if len(a.p) != len(b.p) or len(a.f) != len(b.f):
            continue
        ia, ib = correspondences(a.f, b.f, len(a.p))
        if len(ia):
            yield f.stem, a.p[ia], b.p[ib]


def near(points, query, limit):
    return np.isfinite(cKDTree(points).query(query, distance_upper_bound=limit)[0])


def grid_subset(pts, spacing):
    grid = np.rint(pts / spacing).astype(np.int32)
    bucket = grid[:, 0] + grid[:, 1] * 4096 + grid[:, 2] * 16777216
    # Closest measured vertex to each occupied cell centre, with no averaging.
    order = np.argsort(((grid - pts / spacing) ** 2).sum(axis=1))
    return order[np.unique(bucket[order], return_index=True)[1]]


def landmarks(raw, targets):
    data = list(fit_samples(raw))
    male = np.concatenate([a for _, a, _ in data])
    female = np.concatenate([b for _, _, b in data])
    keys = np.concatenate([np.repeat(k, len(a)) for k, a, _ in data])
    high = male[:, 1] > .70
    m, f, keys = male[high], female[high], keys[high]
    # Reject large local displacement disagreements before subsampling.
    neighbors = cKDTree(m).query(m, k=12)[1]
    delta = f - m
    error = np.linalg.norm(delta - np.median(delta[neighbors], axis=1), axis=1)
    valid = error < .007
    m, f, keys = m[valid], f[valid], keys[valid]
    within = near(targets, m, .032)
    m, f, keys = m[within], f[within], keys[within]
    local = near(targets, m, .028)
    selected = np.where(local)[0][grid_subset(m[local], .020)]
    return m, f, keys, selected


def regularise(pts, jacobian, sigma=.014, goal=.18, max_steps=300):
    """Improve local orientation with smooth gradient corrections.

    This is a display safeguard at sampled atlas vertices. It does not prove
    that the field is injective everywhere between them.
    """
    def worst_stretch(matrix):
        values = np.linalg.svd(matrix, compute_uv=False)
        return values[:, -1] * np.sign(np.linalg.det(matrix))

    tree = cKDTree(pts)
    score = worst_stretch(jacobian)
    correction = np.zeros_like(pts)
    centers, gradients = [], []
    for _ in range(max_steps):
        i = score.argmin()
        if score[i] >= goal:
            break
        u, vals, v = np.linalg.svd(jacobian[i])
        if np.linalg.det(u @ v) < 0:
            u[:, -1] *= -1
            vals[-1] *= -1
        change = (u * (np.maximum(vals, goal + .065) - vals)) @ v
        center = pts[i]
        idx = np.asarray(tree.query_ball_point(center, sigma * 5))
        d = pts[idx] - center
        weight = np.exp(-(d * d).sum(1) / 2 / sigma**2)
        shift = d @ change
        correction[idx] += weight[:, None] * shift
        jacobian[idx] += weight[:, None, None] * (
            change - np.einsum("ij,il->ijl", d, shift) / sigma**2
        )
        centers.append(center)
        gradients.append(change)
        score[idx] = worst_stretch(jacobian[idx])
    if score.min() < goal:
        raise ValueError("Insufficiently regular local fit. Review the reference inputs.")
    return np.asarray(centers), np.asarray(gradients), correction


def calibrate(raw, out):
    objects, _ = load_objects()
    points = np.concatenate([objects[k].p for k in sorted(objects)])
    m, f, names, selected = landmarks(raw, points)
    smoothing = .0001
    model = RBFInterpolator(m[selected], f[selected], kernel="thin_plate_spline",
                            smoothing=smoothing)
    mapped = model(points)
    jacobian = np.stack([(model(points + d) - mapped) / .00001
                         for d in np.eye(3) * .00001], axis=1)
    print("controls", len(selected), "nonpositive before correction",
          int(np.sum(np.linalg.det(jacobian) <= 0)))
    centers, gradients, delta = regularise(points, jacobian)
    print("correction count", len(centers), "max adjustment (mm)",
          np.linalg.norm(delta, axis=1).max() * 1000, "min sampled determinant",
          np.linalg.det(jacobian).min())

    # Samples kept out of the spline. The comparison is against atlas vertices only.
    tests = {
        "all": near(points, m, .008),
        "spine": near(objects[4426].p, m, .018)
                 & np.isin(names, ["spine_cervical", "spine_thoracic", "spine_lumbar",
                                   "spinal_cord", "brainstem"]),
    }
    for tag, mask in tests.items():
        mask[selected] = False
        test_pts = m[mask]
        predicted = model(test_pts)
        if tag == "all":
            for center, gradient in zip(centers, gradients):
                delta_xyz = test_pts - center
                r2 = (delta_xyz ** 2).sum(axis=1) / .014**2
                active = r2 < 25
                predicted[active] += (np.exp(-.5 * r2[active, None])
                                      * (delta_xyz[active] @ gradient))
        residual = np.linalg.norm(predicted - f[mask], axis=1) * 1000
        print(tag, len(residual), "comparison points, p50 / p95 / max mm",
              np.percentile(residual, [50, 95, 100]).round(5))
    out.mkdir(parents=True, exist_ok=True)
    np.savez(out / "warp.npz", control_m=m[selected], control_f=f[selected], smoothing=smoothing)
    np.savez(out / "correction.npz", centers=centers, gradients=gradients, sigma=.014)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("raw", type=Path, help="Folder containing male/*.bin and female/*.bin")
    parser.add_argument("out", type=Path, help="Separate calibration output for comparison")
    args = parser.parse_args()
    calibrate(args.raw, args.out)
