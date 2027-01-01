/** Offline invariants. Run "node tools/finish/verify.mjs [npm-install-root]". */
import assert from 'node:assert/strict'
import fs from 'node:fs'
import { createRequire } from 'node:module'
import path from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'

const root = fileURLToPath(new URL('../../', import.meta.url))
const req = createRequire(path.resolve(process.argv[2] || root, 'package.json'))
const compiler = req('typescript')
const base = pathToFileURL(req.resolve('three'))
const three = new URL('three.module.js', base).href
const T = await import(three)
const { GLTFLoader } = await import(new URL('../examples/jsm/loaders/GLTFLoader.js', base))
const { MeshoptDecoder } = await import(new URL('../examples/jsm/libs/meshopt_decoder.module.js', base))
const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder)

async function load(name) {
  const input = fs.readFileSync(path.join(root, 'apps/web/src/components/scene', name+'.ts'), 'utf8')
  const options = { module: compiler.ModuleKind.ES2022, target: compiler.ScriptTarget.ES2022 }
  const source = compiler.transpileModule(input, {compilerOptions:options}).outputText
    .replace(/from (['"])three\1/g, 'from ' + JSON.stringify(three))
  return import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'))
}

const { refineSurface } = await load('finish')
const { fitSurface } = await load('fitMesh')
const { bindAvatar } = await load('rig')

function snapshot(g) {
  const rows = { index:g.index, ...g.attributes }
  for (const [name, attrs] of Object.entries(g.morphAttributes)) {
    attrs.forEach((a, i) => { rows[name+i] = a })
  }
  return Object.fromEntries(Object.entries(rows).map(([key, attr]) => [key, attr.array.slice()]))
}

for (const sex of ['female','male']) {
  const contents = fs.readFileSync(path.join(root, 'apps/web/public/models/anatomy-'+sex+'.glb'))
  const {scene} = await loader.parseAsync(contents.buffer.slice(contents.byteOffset,contents.byteOffset+contents.byteLength), '')
  const original = scene.getObjectByName('skin')
  const ref = original.geometry
  const before = snapshot(ref)
  const fit = fitSurface(ref, sex, [{level:.94,width:.096,depth:.121}], .62, -.36)
  const copy = original.clone(false)
  copy.geometry = fit.geometry
  const rig = bindAvatar(copy, sex, fit.project, ref)
  const {mesh} = rig
  const material = mesh.material = new T.MeshPhysicalMaterial()
  const initial = snapshot(mesh.geometry)
  const previous = material.onBeforeCompile = shader => { shader.uniforms.prior = {value:true} }
  const key = material.customProgramCacheKey = () => 'test-shell'
  const finish = refineSurface(mesh, ref)
  const g = mesh.geometry
  const ids = g.getAttribute('aeReference')
  const normals = g.getAttribute('aePolish')
  assert.equal(ids.count, ref.attributes.position.count)
  assert.equal(normals.count, ids.count)
  assert(normals.array.every(Number.isFinite) && ids.array.every(Number.isFinite))
  assert.equal(finish.group.children.length, 0)
  let lenses = 0, hands = 0
  for (let i = 0; i < ids.count; ++i) {
    const label = ids.getW(i)
    if (label === 2) ++lenses
    if (label === -1) ++hands
  }
  assert.equal(lenses, 2084)
  assert(hands > 500)
  const {vertexShader,fragmentShader} = T.ShaderLib.physical
  const shader = {uniforms:{}, vertexShader, fragmentShader}
  material.onBeforeCompile(shader, {})
  assert(shader.uniforms.prior.value)
  assert.match(material.customProgramCacheKey(),/^test-shell-inlay/)
  assert(shader.vertexShader.includes('transformed.y+=dy'))
  assert(shader.fragmentShader.includes('outgoingLight=aeFace'))
  assert(shader.fragmentShader.includes('aeHands(aeRest.xyz).w'))
  assert.equal(shader.uniforms.aeBroad.value, Number(sex === 'male'))
  const value = shader.uniforms.aeOptic.value
  for (const [s, active, expected] of [[0,true,0],[3.78,true,1],[4.1,true,0],[8.41,false,1],[17.9+16.04,true,1],[NaN,true,0]]) {
    rig.update(Number.isFinite(s) ? s : 0, 1, 'reach')
    finish.update(s,active)
    assert.equal(value.x, Number(active))
    assert.equal(value.y, expected)
    assert(value.toArray().every(Number.isFinite))
  }
  const other = refineSurface(mesh,ref)
  other.dispose()
  assert.equal(g.getAttribute('aeReference'),ids)
  finish.dispose()
  finish.dispose()
  assert.equal(material.onBeforeCompile,previous)
  assert.equal(material.customProgramCacheKey,key)
  assert.deepEqual(snapshot(g), initial)
  const shared = new T.SkinnedMesh(ref,material)
  const unsupported = refineSurface(shared,ref)
  unsupported.dispose()
  assert.deepEqual(snapshot(ref), before)
  assert.equal(material.onBeforeCompile,previous)
  console.log(sex, 'OK', ids.count, 'verts,', lenses, 'lens verts,', hands, 'hand region verts')
  fit.geometry.dispose()
  material.dispose()
  rig.dispose()
}
