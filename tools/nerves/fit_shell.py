"""Re-estimate superficial fit controls after an intentional change of training shell.

The original atlas geometry and the registration are always the starting point.
Review measured differences before adopting any new controls.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import tempfile

import numpy as np
from scipy.spatial import cKDTree
import trimesh

from audit_geometry import load
from build import HERE, ROOT, clean, load_objects, select, warp


# Groups flagged by the six axial rays on the outer suit. The hollow eye and
# mouth apertures are intentionally absent. Widths in metres tune smooth falloff.
GROUPS = {
    "male": [((3964, 3998, 4221), .017), ((4257,), .014), ((4287,), .011)],
    "female": [((3973, 4001), .011), ((4240,), .008), ((4281, 4283, 4285, 4286), .008)],
}


def calculate(shell, sex, points, ids):
    cp = shell.components()
    shell = shell.subset(cp[shell.f[:, 0]] == np.bincount(cp).argmax())
    surface = trimesh.Trimesh(shell.p, shell.f, process=False)
    tree = cKDTree(shell.p)
    fields = {}
    for group, sigma in GROUPS[sex]:
        pts = points[np.isin(ids, group)]
        adjusted = pts.copy()
        controls = []
        for _ in range(16):
            # Measure the signed offset to the nearest actual shell triangle.
            active = np.flatnonzero(tree.query(adjusted)[0] < .009)
            if not len(active):
                break
            q, distance, face = trimesh.proximity.closest_point(surface, adjusted[active])
            side = np.sign(((adjusted[active] - q) * surface.face_normals[face]).sum(axis=1))
            deficit = side * distance + .0005
            i = int(deficit.argmax())
            if deficit[i] <= .00005:
                break
            shift = -surface.face_normals[face[i]] * (deficit[i] + .00015)
            center = pts[active[i]]
            d = pts - center
            weight = np.exp(-.5 * (d * d).sum(axis=1) / sigma**2)
            adjusted += weight[:, None] * shift
            controls.append([center.tolist(), shift.tolist(), sigma])
        else:
            raise ValueError(f"{sex} {group} needs a manual review")
        peak = np.linalg.norm(adjusted - pts, axis=1).max()
        if peak > .004:
            raise ValueError("Excessive local adjustment")
        print(sex, group, len(controls), "fields, peak shift (mm)", round(peak * 1000, 4))
        fields[",".join(map(str, group))] = controls
    return fields


def main(root, output):
    source, _ = load_objects()
    parts = {n: clean(source[n], n).p for row in select() for n in row.ids}
    labels = np.concatenate([np.repeat(n, len(p)) for n, p in parts.items()])
    p = np.vstack(list(parts.values()))
    result = {}
    with tempfile.TemporaryDirectory(prefix="nerve-cover-") as temp:
        subprocess.run(["node", str(HERE / "verify.cjs"), str(root), temp], check=True)
        for sex in GROUPS:
            suit = load(Path(temp), sex, "skin")[0]
            coords = p if sex == "male" else warp(p)
            result[sex] = calculate(suit, sex, coords, labels)
    output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path, help="A new candidate controls JSON file")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    main(args.root.resolve(), args.output)
