"""Optional authoring-only download. Offline verification by default."""
from __future__ import annotations
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
from time import sleep
from urllib.parse import quote
from urllib.request import urlopen
from plan import IDS

HERE = Path(__file__).resolve().parent


def verify(folder: Path,download=False):
    spec = json.loads((HERE/"sources.json").read_text("utf-8"))
    if set(spec["objects"]) != set(IDS):
        raise ValueError("Source manifest does not match the object selection.")
    if download:
        folder.mkdir(exist_ok=True,parents=True)

    def check(code):
        props = spec["objects"][code]
        dest = folder/(code+".obj")
        if dest.exists():
            raw = dest.read_bytes()
        elif download:
            url = spec["baseUrl"] + quote(props["filename"])
            for attempt in range(4):
                try:
                    with urlopen(url,timeout=55) as response:
                        raw = response.read()
                    break
                except OSError:
                    if attempt==3:
                        raise
                    sleep(1.5**attempt)
        else:
            raise FileNotFoundError(f"Missing {dest}. See --download for optional retrieval.")
        if sha256(raw).hexdigest() != props["sha256"]:
            raise ValueError(f"Digest mismatch for {code}. Check the source file.")
        for field, expected in [
            ("Compatibility version","4.3"), ("File ID",code),
            ("Concept ID",props["fma"]), ("Representation ID",props["representation"]),
            ("English name",props["name"])
        ]:
            if f"# {field} : {expected}".encode() not in raw[:1200]:
                raise ValueError(f"Unexpected {field} in {code}")
        if not dest.exists() and download:
            dest.write_bytes(raw)

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(check,IDS))
    print("Verified",len(IDS),"source objects against SHA-256 and OBJ headers.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("folder",type=Path)
    cli.add_argument("--download", action="store_true",
                     help="Download missing objects at the pinned revision")
    args = cli.parse_args()
    verify(args.folder,args.download)

