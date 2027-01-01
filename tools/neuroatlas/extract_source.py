"""Read indexed DNA records in the pinned .blend as data without opening Blender.

Only supports the exact stored 64-bit, little-endian Blender layout described by
the source hash. No scene instructions, drivers, plugins or macros are loaded.
"""

import re
import struct
import zipfile
from argparse import ArgumentParser
from collections import namedtuple
from hashlib import sha256
from pathlib import Path

import numpy as np
from items import entries
from markers import landmarks

Block = namedtuple("Block", "sdna n start size")


class File:
    def __init__(self, path):
        with path.open("rb") as fp:
            from hashlib import file_digest

            assert (
                file_digest(fp, "sha256").hexdigest()
                == "e029688545627bd0214b269e1063143abb580aad72b2c2445d6d8a9a0d9da736"
            )
        with zipfile.ZipFile(path) as z:
            raw = z.read("Z-Anatomy/Startup.blend")
        self.raw = raw
        assert (
            sha256(raw).hexdigest()
            == "9f08a17ea0115fed80b2a73ecdf0a1bc2ab2f6956f37c593ce23d513ea35afcd"
        )
        off = 12
        self.objects = {}
        self.block = blocks = {}
        while off < len(raw):
            code, size, ptr, dna, n = struct.unpack_from("<4sIQII", raw, off)
            start = off + 24
            if code == b"DNA1":
                self.parse(raw[start : start + size])
            if code == b"OB\0\0":
                self.objects[
                    raw[start + 40 : start + 106].split(b"\0")[0][2:].decode()
                ] = ptr
            if code in [b"CU\0\0", b"OB\0\0", b"ME\0\0", b"DATA"]:
                blocks[ptr] = Block(dna, n, start, size)
            off = start + size

    def parse(self, raw):
        assert raw.startswith(b"SDNANAME")

        def names(off):
            n = struct.unpack_from("<I", raw, off)[0]
            off += 4
            l = []
            for _i in range(n):
                end = raw.index(b"\0", off)
                l.append(raw[off:end].decode())
                off = end + 1
            return l, (off + 3) // 4 * 4

        fields, off = names(8)
        assert raw[off : off + 4] == b"TYPE"
        types, off = names(off + 4)
        assert raw[off : off + 4] == b"TLEN"
        off += 4
        size = struct.unpack_from(f"<{len(types)}H", raw, off)
        off = (off + 2 * len(types) + 3) // 4 * 4
        assert raw[off : off + 4] == b"STRC"
        count = struct.unpack_from("<I", raw, off + 4)[0]
        off += 8
        self.info = {}
        self.names = []
        for _i in range(count):
            idx, n = struct.unpack_from("<HH", raw, off)
            off += 4
            self.names.append(types[idx])
            row = self.info[types[idx]] = {}
            pos = 0
            for _k in range(n):
                t, f = struct.unpack_from("<HH", raw, off)
                off += 4
                label = fields[f]
                width = 8 if "*" in label else size[t]
                length = width
                for dim in re.findall(r"\[(\d+)\]", label):
                    length *= int(dim)
                row[label.split("[")[0]] = (types[t], pos, length)
                pos += length
            assert pos == size[idx], types[idx]

    def fields(self, ptr):
        block = self.block[ptr]
        return self.info[self.names[block.sdna]]

    def get(self, ptr, key, kind=None, index=0):
        b = self.block[ptr]
        row = self.fields(ptr)
        t, pos, length = row[key]
        start = b.start + pos + index * (b.size // b.n)
        if "*" in key:
            kind = "<u8"
        if not kind:
            kind = {
                "int": "<i4",
                "short": "<i2",
                "float": "<f4",
                "char": "i1",
                "ListBase": "<u8",
                "uint": "<u4",
                "uchar": "u1",
            }.get(t)
        values = np.frombuffer(
            self.raw, dtype=kind, offset=start, count=length // np.dtype(kind).itemsize
        )
        return values.tolist()[0] if len(values) == 1 else values


def mesh(f, data):
    off = f.block[data].start + f.block[data].size
    while True:
        code, size, ptr, dna, n = struct.unpack_from("<4sIQII", f.raw, off)
        if code != b"DATA":
            break
        if f.names[dna] == "MVert":
            assert (
                ptr == f.get(data, "*mvert")
                and n == f.get(data, "totvert")
                and size == n * 16
            )
            return np.frombuffer(
                f.raw, dtype="<f4", count=n * 4, offset=off + 24
            ).reshape(-1, 4)[:, :3]
        off += 24 + size
    raise ValueError()


def extract(path, out):
    source = File(path)
    data = {}
    for item in entries():
        name = item.source
        obj = source.objects[name]
        curve = source.get(obj, "*data")
        matrix = source.get(obj, "obmat").reshape(4, 4)
        assert source.get(obj, "type") == 2 and not np.any(source.get(obj, "modifiers"))
        assert np.allclose(matrix[:3, :3] @ matrix[:3, :3].T, np.eye(3), atol=1e-6)
        assert np.isclose(np.linalg.det(matrix), -1 if item.side == "left" else 1)
        if item.side == "left":
            assert curve == source.get(source.objects[name[:-1] + "r"], "*data")
        data[name + "@matrix"] = matrix
        data[name + "@bevel"] = np.float32(source.get(curve, "ext2"))
        idx = 0
        node = int(source.get(curve, "nurb")[0])
        while node:
            pts = source.get(node, "*bezt")
            assert pts and not (source.get(node, "flagu") & 1)
            count = source.get(node, "pntsu")
            if count > 1 and (not item.indices or idx in item.indices):
                points = [
                    [
                        *source.get(pts, "vec", index=i),
                        source.get(pts, "radius", index=i),
                    ]
                    for i in range(count)
                ]
                data[name + "#" + str(idx)] = np.asarray(points, dtype="<f4")
            node = source.get(node, "*next")
            idx += 1
    for group in landmarks.values():
        for name in group:
            if name == "Intermediate cuneiform bone.l":
                # One joined component in the base, without a distinct correspondence.
                continue
            obj = source.objects[name]
            assert source.get(obj, "type") == 1
            data[name + "@matrix"] = source.get(obj, "obmat").reshape(4, 4)
            data[name + "@markers"] = mesh(source, source.get(obj, "*data"))
    np.savez_compressed(out, **data)


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("Run without -O to retain pinned-source checks")
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--out", type=Path, default=Path(__file__).with_name("raw.npz"))
    args = parser.parse_args()
    extract(args.archive, args.out)
