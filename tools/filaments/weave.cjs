/**
 * Project hand-drawn splines onto the distributed skin meshes. All decorative
 * paths are authored here; they never describe blood vessels or nerves.
 * Run with Node 20+ from an npm ci workspace. No network access is necessary.
 */
const fs = require('node:fs')
const path = require('node:path')
const { pathToFileURL } = require('node:url')

const root = path.resolve(__dirname, '../..')
const output = path.join(root, 'apps/web/public/space/filaments.json')
const dependency = name => import(pathToFileURL(require.resolve(name)).href)

// Control coordinates use an orthographic elevation, in millimetres at the
// height of the taller mannequin. Scale and contour differ between suits.
function draw(sex, add) {
  const male = sex === 'male'
  const ice = (gain, ...xy) => add(0, gain, xy, 'front')
  const sun = (gain, ...xy) => add(1, gain, xy, 'front')
  const back = (gain, ...xy) => add(0, gain, xy, 'back')

  // Split cyan current. Leave the eyes, mouth and centre of the face clear.
  ice(.97, 55,1541, 60,1560, 61,1580, 64,1601, 60,1629, 53,1651, 38,1668, 21,1677, 16,1690, 19,1705)
  ice(.63, 61,1580, 52,1589, 43,1592, 35,1587)
  ice(.57, 56,1585, 45,1581, 40,1577)
  ice(.39, 61,1590, 57,1601, 51,1606)
  ice(.63, 60,1629, 62,1651, 59,1667, 51,1682, 51,1697)
  ice(.43, 45,1662, 32,1661, 24,1655, 10,1654, -1,1666)
  ice(.42, 38,1668, 32,1684, 23,1691, 15,1690, 6,1695)
  ice(.46, 61,1606, 66,1624, 71,1630, 72,1648)
  ice(.63, -43,1510, -48,1531, -60,1547, -63,1575, -59,1591, -62,1618, -58,1647, -47,1663, -42,1684)
  ice(.49, -60,1583, -52,1592, -39,1597)
  ice(.47, -58,1646, -43,1653, -31,1662, -29,1680)
  ice(.36, -44,1652, -32,1652, -24,1648, -11,1649)
  ice(.37, -57,1648, -62,1665, -58,1673)

  // Neck and clavicles, drawn as long intertwined, tapering stems.
  ice(1, 42,1492, 39,1479, 32,1451, 16,1425, 6,1400, 6,1378, 15,1357, 20,1320, 14,1295, -5,1260, -18,1230, -18,1185, -31,1154, -39,1113, -36,1068)
  ice(.76, 39,1485, 42,1454, 56,1425, 85,1401, 123,1381, 153,1354, 174,1322, 190,1272)
  ice(.67, 11,1416, 48,1424, 80,1418, 115,1398, 150,1381, 180,1376, 201,1360)
  ice(.48, 87,1400, 113,1405, 146,1411, 167,1409, 186,1394)
  ice(.53, 59,1422, 82,1434, 112,1429, 125,1417, 145,1410)
  ice(.54, 133,1375, 150,1371, 172,1378, 183,1391)
  ice(.33, 46,1445, 42,1418, 46,1397, 55,1386, 60,1373)
  ice(.66, 5,1396, -5,1416, -25,1442, -37,1478, -42,1494)
  ice(.62, -37,1481, -38,1455, -53,1427, -79,1403, -113,1394, -144,1372, -153,1353)
  ice(.52, -56,1425, -85,1435, -113,1429, -129,1413)
  ice(.58, -50,1433, -40,1412, -14,1384, -4,1361, 6,1336)
  ice(.4, -32,1402, -58,1403, -84,1414, -114,1416, -130,1409)
  ice(.46, -16,1236, -50,1209, -76,1193, -87,1163, -83,1145)
  ice(.38, -77,1193, -104,1181, -118,1164)
  ice(.56, -30,1157, -27,1119, -3,1082, 24,1051, 33,1023, 27,998)

  // Warm, low-intensity threads around the upper chest. These are deliberately
  // thinner and shorter than the cyan paths, distinct from any active marker.
  sun(.91, -182,1364, -164,1391, -142,1400, -116,1400, -78,1384, -52,1360, -27,1344, 3,1333, 20,1315, 30,1292, 25,1267, 35,1238, 61,1214, 77,1186, 77,1163)
  sun(.73, -43,1496, -44,1466, -40,1430, -38,1395, -27,1354, -4,1327, 19,1310, 42,1316, 61,1338, 86,1348, 113,1346, 129,1353)
  sun(.6, 22,1291, 53,1306, 77,1304, 101,1291, 121,1273)
  sun(.53, 46,1319, 75,1335, 105,1339, 119,1334)
  sun(.59, 29,1290, 61,1283, 76,1266, 91,1258, 112,1257)
  sun(.64, 27,1289, 47,1268, 48,1245, 64,1230, 81,1225)
  sun(.55, 22,1292, -3,1306, -30,1305, -51,1294, -75,1298, -90,1313)
  sun(.65, 23,1296, 6,1278, -23,1263, -50,1240, -62,1217, -82,1205)
  sun(.58, 21,1307, 28,1335, 50,1351, 71,1357, 84,1371)
  sun(.47, -30,1305, -46,1322, -51,1338, -69,1350)
  sun(.42, -36,1374, -42,1354, -58,1335, -80,1328, -96,1316)
  sun(.49, 24,1269, 19,1241, 20,1209, 6,1178, -6,1162)
  sun(.44, 74,1190, 96,1172, 102,1142)

  // Each limb follows its own mesh. Minor differences in strength temper the
  // bilateral pattern. Extra branches die away before the finger silhouettes.
  for (const s of [-1, 1]) {
    const side = s === 1 ? 1 : .84
    const arm = (gain, ...xy) => add(0, gain * side, signed(xy, s), 'front')
    const rear = (gain, ...xy) => add(0, gain * side, signed(xy, s), 'back')
    const edge = (gain, ...zy) => add(0, gain * side, zy, s === 1 ? 'left' : 'right')
    const leg = arm
    const shoulder = male ? 209 : 187
    const elbow = male ? 221 : 194
    const hand = male ? 274 : 230
    arm(.76, 104,1400, 144,1395, 165,1373, shoulder-12,1326, shoulder,1290, shoulder,1265, shoulder-5,1226, elbow-9,1183, elbow-13,1129, elbow+2,1082, elbow+9,1034, hand-12,945, hand,864, hand+6,778)
    arm(.61, shoulder-7,1333, shoulder+12,1319, shoulder+18,1286, shoulder+9,1246, elbow+7,1215, elbow+17,1178)
    arm(.46, shoulder+18,1286, shoulder+22,1255, shoulder+20,1232)
    arm(.54, elbow-11,1138, elbow-8,1102, elbow-12,1054, elbow-6,1014, hand-19,929, hand,897)
    arm(.53, elbow+1,1084, elbow+21,1054, elbow+26,1013, hand-8,958)
    arm(.36, elbow+22,1051, elbow+33,1033, elbow+35,1015)
    arm(.38, hand-4,903, hand-8,848, hand-1,823, hand+14,796)
    arm(.4, 165,1373, 172,1355, 171,1320, shoulder-8,1297)
    edge(.6, -75,1408, -54,1381, -39,1352, -42,1311, -36,1279, -16,1245, -12,1209, -22,1171, -36,1112, -35,1063, -26,1013)
    edge(.45, -41,1317, -28,1326, -18,1347, -17,1366)
    edge(.37, -17,1245, -14,1283, -9,1309, -17,1329)
    edge(.52, -70,1580, -57,1606, -37,1632, -25,1664, -27,1693, -44,1701)
    edge(.39, -36,1636, -12,1638, 2,1653, 17,1657)
    edge(.46, -47,1619, -63,1633, -77,1668, -76,1687)
    edge(.4, -43,1464, -46,1516, -61,1551, -55,1575)
    edge(.54, -8,1461, 4,1483, 6,1508, 13,1531, 14,1550, 25,1569)
    edge(.41, 11,1526, -3,1543, -5,1568)
    const thigh = male ? 87 : 117
    const patella = male ? 82 : 127
    const ankle = male ? 71 : 146
    leg(.76, 90,1164, 96,1109, 79,1054, 72,1004, 87,936, thigh,856, thigh-9,793, thigh-3,733, thigh+15,672, patella+9,603, patella+2,545, patella-7,508, patella,467, ankle+10,381, ankle+9,335, ankle-6,237, ankle-7,164, ankle,109)
    leg(.58, 80,976, 108,940, thigh+31,854, thigh+45,791, thigh+43,751, thigh+19,695, thigh+12,651)
    leg(.46, thigh-3,733, thigh-11,681, thigh-23,629, thigh-18,583, patella-10,551)
    leg(.43, 83,1060, 104,1016, 121,966, thigh+39,916, thigh+59,870)
    leg(.4, thigh-7,808, thigh-22,755, thigh-32,723, thigh-32,684)
    leg(.49, patella+9,604, patella+14,553, patella+26,511, ankle+20,449, ankle+24,409, ankle+13,374)
    leg(.5, patella-4,495, ankle-20,440, ankle-24,397, ankle-20,338, ankle-4,285, ankle-5,238)
    leg(.35, ankle+9,337, ankle+14,276, ankle+18,252, ankle+15,216)
    rear(.64, 12,1420, 63,1404, 114,1402, 142,1388, shoulder-8,1342, shoulder+6,1273, elbow-5,1198, elbow+2,1128, elbow+11,1091, elbow+9,1032, hand-13,944, hand,857)
    rear(.5, 12,1371, 49,1398, 77,1396, 119,1363, 133,1329)
    rear(.36, 72,1398, 85,1421, 117,1436)
    rear(.59, 0,1310, 43,1319, 72,1349, 110,1354, 156,1321, 183,1274)
    rear(.4, 46,1327, 60,1365, 84,1378)
    rear(.56, 10,1238, 66,1258, 108,1286, 118,1319)
    rear(.52, 3,1149, 21,1177, 53,1204, 94,1206, 113,1229)
    rear(.57, 3,1157, 47,1128, 67,1090, 75,1043, 99,979, thigh+5,917, thigh,840, thigh-6,784, thigh+10,692, thigh+8,643, patella-13,518, patella,478, ankle+8,421, ankle+4,337, ankle-12,229, ankle-4,156)
    rear(.4, 69,1080, 120,1034, 124,994, thigh+22,961, thigh+36,916)
    rear(.4, thigh-6,785, thigh-24,706, thigh-22,641, patella-12,545)
    rear(.41, patella-7,507, patella+21,483, ankle+21,439, ankle+17,401)
    rear(.47, patella-3,480, ankle-16,427, ankle-21,362, ankle-13,317, ankle+1,278)
  }
  back(.89, -47,1643, -28,1606, -24,1551, -9,1501, -10,1439, 2,1394, 9,1319, -1,1252, 4,1185, -1,1135, -17,1085, -24,1040, 0,983)
  back(.74, 31,1668, 38,1628, 26,1588, 10,1513, 23,1455, 19,1419, 3,1387, -10,1324, 0,1249, 22,1181, 17,1090, 34,1046)
  back(.6, -11,1497, -19,1534, -50,1566, -56,1605, -50,1643, -19,1670, -12,1703)
  back(.5, 10,1513, 34,1547, 55,1562, 64,1618, 43,1663, 16,1681, 6,1710)
  back(.42, -10,1438, -48,1471, -51,1512, -69,1554)
  back(.5, 23,1455, 45,1481, 42,1526, 55,1556)
  back(.44, -25,1556, -13,1594, 6,1614, 7,1653, 35,1674)
}

function signed(xy, sign) {
  return xy.map((v,i) => i%2 ? v : sign*v)
}

// For projection, bin triangles into horizontal strips. Only the outermost
// intersection is used. Barycentrics preserve the anchors as skin morphs.
function projector(g, sex, side) {
  const p = g.attributes.position
  const scale = sex === 'male' ? 1000 : 1000*1719.43/1620
  const vertical = side==='left'||side==='right'
  const sign = side==='back'||side==='right' ? -1 : 1
  const X = i => (vertical?p.getZ(i):p.getX(i))*scale
  const Y = i => p.getY(i)*scale
  const Z = i => (vertical?p.getX(i):p.getZ(i))*scale
  const strips = new Map()
  const bin = y => Math.floor(y/7)
  for (let i=0;i<g.index.count;i+=3) {
    const [a,b,c] = [i,i+1,i+2].map(k=>g.index.getX(k))
    const x=X(a), y=Y(a), z=Z(a)
    const ux=X(b)-x, uy=Y(b)-y, uz=Z(b)-z
    const vx=X(c)-x, vy=Y(c)-y, vz=Z(c)-z
    const det=ux*vy-uy*vx
    if (det*sign*(vertical?-1:1) < .0001) continue
    const left=x+Math.min(0,ux,vx), right=x+Math.max(0,ux,vx)
    const tri={face:i/3,x,y,z,ux,uy,uz,vx,vy,vz,det,left,right}
    const start=bin(y+Math.min(0,uy,vy)), end=bin(y+Math.max(0,uy,vy))
    for(let j=start;j<=end;j++) {
      if(!strips.has(j)) strips.set(j,[])
      strips.get(j).push(tri)
    }
  }
  return (x,y) => {
    let best
    for(const t of strips.get(bin(y))||[]) {
      if(x<t.left||x>t.right) continue
      const dx=x-t.x,dy=y-t.y
      const u=(dx*t.vy-dy*t.vx)/t.det
      const v=(dy*t.ux-dx*t.uy)/t.det
      if(u<0||v<0||u+v>1) continue
      const z=t.z+u*t.uz+v*t.vz
      if(!best||(z-best.z)*sign>0) best={x,y,z,u,v,face:t.face}
    }
    return best
  }
}

// A reproducible sparse geometry signature prevents stale paths from being
// attached to remeshed data. It is not used for authenticity verification.
function signature(g) {
  let text = g.attributes.position.count+'-'+g.index.count
  for(let i=0;i<13;i++) text+='-'+g.index.getX(Math.floor(g.index.count*i/13))
  return text
}

function encode(g, sex, T) {
  const faces={}
  const curves=[]
  const distance = (a,b) => Math.hypot(a.x-b.x,a.y-b.y,a.z-b.z)
  let count=0, dropped=0, splits=0, length=0
  const weave = (tint,gain,xy,side) => {
    if(!faces[side]) faces[side]=projector(g,sex,side)
    const sample=faces[side]
    const points=[]
    for(let i=0;i<xy.length;i+=2) points.push(new T.Vector3(xy[i],xy[i+1],0))
    const curve=new T.CatmullRomCurve3(points,false,'centripetal')
    const samples=Math.ceil(curve.getLength()/.6)
    const groups=[[]]
    let last=null
    for(const {x,y} of curve.getSpacedPoints(samples)) {
      const hit=sample(x,y)
      if(!hit){dropped++;continue}
      if(last&&distance(hit,last)>4){
        groups.push([])
        splits++
      }
      groups.at(-1).push(hit)
      last=hit
    }
    for(const hits of groups) {
      if(hits.length<16)continue
      const packed=[]
      let lengthHere=0,prev=null
      for(const hit of hits) {
        const d=prev?distance(prev,hit):0
        if(prev&&d<2.55) continue
        const {u,v,face}=hit
        const b=Math.round(u*255)
        const c=Math.min(255-b,Math.round(v*255))
        packed.push(face&255,face>>8&255,face>>16&255,b,c)
        prev=hit
        lengthHere+=d
      }
      if(packed.length<30)continue
      curves.push([tint,gain,Buffer.from(packed).toString('base64')])
      count+=packed.length/5
      length+=lengthHere
    }
  }
  draw(sex,weave)
  console.log({sex,lines:curves.length,vertices:count,splits,dropped,lengthMM:Math.round(length)})
  return {signature:signature(g),curves}
}

async function main() {
  const {GLTFLoader} = await dependency('three/addons/loaders/GLTFLoader.js')
  const {MeshoptDecoder} = await dependency('three/addons/libs/meshopt_decoder.module.js')
  const T = await dependency('three')
  const payload = []
  for(const sex of ['female','male']){
    const loader=new GLTFLoader().setMeshoptDecoder(MeshoptDecoder)
    const file=path.join(root,'apps/web/public/models/anatomy-'+sex+'.glb')
    const bytes=fs.readFileSync(file)
    const source=bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength)
    const doc=await loader.parseAsync(source,'')
    const geometry = doc.scene.getObjectByName('skin').geometry
    if(!geometry.morphTargetsRelative||!geometry.morphAttributes.position?.length)
      throw new Error('Missing relative breathing target for '+sex)
    payload.push(encode(geometry,sex,T))
  }
  fs.writeFileSync(output,JSON.stringify(payload)+'\n')
  console.log('Wrote '+fs.statSync(output).size+' bytes.')
}
main().catch(error=>{console.error(error);process.exitCode=1})
