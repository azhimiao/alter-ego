import fs from 'node:fs/promises';
import path from 'node:path';
import { NodeIO } from '@gltf-transform/core';
import {EXTMeshoptCompression,KHRMeshQuantization} from '@gltf-transform/extensions';
import {MeshoptDecoder} from 'meshoptimizer';
await MeshoptDecoder.ready;
const io = new NodeIO().registerExtensions([EXTMeshoptCompression,KHRMeshQuantization]).registerDependencies({'meshopt.decoder':MeshoptDecoder});
const [src, dest] = process.argv.slice(2);
for (const sex of ['male','female']){
 const d = await io.read(path.join(src,'models','anatomy-'+sex+'.glb'));
 const dir = path.join(dest,sex);
 await fs.mkdir(dir, { recursive:true });
 for (const n of d.getRoot().listNodes()){
   const m=n.getMesh(); if(!m || m.getName()==='reproductive')continue;
   const key=m.getName();
   if(!/^[a-z_]+$/.test(key))throw new Error('Unexpected mesh name');
   const prim=m.listPrimitives()[0];
   const matrix = n.getWorldMatrix();
   let data={};
   for(const kind of ['NORMAL','POSITION']){
     const a=prim.getAttribute(kind);
     const array=new Float32Array(a.getCount()*3);
     for(let i=0;i<a.getCount();++i){
       let tmp = a.getElement(i,[0,0,0]);
       if(kind==='POSITION')tmp=tmp.map((v,k)=>matrix[k*5]*v+matrix[12+k]);
       for(let c=0;c<3;c++)array[i*3+c]=tmp[c];
     }
     data[kind]=array;
   }
   const face=new Uint32Array(prim.getIndices().getArray());
   const counts=new Uint32Array([data.POSITION.length/3,face.length/3]);
   await fs.writeFile(path.join(dir,key+'.bin'),Buffer.concat([counts,data.POSITION,data.NORMAL,face].map(a=>Buffer.from(a.buffer))));
 }
}
