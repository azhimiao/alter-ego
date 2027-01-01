"""Build a single closed training shell with an integrated coverall.

Voxel reconstruction collapses the source's nested skin layers. The envelopes
below are design surfaces, not anatomical measurements or segmentations.
"""
from __future__ import annotations
import numpy as np
from scipy import ndimage
from skimage.measure import marching_cubes

from breath import smoothstep
from modelio import Geometry, HEIGHT


def rasterize(mesh, origin, pitch, shape):
    """Conservative surface cover with each triangle's strongest projection."""
    surface = np.zeros(shape, dtype=bool)
    for i in range(0, len(mesh.f), 15000):
        tris = (mesh.p[mesh.f[i:i + 15000]] - origin) / pitch
        u, v = tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]
        direction = np.argmax(np.abs(np.cross(u, v)), axis=1)
        for axis in range(3):
            dim = [(axis+1) % 3, (axis+2) % 3, axis]
            t = tris[direction == axis][:, :, dim]
            if not len(t):
                continue
            lo = np.ceil(t[:, :, :2].min(axis=1)).astype(np.int32)
            hi = np.floor(t[:, :, :2].max(axis=1)).astype(np.int32)
            sizes = hi - lo + 1
            counts = sizes[:, 0] * sizes[:, 1]
            idx = np.repeat(np.arange(len(t)), counts)
            local = np.arange(len(idx)) - (counts.cumsum()-counts)[idx]
            a, b, c = t[:, 0][idx], t[:, 1][idx], t[:, 2][idx]
            u, v = b-a, c-a
            x = lo[idx, 0] + local % sizes[idx, 0]
            y = lo[idx, 1] + local // sizes[idx, 0]
            dx, dy = x - a[:, 0], y - a[:, 1]
            det = u[:, 0] * v[:, 1] - v[:, 0] * u[:, 1]
            det[np.abs(det) < 1e-12] = np.nan
            s = (dx * v[:, 1] - dy * v[:, 0]) / det
            r = (dy * u[:, 0] - dx * u[:, 1]) / det
            valid = (s >= -1e-6) & (r >= -1e-6) & (s+r <= 1.000001)
            z = a[:, 2] + s * u[:, 2] + r * v[:, 2]
            z = np.rint(z[valid]).astype(np.int32)
            xyz = [None]*3
            for k, value in zip(dim, (x[valid], y[valid], z)):
                xyz[k] = value
            surface[tuple(xyz)] = True
    return surface


def cover(vol, xyz, sex):
    """Made-to-fit breastplate and pelvic shell over the training mannequin."""
    x, y, z = xyz
    for h in np.flatnonzero((y > .71) & (y < 1.41)):
        fy = y[h]
        q = vol[:, h]
        if .718 < fy < .98:
            # Bridge the central fold, taper the suit shell out to the hips.
            w = smoothstep(.726, .792, fy) * (1 - smoothstep(.895, .979, fy))
            if w < .001:
                continue
            a = np.interp(fy, [.72,.77,.805,.88,.94,.98],
                          [.038,.070,.086,.119,.135,.134])
            depth = np.interp(fy, [.715,.765,.805,.860,.91,.94,.98],
                              [.025,.056,.067,.074,.084,.094,.102])
            back = np.interp(fy, [.715,.765,.805,.860,.91,.94,.98],
                             [-.035,-.076,-.110,-.137,-.145,-.137,-.115])
            if sex == "female":
                depth -= .006
                back -= .012
            t = -0.013
            # Sculpt the guard into a smooth taper, including the sides.
            dome = np.maximum(0., 1. - (np.abs(x) / a) ** 2.4) ** .5
            front = t + (depth-t) * dome
            rear = t + (back-t) * dome
            if sex == "male" and .75 < fy < .897:
                take = (np.abs(x) < .036) & (dome > 0)
                q[take] &= z[None, :] < front[take, None]
            positive = dome > 0
            q[positive] |= (z[None,:] > rear[positive, None]) & (z[None,:] < front[positive,None])
        if sex == "female" and 1.158 < fy < 1.396:
            # Rounded, integrated armhole. The educational suit bridges the
            # axillary fold so the sleeve can cover the lateral pectoral edge.
            scale = HEIGHT["female"]/HEIGHT["male"]
            a = (np.abs(x)*scale-.094)/.081
            b = (fy*scale-1.208)/.093
            width = 1. - a*a - b*b
            take = width > 0.
            rz = np.sqrt(width[take]) / scale
            q[take] |= (z[None,:] < .085*rz[:,None]) & (z[None,:] > -.100*rz[:,None])
        if 1.135 < fy < 1.382:
            if sex == "female":
                front = np.interp(fy, [1.135,1.192,1.215,1.245,1.268,1.30,1.342,1.382],
                                  [.083,.099,.106,.112,.109,.095,.067,.038])
                a = .135
            else:
                front = np.interp(fy, [1.135,1.18,1.22,1.25,1.27,1.30,1.34,1.382],
                                  [.106,.117,.12,.123,.126,.121,.101,.069])
                a = .153
            dome = np.maximum(0., 1 - (np.abs(x) / a) ** 3.3) ** .45
            positive = dome > 0
            q[positive] |= (z[None,:] > 0.004) & (z[None,:] < front*dome[positive,None])
    return vol


def soften(vol, xyz, pitch):
    """Smooth the torso as a coverall while retaining detail at the extremities."""
    base = ndimage.gaussian_filter(vol.astype(np.uint8) * 250, .00195/pitch, output=np.uint8)
    x,y,z = xyz
    start, end = np.searchsorted(y, (.61,1.49))
    center = base[:, start:end]
    rounded = ndimage.gaussian_filter(center, .006/pitch, output=np.uint8)
    y0 = y[None, start:end]
    x0 = np.abs(x)[:, None]
    field = (1-smoothstep(.132, .182, x0)) * smoothstep(.625,.749,y0) * (1-smoothstep(1.402,1.472,y0))
    for i, row in enumerate(center):
        center[i] = np.rint((1-field[i, :, None])*row + field[i,:,None]*rounded[i]).astype(np.uint8)
    return base


def padding(vol, parts, origin, pitch, scale, sex):
    """Space for selected superficial structures in the stylised training suit."""
    from modelio import combine
    selected = ("calf","foot","lower_leg","shin_muscles","arteries_leg")
    envelope = combine([g for name,g in parts.items() if name.startswith(selected)])
    envelope.p /= scale
    h = envelope.p[envelope.f,1]
    envelope = envelope.subset(np.all((h>.012)&(h<.65),axis=1))
    skin = rasterize(envelope,origin,pitch,vol.shape)
    hot = skin & ~ndimage.binary_erosion(vol,iterations=2)
    add = ndimage.binary_dilation(hot,iterations=4)
    vol |= add
    return ndimage.binary_fill_holes(vol)


def build(mesh, sex, pitch=.0016, budget=78000, parts=None):
    scale = HEIGHT[sex]/HEIGHT['male']
    src = Geometry(mesh.p / scale, mesh.f)
    # Normalise only for the authoring pipeline. Output returns to world metres.
    origin = src.p.min(0) - .014
    shape = np.ceil((src.p.max(0) + .014 - origin)/pitch).astype(int)
    xyz = [np.arange(count)*pitch + start for count,start in zip(shape,origin)]
    print("  voxel grid",shape,flush=True)
    volume = rasterize(src, origin, pitch, shape)
    # Seal the nested scan shell, including small openings around the face.
    mask = ndimage.binary_dilation(volume, iterations=2)
    if sex == "male":
        # The male scan opens into the orbits, mouth and ear canal.
        h = np.searchsorted(xyz[1], 1.495)
        close = np.ones((3, 3, 3), bool)
        head = ndimage.binary_dilation(mask[:,h:], structure=close, iterations=4)
        head = ndimage.binary_erosion(head, structure=close, iterations=4, border_value=1)
        mask[:,h:] |= head
    filled = ndimage.binary_fill_holes(mask)
    print("  enclosed volume (L)", round(float(filled.sum()*pitch**3*1000),2),flush=True)
    if filled.sum()*pitch**3 < .036:
        raise ValueError('Training shell did not close')
    volume = ndimage.binary_erosion(filled, iterations=1)
    del filled, mask
    volume = cover(volume, xyz, sex)
    if parts is not None and sex == "female":
        volume = padding(volume, parts, origin, pitch, scale, sex)
    smooth = soften(volume, xyz, pitch)
    del volume
    # The padded shell is positive, the exterior is zero.
    p, f, _, _ = marching_cubes(
        smooth, level=121, spacing=(pitch,)*3, gradient_direction="ascent",
        allow_degenerate=False
    )
    del smooth
    rough = Geometry(p.astype('f8') + origin, f.astype('i4'))
    parts = rough.components()
    rough = rough.subset(parts[rough.f[:,0]] == np.bincount(parts).argmax())
    print("  reducing",len(rough.f),"triangles",flush=True)
    geo = rough.simplify(budget).interpolate(2, rate=.32)
    # Match the original head-to-ground span exactly.
    geo.p *= scale
    geo.p[:, 1] -= geo.p[:, 1].min()
    geo.p[:, 1] *= HEIGHT[sex] / geo.p[:, 1].max()
    if geo.signed_volume() < 0:
        geo.f = geo.f[:, ::-1].copy()
    return geo
