/* Pack one mesh per searchable entry. Keep float positions in atlas metres.
   EXT_meshopt_compression is applied without a node quantization transform. */
const fs = require("node:fs")
const path = require("node:path")
const { pathToFileURL } = require("node:url")
const { Document, NodeIO } = require("@gltf-transform/core")
const { EXTMeshoptCompression } = require("@gltf-transform/extensions")
const { validateBytes } = require("gltf-validator")

const root = process.argv[2]
const sources = JSON.parse(fs.readFileSync(path.join(root, "metadata.json"), "utf8"))
const catalog = JSON.parse(fs.readFileSync(path.join(root, "extensions.json"), "utf8"))
const provenance = JSON.parse(fs.readFileSync(path.join(__dirname, "sources.json"), "utf8"))

function geometry(filename) {
  const b = fs.readFileSync(filename)
  const n = b.readUInt32LE(0)
  const m = b.readUInt32LE(4)
  if (b.byteLength !== 8 + n * 36 + m * 12) throw new Error("Incorrect byte length")
  return {
    position: new Float32Array(b.buffer, b.byteOffset + 8, n * 3),
    normal: new Float32Array(b.buffer, b.byteOffset + 8 + n * 12, n * 3),
    face: new Uint16Array(new Uint32Array(b.buffer, b.byteOffset + 8 + n * 24, m * 3)),
    delta: new Float32Array(b.buffer, b.byteOffset + 8 + n * 24 + m * 12, n * 3),
  }
}

function reorder(attribute, map) {
  const out = new Float32Array(attribute.length)
  for (let old = 0; old < map.length; old++) {
    out.set(attribute.subarray(old * 3, old * 3 + 3), map[old] * 3)
  }
  return out
}

async function main() {
  const { MeshoptEncoder, MeshoptDecoder } =
    await import(pathToFileURL(require.resolve("meshoptimizer")).href)
  await Promise.all([MeshoptEncoder.ready, MeshoptDecoder.ready])
  const io = new NodeIO().registerExtensions([EXTMeshoptCompression]).registerDependencies({
    "meshopt.encoder": MeshoptEncoder, "meshopt.decoder": MeshoptDecoder,
  })
  const plainIO = new NodeIO()
  for (const sex of ["male", "female"]) {
    const doc = new Document()
    doc.getRoot().getAsset().copyright =
      "Z-Anatomy - The libre 3D atlas of anatomy - CC-BY-SA 4.0. " +
      "BodyParts3D - The Database Center for Life Science - CC-BY-SA 2.1 Japan. " +
      "Z-Anatomy (Gauthier KERVYN) based on BodyParts3D (Kousaku OKUBO). " +
      "BodyParts3D, Copyright© 2008 ライフサイエンス統合データベースセンター licensed by CC表示－継承2.1 日本. " +
      "BodyParts3D © 2008 Database Center for Life Science (DBCLS), CC BY-SA 2.1 JP. " +
      "Registration derived from open-anatomy-3d (MervinR07), CC BY 4.0. " +
      "BodyParts3D 4.0 © DBCLS and Human Reference Atlas, HuBMAP (CC BY 4.0), MakeHuman (CC0). " +
      "Selected, tessellated, registered, animated and adapted by ALTER EGO, CC BY-SA 4.0."
    const scene = doc.createScene("Peripheral and sympathetic nerves").setExtras({
      source: provenance.repository + "/tree/" + provenance.commit,
      attribution: provenance.attribution,
      sourceLicense: provenance.sourceLicense,
      registration: "https://github.com/MervinR07/open-anatomy-3d",
      registrationLicense: "https://creativecommons.org/licenses/by/4.0/",
      license: "https://creativecommons.org/licenses/by-sa/4.0/",
      scope: "Educational atlas subset, incomplete paths. No individual or clinical use.",
      frame: "metres, +X subject left, +Y superior, +Z anterior",
    })
    doc.getRoot().setDefaultScene(scene)
    const buffer = doc.createBuffer()
    const attr = (array, type = "VEC3") => doc.createAccessor().setType(type).setArray(array).setBuffer(buffer)
    const material = doc.createMaterial("Peripheral and sympathetic nerves").setBaseColorFactor([.89, .49, .085, 1])
      .setRoughnessFactor(.55).setMetallicFactor(0)
    for (const row of catalog) {
      const name = row.key, parts = sources[name]
      const { position, normal, face, delta } = geometry(path.join(root, sex, name + ".bin"))
      const indices = new Uint32Array(face)
      const [map, count] = MeshoptEncoder.reorderMesh(indices, true, true)
      if (count * 3 !== position.length) throw new Error("Unreferenced vertices: " + name)
      const prim = doc.createPrimitive().setMaterial(material).setIndices(attr(new Uint16Array(indices), "SCALAR"))
        .setAttribute("POSITION", attr(reorder(position, map))).setAttribute("NORMAL", attr(reorder(normal, map)))
        .addTarget(doc.createPrimitiveTarget("breathe").setAttribute("POSITION", attr(reorder(delta, map))))
      const mesh = doc.createMesh(name).setExtras({ parts })
        .setWeights([0]).addPrimitive(prim)
      scene.addChild(doc.createNode(name).setMesh(mesh).setExtras({
        mirrored: !!row.mirrored, label: row.label, label_en: row.en, latin: row.latin, system: row.system,
        layer: row.layer, side: row.side, anchor: row[sex],
      }))
    }
    doc.createExtension(EXTMeshoptCompression).setRequired(true)
      .setEncoderOptions({ method: EXTMeshoptCompression.EncoderMethod.QUANTIZE })
    const file = path.join(root, "extensions-" + sex + ".glb")
    await io.write(file, doc)
    // The validator does not unpack EXT_meshopt_compression. Decode the saved file first.
    const decoded = await io.read(file)
    for (const extension of decoded.getRoot().listExtensionsUsed()) extension.dispose()
    const report = await validateBytes(await plainIO.writeBinary(decoded))
    if (report.issues.numErrors || report.issues.numWarnings) {
      throw new Error(JSON.stringify(report.issues.messages.slice(0, 10)))
    }
    console.log(sex, fs.statSync(file).size, "bytes, decoded glTF validated")
  }
}
main().catch(e => { console.error(e); process.exitCode = 1 })
