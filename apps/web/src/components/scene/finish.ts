import * as THREE from 'three'

type Finish = {
  group: THREE.Group
  update: (seconds: number, visible: boolean) => void
  dispose: () => void
}

/** Positions are measured on the original shell in millimetres. Keep the
 * inlays in the bind pose so the GPU carries them through every morph and
 * joint. No face image or medical measurement is used for this finish. */
function referenceCoordinates(source: THREE.BufferGeometry, male: boolean) {
  const p = source.getAttribute('position')
  const data = new Float32Array(p.count * 4)
  const lensStart = p.count - 2 * 1042 // tools/anatomy/finish.py · sphere_lens
  for (let i = 0; i < p.count; ++i) {
    let x = p.getX(i) * 1000,
      y = p.getY(i) * 1000,
      z = p.getZ(i) * 1000
    let label = 0
    if (y > (male ? 1460 : 1390)) {
      if (male) {
        x /= 1.104
        y = (y - 1604.846) / 1.084 + 1514.3
        z = (z - 72.43) / 1.105 + 74.6
      }
      label = i >= lensStart ? 2 : 1
    } else if (Math.abs(x) > (male ? 183 : 181) && y < 900 && y > 610) {
      label = -1
    }
    data[i * 4] = x
    data[i * 4 + 1] = y
    data[i * 4 + 2] = z
    data[i * 4 + 3] = label
  }
  return new THREE.BufferAttribute(data, 4)
}

// Narrow bilateral normal filter. The original vertex positions and indices
// are untouched. Sharp folds, the mouth opening and the iris retain detail.
function polishedNormals(geometry: THREE.BufferGeometry, coords: THREE.BufferAttribute) {
  const n = geometry.getAttribute('normal')
  const tri = geometry.getIndex()!
  const rows = new Float32Array(n.count * 3)
  const aa = new THREE.Vector3(),
    bb = new THREE.Vector3()
  for (let i = 0; i < n.count; ++i) {
    const j = i * 3
    rows[j] = n.getX(i)
    rows[j + 1] = n.getY(i)
    rows[j + 2] = n.getZ(i)
  }
  const next = new Float32Array(rows.length)
  const include = (a: number, b: number) => {
    const type = coords.getW(a)
    if (type === 0 || type === 2) return
    const i = a * 3,
      j = b * 3
    aa.fromArray(rows, i)
    bb.fromArray(rows, j)
    const w = THREE.MathUtils.smoothstep(aa.dot(bb), type < 0 ? 0.52 : 0.65, 0.96)
    next[i] += rows[j] * w
    next[i + 1] += rows[j + 1] * w
    next[i + 2] += rows[j + 2] * w
  }
  for (let pass = 0; pass < 2; ++pass) {
    next.set(rows)
    for (let i = 0; i < tri.count; i += 3) {
      const a = tri.getX(i),
        b = tri.getX(i + 1),
        c = tri.getX(i + 2)
      include(a, b)
      include(b, c)
      include(c, a)
    }
    for (let i = 0; i < n.count; ++i) {
      if (!coords.getW(i)) continue
      aa.fromArray(next, i * 3)
        .normalize()
        .toArray(rows, i * 3)
    }
  }
  return new THREE.BufferAttribute(rows, 3)
}

// Distal phalanx frames in the two rest poses. Both the rounded glove
// caps and their inlays use these coordinates, independent of joint pose.
const digits = /* glsl */ `
uniform float aeBroad;

float aeStroke(float x, float width) {
  float a=x/width;
  return exp(-a*a);
}

vec4 aeDigit(vec3 p, vec3 root, vec3 tip, vec3 outDir, vec2 size) {
  vec3 shaft=normalize(tip-root);
  vec3 u=normalize(cross(shaft,outDir));
  vec3 dorsal=cross(u,shaft);
  vec3 k=p-root;
  float outwards=dot(k,dorsal);
  float along=dot(k,shaft);
  float across=dot(k,u);
  float radius=size.x*1.26+.17;
  vec3 cap=k-shaft*min(along,1.15);
  float d=max(.01,length(cap));
  float mask=smoothstep(-7.,2.,along)*(1.-smoothstep(1.21,1.72,d/radius));
  vec3 offset=cap/d*clamp(radius-d,-1.5,1.85)*mask;
  vec2 q=vec2(across,along+1.4)/(size*vec2(.87,.86));
  vec2 j=abs(q);
  float r=pow(pow(j.x,2.7)+pow(j.y,3.0),.37);
  float plate=1.-smoothstep(.80,1.,r);
  float rim=aeStroke(r-.95,.118);
  float highlight=aeStroke(q.x+.34,.18)*aeStroke(q.y-.08,.62);
  float edge=aeStroke(q.y-.70+q.x*q.x*.24,.081);
  float nail=(.56+.43*highlight+.48*edge)*plate-.37*rim;
  float hinge=along+size.y*1.63+q.x*q.x*1.28;
  float joint=along+size.y*4.38-q.x*q.x*1.68;
  float crease=(aeStroke(hinge,.58)+.42*aeStroke(hinge+1.78,.48)+aeStroke(joint,.76))*aeStroke(q.x,1.04);
  float ridge=aeStroke(q.x,.93)*(aeStroke(hinge+1.,3.1)+aeStroke(joint+1.,4.3));
  float front=smoothstep(1.,3.5,outwards)*(1.-smoothstep(10.,14.,outwards));
  return vec4(offset,(nail-.19*crease+.097*ridge)*front);
}

vec4 aeHands(vec3 p) {
  float m=step(p.x,0.);
  p.x=abs(p.x);
  vec4 details=vec4(0.);
  if(aeBroad<.5) {
    vec3 d=vec3(1.,0.,0.);
    details+=aeDigit(p,vec3(204.,739.,37.),vec3(200.,731.,39.),vec3(.52,.05,1.),vec2(4.5,6.4));
    details+=aeDigit(p,vec3(214.,691.+m*3.,20.),vec3(214.,683.+m*3.,20.),d,vec2(4.85,6.75));
    details+=aeDigit(p,vec3(214.,683.,-9.),vec3(214.,674.,-9.),d,vec2(5.,7.1));
    details+=aeDigit(p,vec3(217.,691.+m,-31.),vec3(217.,683.+m,-32.),d,vec2(4.7,6.5));
    details+=aeDigit(p,vec3(214.,720.,-47.),vec3(214.,712.,-47.),d,vec2(3.64,5.45));
  } else {
    vec3 d=vec3(0.,-1.,-.28);
    p.z+=m*2.55;
    p.x+=m*2.;
    details+=aeDigit(p,vec3(324.,804.,73.),vec3(325.,798.,79.),vec3(1.,0.,0.),vec2(6.2,7.3));
    details+=aeDigit(p,vec3(310.,744.,89.),vec3(312.,739.,96.),d,vec2(5.9,7.55));
    details+=aeDigit(p,vec3(279.,735.,96.),vec3(279.,732.,104.),d,vec2(6.15,7.8));
    details+=aeDigit(p,vec3(251.,746.,97.),vec3(251.,742.,105.),d,vec2(5.55,7.1));
    details+=aeDigit(p,vec3(222.,761.,81.),vec3(221.,757.,88.),d,vec2(4.8,6.6));
  }
  details.x*=1.-2.*m;
  return details;
}
`

const porcelain = /* glsl */ `
varying vec4 aeRest;
uniform vec4 aeOptic; // enable, blink, gaze x/y

// Replace polygonal catchlights with etched rings under a polished lens.
vec3 aeGlass(vec2 uv, vec3 reflected, float aa, float shadow) {
  vec2 gaze = uv - aeOptic.zw;
  float r = length(gaze);
  float a = atan(gaze.y, gaze.x+.001);
  float striae = sin(a*48.0+r*.55) * sin(a*21.0+r*.65);
  float sheen = clamp(.50 - gaze.y*.083,0.,1.);
  vec3 color = mix(vec3(.031,.092,.145), vec3(.13,.41,.59), sheen);
  color += (.024*striae+.021*sin(a*80.0-r))*(1.-smoothstep(.15,.7,aa));
  color += vec3(.085,.25,.32)*aeStroke(r-4.4,.43);
  color = mix(color,vec3(.012,.041,.088),smoothstep(4.6-aa*.2,5.9+aa*.1,r));
  color = mix(vec3(.006,.027,.052),color,smoothstep(2.42-aa*.45,2.86+aa*.45,r));
  color += vec3(.12,.29,.30)*aeStroke(r-2.9,.13+aa*.3);
  vec3 ceramic=vec3(.44,.54,.62) * (1.-.53*smoothstep(5.4,12.4,r));
  color = mix(color,ceramic,smoothstep(5.89-aa*.5,6.12+aa*.5,r));
  color *= shadow;
  color += min(reflected,vec3(.6))*.11;
  color += vec3(1.8,2.3,2.7)*aeStroke(length((gaze-vec2(-2.,1.84))*vec2(.77,1.15)),.72+.2*aa);
  color += vec3(.58,.82,1.)*aeStroke(length(gaze-vec2(1.96,-1.68)),.30+.16*aa);
  color += vec3(.10,.16,.24)*aeStroke(length((gaze-vec2(-1.88,1.44))*vec2(.60,1.1)),2.35);
  return color;
}

vec3 aeFace(vec3 p, vec3 light, float aa) {
  float x=abs(p.x), y=p.y-1514.3;
  float side=sign(p.x);
  float face=smoothstep(46.,68.,p.z)*smoothstep(-109.,-88.,y);
  float q=(x-30.45)/13.25;
  float dm=1.-smoothstep(.82,1.15,abs(q));
  float arch=4.66-4.9*q*q+1.14*q;
  float base=-3.52+2.9*q*q+1.41*q*q*q;
  float opening=max(arch-base,0.);
  float edge=arch-opening*(.074+.80*aeOptic.y);
  base+=opening*.15*aeOptic.y;
  float lash=aeStroke(y-edge,.69+aa*.32)*dm;
  float socket=aeStroke(y-1.3,10.)*aeStroke(x-30.,19.);
  float cut=aeStroke(y-base,.46+aa*.32)*dm;
  if (aeRest.w>1.5) {
    vec2 uv=vec2(p.x-side*30.35,y-.51);
    float shade=.94-.56*aeStroke(y-edge,3.5)-.19*aeStroke(y-base,1.7);
    vec3 glass=aeGlass(uv,light,aa,clamp(shade,.20,1.));
    float lid=smoothstep(-.29-aa*.23,.28+aa*.23,y-edge);
    lid=max(lid,smoothstep(.78,.995,aeOptic.y));
    vec3 top=vec3(.207,.24,.326) * (.7+.60*aeStroke(y-1.,3.));
    top += vec3(.029,.031,.028)*aeStroke(q-.1,.4);
    light=mix(glass,top,lid);
    light*=1.-.73*lash-.18*cut;
  } else {
    // A soft titanium brow inlay follows the rim and narrows at each end.
    float u=clamp((x-10.)/44.,0.,1.);
    float brow=15.55+4.86*sin(u*3.18)-.68*u;
    float ends=smoothstep(.005,.15,u)*(1.-smoothstep(.69,.994,u));
    float line=ends*aeStroke(y-brow,1.85-1.09*u+aa*.28);
    float fold=aeStroke(y-(arch+3.2),.94+aa*.25)*dm;
    float cheeks=aeStroke(x-40.,22.)*aeStroke(y+18.,15.);
    light *= vec3(1.+.10*face,1.-.014*face,1.-.044*face);
    light += vec3(.060,.017,.020)*cheeks*face;
    light *= 1.-face*min(.85,.48*line+.13*socket+.52*lash+.19*cut+.12*fold);
    light += face*vec3(.04,.067,.083)*aeStroke(y-brow-1.9,.58+aa*.36)*ends;
    float lipY=y+61.6-.81*aeStroke(x-7.,6.)+1.20*smoothstep(8.,22.,x);
    float lipX=1.-smoothstep(13.,26.,x);
    float lip=aeStroke(lipY,5.6+1.7*lipX)*lipX;
    float separation=aeStroke(lipY,.82+.32*aa)*(1.-smoothstep(19.,25.,x));
    float nostril=aeStroke(x-12.,4.4)*aeStroke(y+32.5,2.6);
    light*=vec3(1.)-face*(vec3(.13,.30,.24)*lip+vec3(.44*separation+.23*nostril));
    light+=face*vec3(.074,.02,.025)*lip;
    light=mix(light,vec3(.076,.073,.11),face*.74*separation);
  }
  return light;
}
`

/** Attach one procedural finish to one independently owned, bound skin. */
export function refineSurface(skin: THREE.SkinnedMesh, original: THREE.BufferGeometry): Finish {
  const group = new THREE.Group()
  group.name = 'Surface | porcelain'
  const g = skin.geometry
  const mat = skin.material
  const ref = original.getAttribute('position')
  const count = ref?.count
  const male = count === 57634
  // Lens poles and face count distinguish these rest frames from a
  // re-export with the same vertex count but a reordered or replaced head.
  const supported =
    (male || count === 57655) &&
    original.index?.count === 3 * (male ? 115256 : 115298) &&
    g.index?.count === original.index.count &&
    g.getAttribute('position')?.count === count &&
    g.hasAttribute('normal') &&
    Math.abs(ref.getX(count - 2084) + (male ? 0.03343 : 0.03028)) < 0.0002 &&
    Math.abs(ref.getX(count - 1042) - (male ? 0.03343 : 0.03028)) < 0.0002 &&
    Math.abs(ref.getY(count - 1042) - (male ? 1.60485 : 1.5143)) < 0.0002
  if (
    !(mat instanceof THREE.MeshPhysicalMaterial) ||
    !supported ||
    g === original ||
    g.hasAttribute('aeReference') ||
    g.hasAttribute('aePolish')
  ) {
    return { group, update: () => {}, dispose: () => group.removeFromParent() }
  }

  const coords = referenceCoordinates(original, male)
  const optics = new THREE.Vector4(1, 0, 0, 0)
  const normals = polishedNormals(g, coords)
  g.setAttribute('aeReference', coords)
  g.setAttribute('aePolish', normals)
  const previous = mat.onBeforeCompile
  const cache = mat.customProgramCacheKey
  mat.customProgramCacheKey = () => cache.call(mat) + '-inlay-v3'
  mat.onBeforeCompile = (shader, renderer) => {
    previous.call(mat, shader, renderer)
    shader.uniforms.aeOptic = { value: optics }
    shader.uniforms.aeBroad = { value: male ? 1 : 0 }
    shader.vertexShader =
      digits +
      `
      attribute vec4 aeReference;
      attribute vec3 aePolish;
      uniform vec4 aeOptic;
      varying vec4 aeRest;
    ` +
      shader.vertexShader
        .replace(
          '#include <beginnormal_vertex>',
          `
      #include <beginnormal_vertex>
      aeRest = aeReference;
      objectNormal = mix(objectNormal,aePolish,aeOptic.x);
    `,
        )
        .replace(
          '#include <begin_vertex>',
          `
      #include <begin_vertex>
      if (aeOptic.x>.5 && aeRest.w<-.5) transformed+=.001*aeHands(aeRest.xyz).xyz;
      // Slightly lower the upper rim at rest. During a blink the upper
      // and lower rims fold towards one another around the lens.
      if (aeOptic.x>.5 && aeRest.w>.5 && aeRest.w<1.5) {
        float x = abs(aeRest.x);
        float y = aeRest.y-1514.3;
        float q = (x-30.45)/13.25;
        float span = max(8.18+1.14*q-7.8*q*q-1.41*q*q*q,0.);
        float base = -3.52+2.9*q*q+1.41*q*q*q;
        float target = 4.66-4.9*q*q+1.14*q;
        float upper=smoothstep(.2,.89,(y-base)/max(.1,span));
        float taper=smoothstep(59.,71.,aeRest.z)*(1.-smoothstep(0.,13.,abs(y-mix(base,target,upper))));
        taper *= smoothstep(17.,21.,x)*(1.-smoothstep(39.,44.,x));
        float dy=span*taper*mix(.125*aeOptic.y,-.066-.728*aeOptic.y,upper);
        aeRest.y+=dy;
        transformed.y+=dy*.001;
        transformed.z+=abs(dy)*.00010;
      }
    `,
        )
    shader.fragmentShader =
      digits +
      porcelain +
      shader.fragmentShader
        .replace(
          '#include <roughnessmap_fragment>',
          `
        #include <roughnessmap_fragment>
        if(aeOptic.x>.5&&aeRest.w>.5&&aeRest.w<1.5)roughnessFactor+=.075;
      `,
        )
        .replace(
          '#include <lights_physical_fragment>',
          `
        #include <lights_physical_fragment>
        // Reduce triangle-to-triangle specular variation near the camera.
        if(aeOptic.x>.5 && abs(aeRest.w)>.5) {
          material.roughness=mix(material.roughness,roughnessFactor,.77);
          #ifdef USE_CLEARCOAT
            material.clearcoatRoughness=mix(material.clearcoatRoughness,clearcoatRoughness,.77);
          #endif
        }
      `,
        )
        .replace(
          '#include <opaque_fragment>',
          `
        float aeAA = clamp(fwidth(aeRest.y),.025,1.65);
        if (aeOptic.x>.5) {
          if (aeRest.w>.5) outgoingLight=aeFace(aeRest.xyz,outgoingLight,aeAA);
          if (aeRest.w<-.5) outgoingLight+=vec3(.124,.145,.151)*aeHands(aeRest.xyz).w;
        }
        #include <opaque_fragment>
      `,
        )
  }
  mat.needsUpdate = true
  const blinks = [3.78, 8.41, 11.87, 16.04]
  let disposed = false
  return {
    group,
    update(seconds, visible) {
      if (disposed) return
      const s = Number.isFinite(seconds) ? ((seconds % 17.9) + 17.9) % 17.9 : 0
      let blink = 0
      for (const t of blinks) {
        const d = s - t
        if (d > -0.1 && d < 0.17) {
          blink = 1 - THREE.MathUtils.smoothstep(Math.abs(d), 0.018, d < 0 ? 0.1 : 0.17)
        }
      }
      const a = s * ((2 * Math.PI) / 17.9)
      optics.set(
        visible ? 1 : 0,
        blink,
        0.37 * Math.sin(4 * a) + 0.21 * Math.sin(6 * a),
        0.24 * Math.sin(3 * a),
      )
    },
    dispose() {
      if (disposed) return
      disposed = true
      mat.onBeforeCompile = previous
      mat.customProgramCacheKey = cache
      mat.needsUpdate = true
      g.deleteAttribute('aeReference')
      g.deleteAttribute('aePolish')
      group.removeFromParent()
    },
  }
}
