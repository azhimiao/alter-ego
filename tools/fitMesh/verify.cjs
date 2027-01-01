/** Run with a compiled fitMesh.js path. See docs/外形参数化.md. */
const assert = require("node:assert/strict")
const path = require("node:path")
const { pathToFileURL } = require("node:url")
const { readFileSync } = require("node:fs")
const { createHash } = require("node:crypto")
const { Vector3 } = require("three")
const { fitSurface } = require(path.resolve(process.argv[2] || ".fit-check/fitMesh.js"))
const root = path.resolve(__dirname, "../..")
const input = process.argv[3] ? JSON.parse(readFileSync(process.argv[3], "utf8")) : null

const load = name => import(pathToFileURL(require.resolve(name)).href)
const levels = [.94,.82,.73,.62,.53,.42,.20]
const ratio = [
  [.093,.125], [.249,.093], [.185,.132], [.166,.113],
  [.213,.147], [.096,.090], [.066,.077],
]
const sections = levels.map((level,i) => ({
  level, width: ratio[i][0], depth: ratio[i][1],
}))
const single = sections.map(s => ({...s,depth:null}))
const stress = sign => sections.map((s,i)=> ({
  level:s.level, width:sign*(i%2-.5)>0 ? .005:.90, depth:sign*(i%2-.5)>0 ? .90:.005,
}))

function signature(g) {
  const hash = createHash("sha256")
  for (const a of [g.index,...Object.values(g.attributes),...g.morphAttributes.position]) {
    hash.update(a.array)
  }
  return hash.digest("hex")
}

// Intersect real triangles at one waist plane, excluding disconnected arms.
function waist(g, h, sex) {
  const p = g.attributes.position, y=h*.62, index=g.index
  let lo = Infinity, hi = -Infinity, front=-Infinity, back=Infinity
  for(let i=0; i<index.count; i+=3) {
    for(let j=0; j<3; ++j) {
      const a=index.getX(i+j), b=index.getX(i+(j+1)%3)
      if ((p.getY(a)>y)===(p.getY(b)>y)) continue
      const t = (y-p.getY(a))/(p.getY(b)-p.getY(a))
      const x = p.getX(a)+(p.getX(b)-p.getX(a))*t
      const z = p.getZ(a)+(p.getZ(b)-p.getZ(a))*t
      if(Math.abs(x)>(sex==='female'?.149:.166)) continue
      lo=Math.min(lo,x);hi=Math.max(hi,x)
      front=Math.max(front,z);back=Math.min(back,z)
    }
  }
  return [hi-lo,front-back]
}

const V = () => new Vector3()
const rows = []
function test(src, sex) {
  const h=sex==="female"?1.62:1.71943
  const checksum=signature(src)
  const reference=fitSurface(src,sex,[],0,0)
  assert.equal(signature(reference.geometry),checksum)
  assert.notEqual(reference.geometry.attributes.position.array,src.attributes.position.array)
  assert.notEqual(reference.project(V()),reference.project(V()))
  reference.geometry.dispose()

  let maxInverse=0, maxEndpoint=0, maxNormal=0, maxMotion=0, n=0
  let dual, frontOnly, scanWaist, maxScanDistance=0
  const p=V(), q=V(), b=V(), m=V(), tmp=V()
  const steps=[
    ["width",single,0,0],["dual",sections,0,0],["reversed",sections.slice().reverse(),0,0],
    ["controls",[],1,1],["controls",[],-1,-1],["stress",stress(1),1,-1],
    ["stress",stress(-1),-1,1],["missing",[{level:.73,width:NaN,depth:Infinity}],Infinity,NaN],
  ]
  if(input)steps.push(["scan",input.sections||input,0,0])
  let dualHash
  for(const [kind,values,build,posture] of steps) {
    const result=fitSurface(src,sex,values,build,posture)
    const g=result.geometry
    assert.deepEqual(g.index.array,src.index.array)
    assert.deepEqual(g.attributes.color.array,src.attributes.color.array)
    assert.equal(g.morphTargetsRelative,src.morphTargetsRelative)
    assert.equal(g.morphAttributes.position.length,src.morphAttributes.position.length)
    assert.equal(g.morphAttributes.position[0].name,src.morphAttributes.position[0].name)
    if(kind==="width")frontOnly=waist(g,h,sex)
    if(kind==="dual"){dual=waist(g,h,sex);dualHash=signature(g)}
    if(kind==="reversed")assert.equal(signature(g),dualHash)
    if(kind==="missing")assert.equal(signature(g),checksum)
    for(let i=0; i<src.attributes.position.count; i++) {
      p.fromBufferAttribute(src.attributes.position,i)
      q.fromBufferAttribute(g.attributes.position,i)
      assert.equal(p.y,q.y)
      const distance = p.distanceTo(q)
      if(kind==="width")assert.equal(p.z,q.z)
      if(kind==="scan")maxScanDistance=Math.max(maxScanDistance,distance)
      if(kind==="controls" || kind==="width" || kind==="dual" || kind==="scan")maxMotion=Math.max(maxMotion,distance)
      m.fromBufferAttribute(src.morphAttributes.position[0],i)
      b.fromBufferAttribute(g.morphAttributes.position[0],i)
      const projected = result.project(p)
      maxInverse = Math.max(maxInverse, result.unproject(projected).distanceTo(p))
      maxEndpoint = Math.max(maxEndpoint, q.distanceTo(projected),
        q.add(b).distanceTo(result.project(tmp.copy(p).add(m))))
      const normal=tmp.fromBufferAttribute(g.attributes.normal,i)
      maxNormal=Math.max(maxNormal,Math.abs(normal.length()-1))
      n++
    }
    for(let j=0;j<460;j++) {
      p.set(-.45,j/459*h,.064)
      let previous=-Infinity
      for(let k=0;k<92;k++) {
        p.x=-.45+.01*k
        const current=result.project(p)
        assert(current.x>previous)
        previous=current.x
        maxInverse=Math.max(maxInverse,result.unproject(current).distanceTo(p))
      }
    }
    if(kind==="scan") {
      assert.notEqual(signature(g),checksum)
      assert(maxScanDistance>.001)
      scanWaist=waist(g,h,sex)
      console.log(sex, "actual scan, different shell verified")
    }
    g.dispose()
    assert.equal(signature(src),checksum)
  }
  const base=waist(src,h,sex)
  assert(Math.abs(frontOnly[1]-base[1])<1e-6)
  assert(Math.abs(frontOnly[0]-dual[0])<1e-6)
  assert(Math.abs(dual[0]-.166*h)<.002)
  assert(Math.abs(dual[1]-.113*h)<.002)
  assert(maxInverse<1e-10 && maxEndpoint<1e-6 && maxNormal<1e-4 && maxMotion>.03)
  rows.push({sex,vertices:src.attributes.position.count,
    mapped:n,waistBeforeM:base,waistFrontOnlyM:frontOnly,waistDualM:dual,
    scanWaist, maxScanDistance,
    maxInverse,maxEndpoint,maxNormal,maxMotion})
}
async function run() {
  const { GLTFLoader } = await load("three/addons/loaders/GLTFLoader.js")
  const { MeshoptDecoder } = await load("three/addons/libs/meshopt_decoder.module.js")
  const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder)
  for(const sex of ["female","male"]) {
    const bytes = readFileSync(path.join(root,"apps/web/public/models/anatomy-"+sex+".glb"))
    const gltf = await loader.parseAsync(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.length),"")
    test(gltf.scene.getObjectByName("skin").geometry,sex)
  }
  console.log(JSON.stringify(rows,null,2))
}
run().catch(e=>{console.error(e);process.exitCode=1})
