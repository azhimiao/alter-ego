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
const bodyOnly = process.argv[4] === "--body"
const entries = bodyOnly ? [] : read("extensions.json")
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

async function dumpBody(loader, sex, identity) {
  const file = path.join(__dirname,"..","..","apps","web","public","models","anatomy-" + sex + ".glb")
  const base = fs.readFileSync(file)
  const body = await loader.parseAsync(base.buffer.slice(base.byteOffset, base.byteOffset + base.length), "")
  body.scene.updateMatrixWorld(true)
  body.scene.traverse(mesh => {
    if (!mesh.isMesh) return
    assert(mesh.matrixWorld.equals(identity), mesh.name)
    writeGeometry(mesh, sex)
  })
}
async function main() {
  const { GLTFLoader } = await loadModule("three/addons/loaders/GLTFLoader.js")
  const { MeshoptDecoder } = await loadModule("three/addons/libs/meshopt_decoder.module.js")
  const { Raycaster, Vector3, Matrix4 } = await loadModule("three")
  const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder)
  const identity = new Matrix4()
  assert.equal(entries.length, names.size)
  const schemaRoot = path.join(__dirname, "..", "..", "packages", "shared-schema")
  const used = new Set()
  const add = (key, row) => {
    const values = [key, row.label, row.en, ...(row.aliases || [])]
    for (const name of values) if (name) used.add(name.toLowerCase())
  }
  for (const file of ["anatomy.json", "nerves.json", "anchors.json"]) {
    const other = JSON.parse(fs.readFileSync(path.join(schemaRoot, file), "utf8"))
    if (Array.isArray(other)) for (const row of other) add(row.key, row)
    else for (const [key,row] of Object.entries(other)) add(key, row)
  }
  for (const row of entries) {
    for (const name of [row.key, row.label, row.en, ...row.aliases]) {
      assert(!used.has(name.toLowerCase()), "name conflict " + name)
    }
    assert.equal(row.mirrored === true, row.side === "left")
    if (row.side === "left") assert(names.has(row.key.slice(0, -1)+"r"))
    add(row.key, row)
  }
  for (const sex of ["male", "female"]) {
    if (bodyOnly) { await dumpBody(loader, sex, identity); continue }
    const bytes = fs.readFileSync(path.join(models, "extensions-" + sex + ".glb"))
    const gltf = await loader.parseAsync(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.length), "")
    assert(gltf.asset.copyright.includes("DBCLS") && gltf.asset.copyright.includes("Z-Anatomy"))
    assert.equal(gltf.scene.userData.license, "https://creativecommons.org/licenses/by-sa/4.0/")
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
      assert.equal(mesh.userData.mirrored, !!row.mirrored, row.key)
      assert.equal(mesh.userData.layer, "neural")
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
        assert(Number.isFinite(distance) && v.y > 0 && v.y < 1.72)
        assert(row.side === "left" ? v.x > 0 : v.x < 0, row.key + " vertex on opposite side")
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
    for (const side of ["l","r"]) {
      const at = key => points.get(key + "_" + side).anchor.y
      assert(at("sympathetic_trunk") > at("sciatic_nerve"))
      assert(at("sciatic_nerve") > at("common_fibular_nerve"))
      assert(at("common_fibular_nerve") > at("tibial_nerve"))
      assert(at("tibial_nerve") > at("sural_nerve"))
    }
    assert(maxMorph > .0005)
    if (dump) {
      await dumpBody(loader, sex, identity)
    }
    console.log({ sex, meshes: meshes.size, vertices, faces, maxAnchorGapMetres: maxGap, maxMorphMetres: maxMorph })
  }
}
main().catch(e => { console.error(e); process.exitCode = 1 })
