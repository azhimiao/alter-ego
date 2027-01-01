/**
 * Decode the distributed meshes in the same three.js release as the viewer.
 * Optional dump feeds audit.py with the actual decoded vertices and morphs.
 */
const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");
const {pathToFileURL} = require("node:url");

const root = path.resolve(process.argv[2] || path.join(__dirname, "../.."));
const out = process.argv[3];
const models = path.resolve(process.argv[4] || path.join(root,"apps/web/public/models"));
const schema = path.resolve(process.argv[5] || path.join(root,"packages/shared-schema"));
const atlas = JSON.parse(fs.readFileSync(path.join(schema,"anatomy.json"),"utf8"));
const anchors = JSON.parse(fs.readFileSync(path.join(schema,"anchors.json"),"utf8"));

async function main() {
  const load = name => import(pathToFileURL(require.resolve(name)).href);
  const {GLTFLoader} = await load("three/addons/loaders/GLTFLoader.js");
  const {MeshoptDecoder} = await load("three/addons/libs/meshopt_decoder.module.js");
  const {Matrix4} = await load("three");
  const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
  const identity = new Matrix4();
  const labelKeys = new Set();
  for (const row of atlas) {
    assert(!labelKeys.has(row.key),"duplicate key");
    labelKeys.add(row.key);
    assert(row.label && row.en && typeof row.latin==="string");
    const {key,en,latin,system,...location} = row;
    assert.deepEqual(anchors[key],location,key);
  }
  for (const sex of ["male","female"]) {
    const buffer = fs.readFileSync(path.join(models,"anatomy-"+sex+".glb"));
    const source = buffer.buffer.slice(buffer.byteOffset,buffer.byteOffset+buffer.byteLength);
    const gltf = await loader.parseAsync(source,"");
    gltf.scene.updateMatrixWorld(true);
    const expected = new Map(atlas.filter(r => r[sex] && r.system!=="joints").map(r=>[r.key,r]));
    const seen = new Set();
    let nTri=0,nVert=0,maxDistance=0;
    if (out) fs.mkdirSync(path.join(out,sex), {recursive:true});
    gltf.scene.traverse(mesh => {
      if (!mesh.isMesh) return;
      const key = mesh.name;
      const row = expected.get(key);
      assert(row && !seen.has(key),sex+" unexpected mesh "+key);
      seen.add(key);
      assert.equal(mesh.userData.label,row.label);
      assert.equal(mesh.userData.layer,row.layer);
      assert.deepEqual(mesh.userData.anchor,row[sex]);
      assert(mesh.matrixWorld.equals(identity),key+" expected world coordinates");
      assert.equal(mesh.morphTargetDictionary.breathe,0,key);
      const g = mesh.geometry;
      const p = g.attributes.position, normal=g.attributes.normal;
      const delta = g.morphAttributes.position[0];
      assert(g.morphTargetsRelative && delta.count===p.count && normal.count===p.count);
      assert(g.index && g.index.count%3===0 && g.index.array.every(x=>x<p.count));
      assert(p.array.every(Number.isFinite) && delta.array.every(Number.isFinite));
      if (key==="skin") {
        assert(g.attributes.color && g.attributes.color.count===p.count);
        assert(g.attributes.color.normalized);
      }
      const arrays = [p,normal,delta].map(()=>new Float32Array(p.count*3));
      let closest=Infinity;
      for (let i=0; i<p.count; ++i) {
        for (const [k,attr] of [[0,p],[1,normal],[2,delta]]) {
          arrays[k][i*3] = attr.getX(i);
          arrays[k][i*3+1] = attr.getY(i);
          arrays[k][i*3+2] = attr.getZ(i);
        }
        const length=Math.hypot(normal.getX(i),normal.getY(i),normal.getZ(i));
        assert(Math.abs(length-1)<.0001, key+" normal");
        closest=Math.min(closest,Math.hypot(p.getX(i)-row[sex][0],p.getY(i)-row[sex][1],
                                              p.getZ(i)-row[sex][2]));
      }
      if (key!=="skin") {
        assert(closest<.000010, key+" anchor distance "+closest);
        maxDistance=Math.max(maxDistance,closest);
      }
      if (out) {
        const counts = new Uint32Array([p.count,g.index.count/3]);
        const faces = new Uint32Array(g.index.array);
        const bytes = Buffer.concat([counts,arrays[0],arrays[1],faces,arrays[2]]
          .map(a=>Buffer.from(a.buffer)));
        fs.writeFileSync(path.join(out,sex,key+".bin"),bytes);
      }
      nTri+=g.index.count/3;
      nVert+=p.count;
    });
    assert.equal(seen.size,expected.size);
    let available=0;
    for (const [key,row] of Object.entries(anchors)) {
      if (!row[sex]) continue;
      ++available;
      assert(row[sex].length===3 && row[sex].every(Number.isFinite),key);
      assert(row.radius>0 && Number.isFinite(row.radius));
      assert(row.meshes.length && row.meshes.every(k=>seen.has(k)),key+" mesh");
      assert(["front","back","left","right"].includes(row.view));
      assert(["surface","muscle","neural","visceral"].includes(row.layer));
      if (row.side==="left" || row.side==="right") {
        assert.equal(row[sex][0]>0,row.side==="left",key+" laterality");
      }
    }
    console.log(sex,{meshes:seen.size,vertices:nVert,triangles:nTri,
                     anchors:available,maxSnapErrorMm:maxDistance*1000});
  }
}
main().catch(err => {console.error(err);process.exitCode=1;});

