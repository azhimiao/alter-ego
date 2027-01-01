/**
 * Extract the exact surface used in the atlas for the fast initial view.
 * Run npm ci in tools/anatomy, then node skin.mjs [--check].
 * Retain all attribution, node metadata, index ordering and the breathing morph.
 * Never weld, re-quantise or rotate any triangles: filament anchors are indexed.
 */
import { strict as assert } from 'node:assert'
import { readFile, writeFile } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'
import path from 'node:path'
import { NodeIO } from '@gltf-transform/core'
import { EXTMeshoptCompression, KHRMeshQuantization } from '@gltf-transform/extensions'
import { MeshoptDecoder, MeshoptEncoder } from 'meshoptimizer'
import { validateBytes } from 'gltf-validator'

const here = path.dirname(fileURLToPath(import.meta.url))
const base = path.resolve(here, '../../apps/web/public/models')
const folder = process.argv.find((arg) => arg.startsWith('--models='))?.slice(9) || base
const check = process.argv.includes('--check')
const codec = 'EXT_meshopt_compression'
const align4 = (n) => Math.ceil(n / 4) * 4
const header = (...ints) => {
  const bytes = Buffer.alloc(ints.length * 4)
  ints.forEach((n, i) => bytes.writeUInt32LE(n, i * 4))
  return bytes
}

await Promise.all([MeshoptDecoder.ready, MeshoptEncoder.ready])
const io = new NodeIO()
  .registerExtensions([EXTMeshoptCompression, KHRMeshQuantization])
  .registerDependencies({ 'meshopt.decoder': MeshoptDecoder })
const plain = new NodeIO().registerExtensions([KHRMeshQuantization])

function extract(source) {
  assert.equal(source.toString('ascii', 0, 4), 'glTF')
  const jsonEnd = 20 + source.readUInt32LE(12)
  const atlas = JSON.parse(source.toString('utf8', 20, jsonEnd))
  const binary = source.subarray(jsonEnd + 8)
  const skin = atlas.nodes.find((node) => node.name === 'skin')
  const mesh = atlas.meshes[skin.mesh]
  const [p] = mesh.primitives
  assert.equal(mesh.primitives.length, 1)
  const out = {
    asset: { ...atlas.asset, generator: 'ALTER EGO · tools/anatomy/skin.mjs' },
    extensionsUsed: atlas.extensionsUsed,
    extensionsRequired: atlas.extensionsRequired,
    scene: 0,
    scenes: [{ ...atlas.scenes[atlas.scene], nodes: [0] }],
    nodes: [{ ...skin, mesh: 0 }],
    meshes: [mesh],
    materials: [atlas.materials[p.material]],
    buffers: [{ byteLength: 0 }, { ...atlas.buffers[1], byteLength: 0 }],
    bufferViews: [],
    accessors: [],
  }
  const blocks = []
  function copy(id) {
    const a = atlas.accessors[id]
    const v = atlas.bufferViews[a.bufferView]
    const ext = v.extensions[codec]
    assert.equal(ext.buffer, 0)
    let bytes = binary.subarray(ext.byteOffset, ext.byteOffset + ext.byteLength)
    let mode = ext.mode
    // The source shares compressed index data among all tissues. Re-encode
    // exactly the surface range, without TRIANGLES' arbitrary cyclic rotations.
    const decodedLength = a.count * ext.byteStride
    if (mode === 'TRIANGLES') {
      const decoded = new Uint8Array(v.byteLength)
      MeshoptDecoder.decodeGltfBuffer(decoded, ext.count, ext.byteStride, bytes, mode)
      const start = a.byteOffset || 0
      mode = 'INDICES'
      bytes = MeshoptEncoder.encodeIndexSequence(
        decoded.subarray(start, start + decodedLength), a.count, ext.byteStride,
      )
    } else {
      assert.equal(mode, 'ATTRIBUTES')
      assert.equal(a.count, ext.count)
      assert.equal(a.byteOffset || 0, 0)
    }
    const packed = { ...ext, mode, count: a.count, byteOffset: out.buffers[0].byteLength, byteLength: bytes.length }
    out.bufferViews.push({
      ...v,
      byteOffset: out.buffers[1].byteLength,
      byteLength: decodedLength,
      extensions: { [codec]: packed },
    })
    out.buffers[0].byteLength += align4(bytes.length)
    out.buffers[1].byteLength += align4(decodedLength)
    blocks.push(bytes, Buffer.alloc(align4(bytes.length) - bytes.length))
    out.accessors.push({ ...a, bufferView: out.bufferViews.length - 1, byteOffset: 0 })
    return out.accessors.length - 1
  }
  p.material = 0
  p.indices = copy(p.indices)
  for (const attrs of [p.attributes, ...p.targets]) {
    for (const name of Object.keys(attrs)) attrs[name] = copy(attrs[name])
  }
  const json = Buffer.from(JSON.stringify(out))
  const length = align4(json.length)
  const binLength = out.buffers[0].byteLength
  return Buffer.concat([
    header(0x46546c67, 2, length + binLength + 28, length, 0x4e4f534a),
    json, Buffer.alloc(length - json.length, 32),
    header(binLength, 0x004e4942), ...blocks,
  ])
}

async function verify(source, output) {
  const doc = await io.readBinary(output)
  const original = (await io.readBinary(source)).getRoot()
  const next = doc.getRoot()
  assert.equal(next.listNodes().length, 1)
  assert.equal(next.listMeshes().length, 1)
  assert.equal(next.getAsset().copyright, original.getAsset().copyright)
  assert.deepEqual(next.listScenes()[0].getExtras(), original.listScenes()[0].getExtras())
  const from = original.listNodes().find((n) => n.getName() === 'skin')
  const to = next.listNodes()[0]
  assert.equal(to.getName(), 'skin')
  assert.deepEqual(to.getExtras(), from.getExtras())
  const a = from.getMesh().listPrimitives()[0]
  const b = to.getMesh().listPrimitives()[0]
  assert.deepEqual(a.getIndices().getArray(), b.getIndices().getArray())
  for (const key of ['POSITION', 'NORMAL', 'COLOR_0']) {
    assert.deepEqual(a.getAttribute(key).getArray(), b.getAttribute(key).getArray())
  }
  assert.deepEqual(a.listTargets()[0].getAttribute('POSITION').getArray(),
    b.listTargets()[0].getAttribute('POSITION').getArray())
  for (const ext of next.listExtensionsUsed()) if (ext.extensionName === codec) ext.dispose()
  const report = await validateBytes(await plain.writeBinary(doc))
  assert.equal(report.issues.numErrors + report.issues.numWarnings, 0, JSON.stringify(report.issues))
  return b.getAttribute('POSITION').getCount()
}

for (const sex of ['female', 'male']) {
  const target = path.join(folder, 'skin-' + sex + '.glb')
  const source = await readFile(path.join(folder, 'anatomy-' + sex + '.glb'))
  const extracted = extract(source)
  const points = await verify(source, extracted)
  if (check) assert.deepEqual(await readFile(target), extracted)
  else await writeFile(target, extracted)
  console.log(sex, points, 'vertices,', extracted.length, 'bytes, exact attribute and triangle identity')
}
