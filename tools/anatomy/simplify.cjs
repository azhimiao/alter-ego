const fs = require('node:fs');
const {pathToFileURL}=require('node:url');
const read = size=>{
  const a = Buffer.allocUnsafeSlow(size);
  for(let i=0;i<size;){
    const n=fs.readSync(0,a,i,size-i,null);
    if(!n) throw Error("Unexpected end of mesh stream.");
    i+=n;
  }
  return a;
};
(async()=>{
  const {MeshoptSimplifier:m}=await import(pathToFileURL(require.resolve("meshoptimizer")).href);
  await m.ready;
  for(;;){
    const header=read(12),n=header.readUInt32LE(0),faces=header.readUInt32LE(4),cap=header.readUInt32LE(8);
    if(!n) break;
    const p=new Float32Array(read(n*12).buffer);
    const f=new Uint32Array(read(faces*12).buffer);
    const [out,err] = m.simplify(f,p,3,cap*3,.044,['LockBorder','Regularize']);
    const result=Buffer.alloc(8);
    result.writeUInt32LE(out.length/3,0);
    result.writeFloatLE(err,4);
    fs.writeSync(1,result);
    fs.writeSync(1,Buffer.from(out.buffer,out.byteOffset,out.byteLength));
  }
})().catch(err=>{console.error(err);process.exitCode=1;});
