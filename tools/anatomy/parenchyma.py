"""Smooth the union within each lobe rather than drawing segment cuts as fissures."""
import numpy as np
from scipy import ndimage
from skimage.measure import marching_cubes
from shell import rasterize
from modelio import Geometry,combine
from optimizer import decimate

# FJ6595 and FJ6597 both use the left apicoposterior name. Do not relabel
# these pieces as separate segments. The right medial basal part has no
# separate FJ file in this source. Preserve available geometry only.
LOBES = {
    "lung_l": [[6595,6597,6598,6599,6600], [6596,6601,6602,6603]],
    "lung_r": [[6604,6606,6607], [6608,6609], [6605,6610,6611,6612]],
    "liver": [[2816,2818,2819,2820,2821,2822,2823,2824]],
}


def envelope(g, cap, pitch=.001):
    origin = g.p.min(0) - .006
    shape = np.ceil((g.p.max(0)-origin+.006)/pitch).astype(int)
    skin = rasterize(g,origin,pitch,shape)
    full = ndimage.binary_fill_holes(ndimage.binary_dilation(skin,iterations=2))
    mask = ndimage.binary_erosion(full,iterations=2)
    # Include small holes between adjacent source files but avoid further
    # expansion of the outer surface. Do not infer missing tissue labels.
    sm = ndimage.gaussian_filter(mask.astype(np.float32),sigma=1.3)
    p,f,_,_ = marching_cubes(sm,level=.67,spacing=(pitch,)*3,
                            gradient_direction="ascent",allow_degenerate=False)
    shell = Geometry(p.astype(float)+origin,f.astype("i4"))
    parts = shell.components()
    shell = shell.subset(parts[shell.f[:,0]]==np.bincount(parts).argmax())
    shell = decimate(shell,cap).interpolate(2,rate=.21)
    ratio = shell.signed_volume()/g.signed_volume()
    if not .80 < ratio < 1.23:
        raise ValueError(f"Unexpected volume change during reconstruction ({ratio:.3f})")
    return shell


def restore_lobes(key,objects,cap):
    lobes = LOBES[key]
    assert sorted(set(sum(lobes,[]))) == sorted(objects)
    return combine([envelope(combine([objects[k] for k in group]),
                             round(cap * len(group) / len(objects)))
                    for group in lobes])
