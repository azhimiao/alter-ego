from modelio import Geometry
import numpy as np
from pathlib import Path
import subprocess
import struct
import atexit


def decimate(geom,cap):
    if len(geom.f)<=cap: return geom
    global proc
    if proc is None:
        proc = subprocess.Popen(["node",str(Path(__file__).with_name("simplify.cjs"))],
                                stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    proc.stdin.write(struct.pack("<III",len(geom.p),len(geom.f),int(cap)))
    proc.stdin.write(np.ascontiguousarray(geom.p,dtype="<f4").tobytes())
    proc.stdin.write(np.ascontiguousarray(geom.f,dtype="<u4").tobytes())
    proc.stdin.flush()
    n,error=struct.unpack("<If",proc.stdout.read(8))
    faces=np.frombuffer(proc.stdout.read(n*12),dtype="<u4").reshape((-1,3))
    return Geometry(geom.p,faces).compact()

proc=None
@atexit.register
def close():
    if proc is not None and proc.poll() is None:
        proc.communicate(bytes(12),timeout=10)

