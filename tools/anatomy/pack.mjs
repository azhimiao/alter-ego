/**
 * Build glTF with decoded world coordinates, stable node names and one
 * synchronised breath morph. No scale transforms or remote dependencies.
 */
import { readFile, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { Document, NodeIO } from '@gltf-transform/core';
import { EXTMeshoptCompression, KHRMeshQuantization } from '@gltf-transform/extensions';
import { MeshoptEncoder, MeshoptDecoder } from 'meshoptimizer';
import { validateBytes } from 'gltf-validator';

const [root, registry, output] = process.argv.slice(2);
const rows = JSON.parse(await readFile(registry, 'utf8'));
const sources = 'Anatomy: BodyParts3D © The Database Center for Life Science (CC BY 4.0); ' +
  'female organs: Human Reference Atlas 3D Reference Organs, HuBMAP (CC BY 4.0); ' +
  'female body: MakeHuman (CC0). Modified by open-anatomy-3d ' +
  '(https://github.com/MervinR07/open-anatomy-3d), CC BY 4.0. Additional BodyParts3D 4.3 objects ' +
  'via O. Case. BodyParts3D, Copyright© 2008 ライフサイエンス統合データベースセンター licensed by CC表示－継承2.1 日本. ' +
  'Adapted by ALTER EGO, CC BY-SA 4.0. Full credits in ATTRIBUTION.md.';

await Promise.all([MeshoptEncoder.ready, MeshoptDecoder.ready]);
const io = new NodeIO()
  .registerExtensions([EXTMeshoptCompression, KHRMeshQuantization])
  .registerDependencies({'meshopt.encoder':MeshoptEncoder, 'meshopt.decoder':MeshoptDecoder});
const palette = {
  skin: [.58,.72,.87,1], skeleton:[.73,.77,.80,1], muscles:[.44,.57,.69,1],
  organs:[.50,.69,.83,1], nerves:[.08,.44,.79,1], vessels:[.21,.54,.80,1],
};

function reordered(source, remap, width=3) {
  const out = new source.constructor(source.length);
  for (let i=0; i<remap.length; i++) {
    for(let k=0; k<width; k++) out[width*remap[i]+k]=source[width*i+k];
  }
  return out;
}

async function addPart(doc, buffer, group, material, sex, row) {
  const key = row.key;
  const buf = await readFile(path.join(root,sex,key+'.bin'));
  const n = buf.readUInt32LE(0), nTriangles = buf.readUInt32LE(4);
  if (buf.byteLength !== 8 + n*36 + nTriangles*12) throw new Error('Bad input length '+key);
  const pos = new Float32Array(buf.buffer,buf.byteOffset+8,n*3);
  const normal = new Float32Array(buf.buffer,buf.byteOffset+8+n*12,n*3);
  const faces = new Uint32Array(buf.buffer,buf.byteOffset+8+n*24,nTriangles*3);
  const delta = new Float32Array(buf.buffer,buf.byteOffset+8+n*24+nTriangles*12,n*3);
  const [map, count] = MeshoptEncoder.reorderMesh(faces,true,true);
  if (count!==n) throw new Error('Non-compact source: '+key);
  const attr = (array,type='VEC3') => doc.createAccessor().setType(type).setBuffer(buffer).setArray(array);
  const indices = n<65535 ? new Uint16Array(faces) : faces;
  const nn = Int16Array.from(normal,v=>Math.min(32767,Math.max(-32767,Math.round(v*32767))));
  const prim = doc.createPrimitive()
    .setIndices(attr(indices,'SCALAR'))
    .setAttribute('POSITION',attr(reordered(pos,map)))
    .setAttribute('NORMAL',attr(reordered(nn,map)).setNormalized(true))
    .addTarget(doc.createPrimitiveTarget('breathe').setAttribute('POSITION',attr(reordered(delta,map))))
    .setMaterial(material);
  if(key==='skin'){
    const colors = Uint8Array.from(await readFile(path.join(root,sex,'skin.rgb')));
    if (colors.length!==n*3) throw new Error('Colour count does not match vertices.');
    prim.setAttribute('COLOR_0',attr(reordered(colors,map)).setNormalized(true));
  }
  const mesh = doc.createMesh(key).setWeights([0]).addPrimitive(prim);
  group.addChild(doc.createNode(key).setMesh(mesh).setExtras({
    label:row.label, system:row.system, layer:row.layer, side:row.side,
    label_en:row.en, latin:row.latin, anchor:row[sex]
  }));
  return nTriangles;
}

for (const sex of ['male','female']){
  const doc = new Document();
  doc.getRoot().getAsset().copyright=sources;
  doc.createExtension(KHRMeshQuantization).setRequired(true);
  const buffer=doc.createBuffer();
  const scene=doc.createScene('ALTER EGO').setExtras({
    license:'https://creativecommons.org/licenses/by-sa/4.0/',
    atlas:'open-anatomy-3d@0.1.0 + BodyParts3D 4.3',
    scope:'Illustrative anatomy, synthetic training shell. Not a patient reconstruction.',
    axes:'metres; x = anatomical left, y = superior, z = anterior',
  });
  doc.getRoot().setDefaultScene(scene);
  const groups = {}, materials={};
  for(const [system,rgba] of Object.entries(palette)){
    groups[system]=doc.createNode('group_'+system);
    materials[system]=doc.createMaterial('material_'+system).setBaseColorFactor(rgba)
      .setMetallicFactor(.18).setRoughnessFactor(.39);
    scene.addChild(groups[system]);
  }
  let tris=0;
  for (const row of rows){
    if (!row[sex] || row.system==='joints') continue;
    tris+=await addPart(doc,buffer,groups[row.system],materials[row.system],sex,row);
  }
  doc.createExtension(EXTMeshoptCompression).setRequired(true)
    .setEncoderOptions({method:EXTMeshoptCompression.EncoderMethod.QUANTIZE});
  const bytes=await io.writeBinary(doc);
  // The reference validator does not decode meshopt itself.
  const decoded=await io.readBinary(bytes);
  for (const ext of decoded.getRoot().listExtensionsUsed()) {
    if (ext.extensionName==='EXT_meshopt_compression') ext.dispose();
  }
  const plain=new NodeIO().registerExtensions([KHRMeshQuantization]);
  const checked=await validateBytes(await plain.writeBinary(decoded));
  if(checked.issues.numErrors||checked.issues.numWarnings){
    console.error(checked.issues.messages.slice(0,12));
    throw new Error('glTF validation failed.');
  }
  await writeFile(path.join(output,'anatomy-'+sex+'.glb'),bytes);
  console.log(sex,doc.getRoot().listMeshes().length,'meshes,',tris,'triangles,',bytes.length,'bytes');
}
