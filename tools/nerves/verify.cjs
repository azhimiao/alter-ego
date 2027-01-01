/** Exercise the same GLTFLoader and MeshoptDecoder as the web app, without a GPU. */
const fs = require("node:fs")
const path = require("node:path")
const { pathToFileURL } = require("node:url")
const assert = require("node:assert/strict")
const loadModule = name => import(pathToFileURL(require.resolve(name)).href)
const root = path.resolve(process.argv[2] || path.join(__dirname, "..", ".."))
const models = path.join(root, "apps", "web", "public", "models")
const schema = path.join(root, "packages", "shared-schema")
const read = name => JSON.parse(fs.readFileSync(path.join(schema, name), "utf8"))
const entries = read("nerves.json")
const names = new Map(entries.map(row => [row.key, row]))
const dump = process.argv[3]

function writeGeometry(mesh, sex) {
  const geo = mesh.geometry
  const p = geo.attributes.position, delta = geo.morphAttributes.position[0]
  const out = new Float32Array(p.count * 6)
  for (let i = 0; i < p.count; i++) {
    out.set([p.getX(i), p.getY(i), p.getZ(i)], i * 3)
    out.set([delta.getX(i), delta.getY(i), delta.getZ(i)], (p.count + i) * 3)
  }
  const counts = Uint32Array.of(p.count, geo.index.count / 3)
  const arrays = [counts, out, new Uint32Array(geo.index.array)]
  fs.writeFileSync(path.join(dump, sex + "-" + mesh.name + ".bin"),
    Buffer.concat(arrays.map(v => Buffer.from(v.buffer))))
}

async function main() {
  const { GLTFLoader } = await loadModule("three/addons/loaders/GLTFLoader.js")
  const { MeshoptDecoder } = await loadModule("three/addons/libs/meshopt_decoder.module.js")
  const { Raycaster, Vector3, Matrix4 } = await loadModule("three")
  const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder)
  const identity = new Matrix4()
  assert.equal(entries.length, names.size)
  if (fs.existsSync(path.join(schema, "anatomy.json"))) {
    for (const row of read("anatomy.json")) assert(!names.has(row.key), "key collision " + row.key)
  }
  for (const sex of ["male", "female"]) {
    const bytes = fs.readFileSync(path.join(models, "nerves-" + sex + ".glb"))
    const gltf = await loader.parseAsync(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.length), "")
    assert(gltf.asset.copyright.includes("DBCLS"))
    const meshes = new Map()
    const points = new Map()
    const scene = gltf.scene
    scene.updateMatrixWorld(true)
    scene.traverse(mesh => {
      if (!mesh.isMesh) return
      assert(!meshes.has(mesh.name))
      meshes.set(mesh.name, mesh)
    })
    assert.equal(meshes.size, entries.length)
    let maxGap = 0, maxMorph = 0, vertices = 0, faces = 0
    for (const row of entries) {
      const mesh = meshes.get(row.key)
      assert(mesh, row.key)
      assert.deepEqual(row.meshes, [row.key])
      assert.equal(row.layer, "neural")
      assert.equal(row.system, "nerves")
      assert(row.label.startsWith(row.side === "left" ? "左" : "右"))
      assert(["left", "right", "front", "back"].includes(row.view))
      assert.equal(mesh.morphTargetDictionary.breathe, 0)
      assert(mesh.matrixWorld.equals(identity))
      assert.deepEqual(mesh.userData.anchor, row[sex])
      if (dump) writeGeometry(mesh, sex)
      const geo = mesh.geometry
      const p = geo.attributes.position, n = geo.attributes.normal
      const delta = geo.morphAttributes.position[0]
      assert(geo.morphTargetsRelative && p.count === delta.count && p.count === n.count)
      const anchor = new Vector3(...row[sex])
      assert(row.side === "left" ? anchor.x > 0 : anchor.x < 0)
      const v = new Vector3(), direction = new Vector3()
      let nearest = Infinity, farthest = 0, index = -1
      let minY = Infinity
      for (let i = 0; i < p.count; i++) {
        v.fromBufferAttribute(p, i)
        const distance = v.distanceTo(anchor)
        assert(Number.isFinite(distance) && v.y > .5 && v.y < 1.72)
        minY = Math.min(minY, v.y)
        if (distance < nearest) { nearest = distance; index = i }
        farthest = Math.max(farthest, distance)
        assert(Math.abs(direction.fromBufferAttribute(n, i).length() - 1) < 1e-5)
        const morphLength = direction.fromBufferAttribute(delta, i).length()
        assert(Number.isFinite(morphLength) && morphLength < .02)
        maxMorph = Math.max(maxMorph, morphLength)
      }
      assert(nearest < 2e-7, row.key + " off geometry")
      assert(farthest <= row.radius + .000006, row.key + " framing radius too small")
      maxGap = Math.max(maxGap, nearest)
      // Raycast at the centroid of one adjacent triangle, close to the selected anchor.
      const tri = geo.index.array
      const j = Math.floor(tri.indexOf(index) / 3) * 3
      assert(j >= 0)
      const [a,b,c] = [...tri.slice(j,j+3)].map(i => new Vector3().fromBufferAttribute(p, i))
      const center = a.clone().add(b).add(c).multiplyScalar(1 / 3)
      const outward = b.sub(a).cross(c.sub(a)).normalize()
      const ray = new Raycaster(center.addScaledVector(outward, .00015), outward.negate())
      assert(ray.intersectObject(mesh, false).length, "unpickable " + row.key)
      points.set(row.key, { anchor, minY })
      vertices += p.count
      faces += tri.length / 3
    }
    const ordered = [...Array.from({length: 8}, (_, i) => "cervical_nerve_" + (i + 1) + "_l"),
      "thoracic_nerve_1_l", "thoracic_nerve_2_l"]
    for (let i = 1; i < ordered.length; i++) {
      assert(points.get(ordered[i-1]).anchor.y > points.get(ordered[i]).anchor.y)
    }
    assert(points.get("recurrent_laryngeal_nerve_l").minY < points.get("recurrent_laryngeal_nerve_r").minY)
    assert(maxMorph > .006)
    if (dump) {
      const base = fs.readFileSync(path.join(models, "anatomy-" + sex + ".glb"))
      const body = await loader.parseAsync(base.buffer.slice(base.byteOffset, base.byteOffset + base.length), "")
      body.scene.updateMatrixWorld(true)
      for (const key of ["skin", "brainstem", "spinal_cord", "diaphragm", "trapezius_l", "trapezius_r"]) {
        const mesh = body.scene.getObjectByName(key)
        assert(mesh && mesh.matrixWorld.equals(identity), key)
        writeGeometry(mesh, sex)
      }
    }
    console.log({ sex, meshes: meshes.size, vertices, faces, maxAnchorGapMetres: maxGap, maxMorphMetres: maxMorph })
  }
}
main().catch(e => { console.error(e); process.exitCode = 1 })
