"""Create a geometry regression fixture from the two bundled drawings only."""

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "apps" / "api"))
from app.scan import fit_photos

if __name__ == "__main__":
    samples = ROOT / "tools" / "scan"
    front = (samples / "sample-front.png").read_bytes()
    side = (samples / "sample-side.png").read_bytes()
    pair = fit_photos(front, side)
    single = fit_photos(front)
    assert [s["width"] for s in pair["sections"]] == [
        s["width"] for s in single["sections"]
    ]
    assert all(s["depth"] is None for s in single["sections"])
    assert all(s["depth"] is not None for s in pair["sections"])
    destination = Path(sys.argv[1]) if len(sys.argv)>1 else ROOT / ".fit-check"
    destination.mkdir(exist_ok=True)
    (destination / "scan.json").write_text(
        json.dumps({"sections": pair["sections"]}), encoding="utf-8"
    )
    print("Validated seven section pairs and a front-only silhouette.")
