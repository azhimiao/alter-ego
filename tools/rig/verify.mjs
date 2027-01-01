/** Run from the source root with "node tools/rig/verify.mjs".
 * Optionally pass a different install root containing node_modules.
 * Uses only the shipped GLBs and pinned web dependencies; no network or build.
 */
import assert from 'node:assert/strict'
import fs from 'node:fs'
import { createRequire } from 'node:module'
import path from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'

const root = fileURLToPath(new URL('../../', import.meta.url))
const req = createRequire(path.resolve(process.argv[2] || root, 'package.json'))
const ts = req('typescript')
const base = pathToFileURL(req.resolve('three'))
const three = new URL('three.module.js', base).href
const T = await import(three)
const { GLTFLoader } = await import(new URL('../examples/jsm/loaders/GLTFLoader.js', base))
const { MeshoptDecoder } = await import(new URL('../examples/jsm/libs/meshopt_decoder.module.js', base))

async function load(filename) {
  const source = fs.readFileSync(path.join(root, 'apps/web/src/components/scene', filename), 'utf8')
  const js = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.ES2022, target: ts.ScriptTarget.ES2022 }
  }).outputText.replace(/from (['"])three\1/g, 'from ' + JSON.stringify(three))
  return import('data:text/javascript;base64,' + Buffer.from(js).toString('base64'))
}

const { bindAvatar } = await load('rig.ts')
const { fitSurface } = await load('fitMesh.ts')
const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder)
const v = () => new T.Vector3()

function verifyAttributes(mesh, reference) {
  const { position, skinIndex, skinWeight } = mesh.geometry.attributes
  assert.equal(mesh.skeleton.bones.length, 47)
  assert.equal(position.count, reference.attributes.position.count)
  assert.equal(skinWeight.count, position.count)
  assert.equal(skinIndex.count, position.count)
  assert.deepEqual(mesh.geometry.index.array, reference.index.array)
  assert(!reference.attributes.skinIndex)
  assert(!reference.attributes.skinWeight)
  const used = new Set()
  for (let i=0; i<position.count; ++i) {
    let sum = 0
    for (let j=0; j<4; ++j) {
      const w = skinWeight.array[i*4+j], b = skinIndex.array[i*4+j]
      assert(b < mesh.skeleton.bones.length && w >= 0 && w <= 1)
      if (w > 0) used.add(b)
      sum += w
    }
    assert(Math.abs(sum-1) < 1e-6, 'Weights at vertex ' + i)
  }
  assert.equal(used.size, mesh.skeleton.bones.length)
}

function verifyReset(rig) {
  const { mesh } = rig
  mesh.morphTargetInfluences.fill(0)
  rig.update(16, 0, 'rest', 0)
  const pos = mesh.geometry.attributes.position
  const actual = v(), rest = v()
  for (let i=0; i<pos.count; ++i) {
    const error = mesh.getVertexPosition(i, actual).distanceTo(rest.fromBufferAttribute(pos, i))
    assert(error < 2e-7, 'Return to undeformed pose at vertex ' + i + ': ' + error)
  }
}

// Project actual torso triangles along +Z onto a grid. The grid only narrows
// the candidate list; depth at each hand vertex uses exact triangle weights.
function clearanceProbe(mesh, ref, male) {
  const indices = mesh.geometry.index.array
  const torso = [], hand = [], points = []
  const wrist = male ? .891 : .84
  for (let i=0; i<ref.count; ++i) {
    const x=ref.getX(i), y=ref.getY(i), z=ref.getZ(i)
    if (Math.abs(x) < (male ? .146 : .133) && y>.83 && y<1.5 && z>-.015) {
      torso.push(i)
      points[i] = v()
    } else if (x>(male ? .209 : .19) && y>.65 && y<wrist+.044) hand.push(i)
  }
  const faces = []
  for (let i=0; i<indices.length; i+=3) {
    const a=points[indices[i]], b=points[indices[i+1]], c=points[indices[i+2]]
    if (a && b && c) faces.push([a,b,c])
  }
  const p = v(), tile = x => Math.floor(x * 60)
  return () => {
    const grid = new Map()
    for (const i of torso) mesh.getVertexPosition(i,points[i])
    for (const face of faces) {
      const [a,b,c]=face
      const x0=tile(Math.min(a.x,b.x,c.x)), x1=tile(Math.max(a.x,b.x,c.x))
      const y0=tile(Math.min(a.y,b.y,c.y)), y1=tile(Math.max(a.y,b.y,c.y))
      for (let x=x0; x<=x1; ++x) for (let y=y0; y<=y1; ++y) {
        const key = x + 1000*y
        if (!grid.has(key)) grid.set(key,[])
        grid.get(key).push(face)
      }
    }
    let min = Infinity
    for (const i of hand) {
      mesh.getVertexPosition(i,p)
      const candidates=grid.get(tile(p.x)+1000*tile(p.y))
      if (!candidates) continue
      for (const [a,b,c] of candidates) {
        const u=b.x-a.x, w=c.x-a.x, d=b.y-a.y, e=c.y-a.y
        const det=u*e-w*d
        if (Math.abs(det)<1e-12) continue
        const l=((p.x-a.x)*e-(p.y-a.y)*w)/det
        const m=((p.y-a.y)*u-(p.x-a.x)*d)/det
        if (l>=0 && m>=0 && l+m<=1) min=Math.min(min, p.z - a.z*(1-l-m) - b.z*l - c.z*m)
      }
    }
    return min
  }
}

function verifyPicking(rig,ref,male) {
  const { mesh } = rig
  const parent = new T.Group()
  parent.add(mesh)
  parent.rotation.set(.12,.19,.18)
  parent.scale.set(1.03,1.15,1.03)
  parent.position.set(-.14,.05,.13)
  parent.updateMatrixWorld(true)
  const cast = p => {
    const origin = mesh.localToWorld(p.clone().add(new T.Vector3(0,0,2)))
    const direction = mesh.localToWorld(p.clone()).sub(origin).normalize()
    const hit = new T.Raycaster(origin,direction).intersectObject(mesh,false)[0]
    assert(hit, 'Missed visible posed surface')
    return rig.pick(hit)
  }
  const abdomen = cast(rig.follow(new T.Vector3(0, male ? .964 : .911, .06)))
  assert(Math.abs(abdomen.x)<.01, 'Abdomen selected a limb')
  const hand = rig.follow(new T.Vector3(male ? .262 : .218, male ? .851 : .782, male ? .028 : -.016))
  const pick = cast(hand)
  assert(pick.x>.196 && pick.y<.91, 'Raised hand selected the torso')
  const face = mesh.geometry.index.array
  const p=v(), q=v(), a=v()
  for (let i=0; i<face.length; i+=1239) {
    const vertices = [face[i], face[i+1], face[i+2]]
    p.setScalar(0)
    q.setScalar(0)
    vertices.forEach((j,k)=>{
      const w = [.17,.42,.41][k]
      p.addScaledVector(mesh.getVertexPosition(j,a), w)
      q.addScaledVector(a.fromBufferAttribute(ref,j), w)
    })
    const result = rig.pick({point:mesh.localToWorld(p),face:{a:vertices[0],b:vertices[1],c:vertices[2]}})
    assert(result.distanceTo(q)<1e-6, 'Inverse posed triangle coordinate at face ' + i/3)
  }
  parent.remove(mesh)
  mesh.updateMatrixWorld(true)
}

function run(source, sex, label, build, posture, sections) {
  const male = sex === 'male'
  const reference = source.geometry
  const fit = fitSurface(reference,sex,sections,build,posture)
  const copy = source.clone(false)
  copy.geometry = fit.geometry
  const rig = bindAvatar(copy,sex,fit.project,reference)
  const { mesh } = rig
  fit.geometry.dispose()
  const ref = reference.attributes.position
  verifyAttributes(mesh,reference)
  const clearance=clearanceProbe(mesh,ref,male)
  const bone = name => mesh.skeleton.getBoneByName(name)
  const ankle = bone('Foot.L').getWorldPosition(v())
  const otherAnkle = bone('Foot.R').getWorldPosition(v())
  const wrist = bone('Hand.L')
  const upper = bone('Forearm.L').position.length()
  const lower = wrist.position.length()
  const head = bone('Head')
  const p=v(), last=v(), elbow=v()
  assert.equal(mesh.material,source.material)
  assert.deepEqual(mesh.morphTargetInfluences,source.morphTargetInfluences)
  assert(mesh.skeleton.bones.every(j=>Math.abs(j.quaternion.w-1)<1e-9))
  let maxSpeed = 0, minGap = Infinity
  for (let frame=0; frame<540; ++frame) {
    const pose = frame<60 ? 'rest' : frame<160 ? 'open' : frame<430 ? 'reach' : 'rest'
    const time=frame/60, breath=.5-.5*Math.cos(time*1.466)
    mesh.morphTargetInfluences[0]=breath
    rig.update(time,1,pose,breath)
    wrist.getWorldPosition(p)
    if (frame) maxSpeed=Math.max(maxSpeed,60*p.distanceTo(last))
    last.copy(p)
    if(frame===40) {
      assert(head.quaternion.angleTo(new T.Quaternion())>.005, 'Head motion')
      assert(bone('IndexBase.L').quaternion.angleTo(new T.Quaternion())>.005, 'Finger motion')
    }
    if (frame===150) {
      assert(p.x>.35, 'Open gesture')
      assert(bone('Hand.R').getWorldPosition(v()).x<-.35, 'Open gesture R')
      verifyPicking(rig,ref,male)
    }
    if (frame===300) {
      assert(p.y>1.06 && p.x<.20 && p.z>.055, 'Reach gesture')
      verifyPicking(rig,ref,male)
    }
    if (frame>=215 && frame<470 && !(frame % 17)) minGap=Math.min(minGap,clearance())
    bone('Forearm.L').getWorldPosition(elbow)
    assert(Math.abs(elbow.distanceTo(p)-lower)<1e-7, 'Forearm length')
    assert(Math.abs(elbow.distanceTo(bone('UpperArm.L').getWorldPosition(p))-upper)<1e-7, 'Upper arm length')
    assert(bone('Foot.L').getWorldPosition(p).distanceTo(ankle)<1e-6, 'Ankle drift L')
    assert(bone('Foot.R').getWorldPosition(p).distanceTo(otherAnkle)<1e-6, 'Ankle drift R')
  }
  assert(maxSpeed<3, 'Abrupt wrist movement')
  assert(Number.isFinite(minGap) && minGap>0, 'Hand-chest clearance ' + minGap)
  // Interrupt an in-progress gesture. The first sample after the switch
  // must be the same position, without resetting the shoulder to neutral.
  rig.update(9,1,'open',0)
  rig.update(9.62,1,'open',0)
  wrist.getWorldPosition(last)
  rig.update(9.62,1,'reach',0)
  assert(wrist.getWorldPosition(p).distanceTo(last)<1e-7, 'Interrupted gesture')
  // Reduced motion renders a selected pose twice at fixed timestamps.
  rig.update(0,1,'reach',0)
  rig.update(2,1,'reach',0)
  wrist.getWorldPosition(last)
  rig.update(0,1,'reach',0)
  rig.update(2,1,'reach',0)
  assert(wrist.getWorldPosition(p).distanceTo(last)<1e-7, 'Reduced-motion stability')
  verifyReset(rig)
  rig.dispose()
  console.log(sex, label, ref.count, 'vertices; wrist max',maxSpeed.toFixed(2),'m/s; sampled gap',(minGap*1000).toFixed(2),'mm')
  return minGap
}

const profile = (width,depth) => [.94,.82,.73,.62,.53,.42,.20].map(level=>({level,width,depth}))
let minimum=Infinity
for (const sex of ['female','male']) {
  const data = fs.readFileSync(path.join(root,'apps/web/public/models/anatomy-'+sex+'.glb'))
  const model = await loader.parseAsync(data.buffer.slice(data.byteOffset,data.byteOffset+data.byteLength),'')
  const source = model.scene.getObjectByName('skin')
  assert(source?.isMesh)
  for (const args of [
    ['baseline',0,0,[]], ['broad',1,1,[]], ['narrow',-1,-1,[]],
    ['wide-fit',1,1,profile(.33,.23)], ['thin-fit',-1,-1,profile(.07,.07)],
    ['deep-fit',-1,1,profile(.09,.24)], ['shallow-fit',1,-1,profile(.31,.06)]
  ]) {
    minimum=Math.min(minimum,run(source,sex,...args))
  }
}
assert(Number.isFinite(minimum) && minimum>0, 'Hand-chest clearance ' + minimum)
console.log('PASS · pose, contact, atlas picking, weight normalization and reset')
