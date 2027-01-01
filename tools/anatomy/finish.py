"""Colour and panel construction for an opaque, synthetic, full-body outer suit."""
import math
import numpy as np
from modelio import Geometry, HEIGHT, combine
from sculpt import refit, headroom
from breath import smoothstep


def sphere_lens(sign,sex):
    # Same family as a porcelain mannequin in a simulation lab. The lenses
    # are sculptural details, unrelated to the atlas' separate eye structures.
    rings, sides = 26, 40
    theta = np.r_[np.linspace(.04,.62,15),np.linspace(.74,math.pi-.12,rings-15)]
    angle = np.arange(sides)*2*np.pi/sides
    z = np.repeat(np.cos(theta),sides)
    xx = np.outer(np.sin(theta),np.cos(angle)).ravel()
    yy = np.outer(np.sin(theta),np.sin(angle)).ravel()
    n = np.r_[np.array([[0,0,1.]]),np.stack([xx,yy,z],axis=1),np.array([[0,0,-1.]])]
    # Retain neutral silver around a narrow blue iris.
    t = np.linalg.norm(n[:,:2],axis=1)
    col=np.ones((len(n),3))*.99
    col[t<.429] = [.10,.35,.60]
    col[t<.378] = [.12,.53,.76]
    col[t<.214] = [.055,.17,.37]
    col[(n[:,0]<-.07)&(n[:,0]>-.24)&(n[:,1]>.04)&(n[:,1]<.17)] = 1
    p = np.asarray([sign*.0287,1.5143,.0551]) + n*[.0152,.0135,.0143]
    p[:,2] -= sign*(p[:,0] - sign*.0287)*.124
    f = []
    for i in range(sides):
        a = i + 1
        b = (i+1)%sides + 1
        f.append([0,a,b])
        for k in range(rings-1):
            j=k*sides
            f.extend([[a+j,b+j+sides,b+j],[a+j,a+j+sides,b+j+sides]])
        j=(rings-1)*sides
        f.append([len(p)-1,b+j,a+j])
    return Geometry(headroom(refit(p,sex),sex),np.asarray(f,dtype=np.int32)),col


def suit(mesh,sex,emboss=True):
    xyz = mesh.p * HEIGHT["male"] / HEIGHT[sex]
    x,y,z = xyz.T
    a = np.abs(x)
    # Vary enough to see material panels when rendered through a silver PBR
    # material. These are linear colour multipliers, not sRGB display values.
    col=np.ones((len(mesh.p),3),float)*[.927,.962,.992]
    def tint(weight,rgb):
        w=np.clip(weight,0.,1.)[:,None]
        col[:] = (1.-w)*col+w*np.asarray(rgb)
    def fillet(distance, band):
        return np.exp(-np.square(distance/band))
    smooth=smoothstep
    # The collar and a technical inset with a centred V complete the suit.
    body = smooth(.68,.77,y)*(1-smooth(1.457,1.483,y))
    arm = smooth(.127,.195,a)
    front=smooth(-.020,.044,z)
    collar=1.463 if sex=="male" else 1.469
    trim=[.21,.43,.67]
    dark=[.11,.25,.49]
    pale=[.65,.82,.94]
    silver=[.976,.992,1.]
    seam=np.zeros_like(x)
    def line(distance,width,opacity=1.,mask=1.,rgb=trim):
        strength=fillet(distance,width)*opacity*mask
        tint(strength,rgb)
        seam[:] = np.maximum(seam,strength)
    tint(body*(1-arm)*.8,silver)
    y_neck=y+front*.024*(1-smooth(0,.066,a))
    tint(smooth(collar-.068,collar-.049,y_neck)*(1-smooth(collar-.004,collar+.004,y_neck)),pale)
    line(y_neck-collar,.0043,1.,1-smooth(.061,.111,a))
    line(y_neck-(collar-.034),.0037,.61,1-smooth(.047,.102,a))
    y_chest=1.308 if sex=="male" else 1.275
    ax=.071+.016*np.cos((y-1.022)*10)+.038*smooth(1.18,1.315,y)
    flank = smooth(ax-.006,ax+.005,a)*(1-smooth(.134,.18,a))
    trunk = smooth(.87,1.,y)*(1-smooth(1.292,1.395,y))
    tint(flank*trunk,pale)
    line(a-ax,.0058,.81,trunk)
    line(a-(ax+.029),.006,.5,trunk)
    contour=y-y_chest-.039*np.cos((a-.099)*18)
    line(contour-.034,.0057,.76,front*(1-smooth(.134,.167,a)))
    line(contour+.008,.0047,.58,(1-front)*(1-smooth(.146,.179,a)))
    line(a-.004,.005,.69,smooth(1.,1.077,y)*(1-smooth(y_chest-.025,y_chest+.026,y)))
    y_mid=.974 - .035*np.cos(18*a)
    belt=(1-smooth(.139,.17,a))
    tint((smooth(y_mid-.046,y_mid-.037,y)-smooth(y_mid+.028,y_mid+.036,y))*belt,pale)
    line(y-y_mid-.027,.0055,.76,belt)
    line(y-y_mid+.043,.0068,.85,belt,dark)
    # Integrated shorts, hip plates and leg panels, kept well above the knees.
    inner=smooth(.148,.177,a)
    seam_y=.679-.024*np.cos(a*19)
    trunks=(1-smooth(y_mid-.039,y_mid-.028,y))*smooth(seam_y-.003,seam_y+.003,y)*(1-inner)
    tint(trunks,[.39,.57,.76])
    line(y-seam_y,.007,.92,1-inner,dark)
    line(y-seam_y-.024,.005,.7,1-inner)
    line(y-seam_y-.178+.74*a,.0055,.68,trunks)
    tibia=.081 if sex=="male" else .136
    mid=tibia-.020*smooth(.27,.49,y)+.015*smooth(.50,.70,y)
    sidepanel=smooth(mid+.011,mid+.033,a)
    tint(sidepanel*smooth(.075,.112,y)*(1-smooth(.591,.72,y))*.65,pale)
    line(a-mid-.024,.0054,.73,smooth(.075,.135,y)*(1-smooth(.60,.72,y)))
    line(y-.48-.026*np.sin(50*a),.0049,.64,1-smooth(.154,.187,a))
    line(y-.406-.032*np.sin(46*a),.0051,.55,1-smooth(.154,.187,a))
    # Long cuffs, wristbands and matching fitted boots.
    sleeve=smooth(.137,.187,a)
    wrist=.889 if sex=="male" else .88
    tint(sleeve*smooth(wrist-.043,wrist-.032,y)*(1-smooth(wrist+.124,wrist+.136,y)),pale)
    line(y-wrist-.119,.0058,.81,sleeve)
    line(y-wrist,.0088,.9,sleeve,dark)
    line(y-wrist-.026,.0044,.77,sleeve)
    boot=y-.166+.056*np.sin(19*z)
    tint((1-smooth(-.01,.004,boot)),[.53,.71,.88])
    line(boot,.0068,.92)
    line(boot+.021,.004,.76)
    line(y-.02,.006,.65)
    # Emboss the main boundaries. The normal field is smoothed by renderer.
    if emboss:
        mesh.p -= mesh.normal() * (seam*.00046)[:,None]
        mesh.n=None
    # Low-contrast relief in eye and ear folds. Never apply skin colour.
    template_y=(mesh.p[:,1]-1.71943)/1.084 + 1.62 if sex=="male" else mesh.p[:,1]
    template_x=np.abs(mesh.p[:,0])/(1.119 if sex=="male" else 1.)
    brow=1.5315-.0025*((template_x-.031)/.014)**2
    tint(fillet(template_y-brow,.00225)*fillet(template_x-.031,.018)*smooth(.037,.072,z)*.40,trim)
    tint(fillet(template_y-1.513,.007)*fillet(template_x-.028,.018)*smooth(.057,.061,z)*.28,pale)
    tint(fillet(template_y-1.447,.0052)*fillet(template_x,.021)*smooth(.065,.077,z)*.47,pale)
    tint(smooth(.068,.079,template_x)*smooth(1.45,1.476,template_y)*(1-smooth(1.509,1.537,template_y))*.76,pale)
    return col


def refine(mesh,sex,tolerance):
    """Conforming refinement around the inlaid panel lines and cuffs."""
    faces = mesh.f
    edges = np.stack([faces,faces[:,[1,2,0]]],axis=2)
    unique,ids = np.unique(np.sort(edges.reshape(-1,2),axis=1),axis=0,return_inverse=True)
    length = np.linalg.norm(mesh.p[unique[:,0]]-mesh.p[unique[:,1]],axis=1)
    mid = mesh.p[unique].mean(1)
    col = suit(mesh,sex,False)[unique]
    sample = suit(Geometry(mid,None),sex,False)
    # A stripe may run through an edge whose ends are the same colour.
    score = np.max(np.abs(sample[:,None]-col),axis=(1,2))
    marked = (score>tolerance)&(length>.0024)
    mapping = np.full(len(unique),-1,dtype=np.int32)
    mapping[marked] = len(mesh.p)+np.arange(marked.sum())
    halves = mapping[ids].reshape(-1,3)
    count = (halves>=0).sum(axis=1)
    result = [faces[count==0]]
    def split(mask,first,n):
        # Rotate to the canonical cyclic ordering. One split on ab, two on
        # ab and bc. Keep every neighbour's original counterclockwise winding.
        order = (first[:,None]+np.arange(3))%3
        a,b,c = np.take_along_axis(faces[mask],order,axis=1).T
        u,v,w = np.take_along_axis(halves[mask],order,axis=1).T
        if n==1:
            return [(a,u,c),(u,b,c)]
        if n==2:
            return [(u,b,v),(a,u,c),(u,v,c)]
        return [(a,u,w),(u,b,v),(v,c,w),(w,u,v)]
    for n in (1,2,3):
        mask = count == n
        if n==1:
            first=np.argmax(halves[mask]>=0,axis=1)
        elif n==2:
            first=(np.argmax(halves[mask]<0,axis=1)+1)%3
        else:
            first=np.zeros(mask.sum(),dtype=np.int32)
        for tri in split(mask,first,n):
            result.append(np.stack(tri,axis=1))
    return Geometry(np.vstack([mesh.p,mid[marked]]), np.vstack(result))


def finish(mesh,sex):
    mesh = refine(mesh,sex,.105)
    mesh = refine(mesh,sex,.23)
    colors=suit(mesh,sex)
    lenses,cols=zip(*(sphere_lens(s,sex) for s in [-1,1]))
    return combine([mesh,*lenses]), np.rint(np.vstack([colors,*cols])*255).astype("u1")
