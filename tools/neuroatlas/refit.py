"""Optional reconstruction of the committed centre-line registration.

No runtime downloads. Keep the precomputed paired landmarks or extract them
again from the two original decoded open-anatomy-3d models using --raw.
"""

from __future__ import annotations

import json
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from scipy.interpolate import RBFInterpolator
from scipy.spatial import cKDTree

# isort: split
# Bootstrap this project’s sibling geometry helpers before importing them.
from atlas import HERE, ROOT, curves

# isort: split
from build_extensions import call
from calibrate import regularise
from clearance import optimize
from landmark_fit import fitland
from registration import controls, evaluate, pairs


def extract_pairs(paths, raw, filename):
    src, dst = pairs(raw)
    mask = cKDTree(paths.points).query(src)[0] < 0.105
    if mask.sum() < 100000:
        raise ValueError("Not enough paired template landmarks")
    np.savez_compressed(filename, source=src[mask], target=dst[mask])


def percentile(x):
    return np.percentile(x, [50, 95, 100]).round(5).tolist()


def interpolate(src, dst, q, limit, smooth):
    dist = cKDTree(q).query(src)[0]
    support = np.flatnonzero(dist < limit)
    idx = support[controls(src[support], 0.020)]
    model = RBFInterpolator(
        src[idx], dst[idx], kernel="thin_plate_spline", smoothing=smooth
    )
    val, j = evaluate(model, q)
    sigma = 0.006
    centers, grad, delta = regularise(q, j, sigma=sigma, goal=0.115, max_steps=3000)
    val += delta
    keep = dist < 0.012
    keep[idx] = False
    test = np.flatnonzero(keep)[::3]
    predicted = model(src[test])
    for x, g in zip(centers, grad, strict=True):
        dx = src[test] - x
        r2 = (dx**2).sum(axis=1) / sigma**2
        mask = r2 < 25
        predicted[mask] += np.exp(-r2[mask, None] / 2) * (dx[mask] @ g)
    err = np.linalg.norm(predicted - dst[test], axis=1)
    det = np.linalg.det(j)
    if det.min() <= 0 or not np.isfinite(val).all():
        raise ValueError("Singular or inverted sampled deformation")
    stats = {
        "controls": len(idx),
        "heldOut": len(test),
        "heldOutMm": percentile(err * 1.0e3),
        "sampledDeterminantMinMax": [float(det.min()), float(det.max())],
        "regularisingFields": len(centers),
        "regularisingMm": percentile(np.linalg.norm(delta, axis=1) * 1.0e3),
    }
    return val, stats


def register(paths, marks, n):
    sf = marks
    male, tm = interpolate(sf[:, :3], sf[:, 3:6], paths.points, 0.067, 0.00012)
    tm["sourceBones"] = int(n)
    tm["surfaceResidualMm"] = percentile(
        np.linalg.norm(sf[:, 3:6] - sf[:, 6:], axis=1) * 1.0e3
    )
    with np.load(HERE / "template-pairs.npz", allow_pickle=False) as db:
        female, tf = interpolate(db["source"], db["target"], male, 0.040, 0.000075)
    return {"male": male, "female": female}, {"male": tm, "female": tf}


def author(paths, dump, mapped, meta, out):
    data = {
        "paths": np.array(list(paths.records)),
        "source": paths.points,
        "radii": paths.radii,
    }
    for sex, raw in mapped.items():
        final, d = optimize(raw, paths.radii, paths.names(), dump, sex)
        data[sex] = final
        data[sex + "Initial"] = raw
        shift = np.linalg.norm(final - raw, axis=1) * 1000
        meta[sex]["clearanceAdjustMm"] = percentile(shift)
        meta[sex]["minRadialGapMm"] = float(d.min() * 1000)
        maxima = {}
        for key, sl in paths.records.items():
            name = key.split("#")[0]
            maxima[name] = max(maxima.get(name, 0), round(float(shift[sl].max()), 5))
        meta[sex]["maxAdjustmentBySourceMm"] = maxima
    np.savez_compressed(out / "fit.npz", **data)
    (out / "fit.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf8",
        newline="\n",
    )


def run(raw, out):
    out.mkdir(exist_ok=True, parents=True)
    paths = curves()
    if raw is not None:
        extract_pairs(paths, raw, HERE / "template-pairs.npz")
    hashes = json.loads((HERE / "sources.json").read_text(encoding="utf-8"))["models"]
    for sex, digest in hashes.items():
        filename = ROOT / "apps/web/public/models" / f"anatomy-{sex}.glb"
        if sha256(filename.read_bytes()).hexdigest() != digest:
            raise ValueError(str(filename) + " changed, re-check landmark indices")
    with TemporaryDirectory(prefix="z-fit-") as folder:
        dump = Path(folder)
        call(HERE / "verify.cjs", ROOT, dump, "--body")
        mapped, meta = register(paths, *fitland(dump))
        print(meta, flush=True)
        author(paths, dump, mapped, meta, out)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument(
        "--raw",
        type=Path,
        help="Regenerate paired landmarks from decoded original models",
    )
    parser.add_argument("--out", type=Path, default=HERE)
    args = parser.parse_args()
    run(args.raw, args.out)
