import * as T from 'three'
import { GLTFExporter } from 'three/addons/exporters/GLTFExporter.js'
import { bodyHeight, type Shape } from '@/lib/atlas'
import { loadSkin } from './shading'
import { fitSurface } from './fitMesh'
import { bindAvatar } from './rig'

/** Static rest pose with weights and breathing morph. No source photos, journal
 * data, organ geometry, or linkage to a profile are included in the GLB. */
export async function saveBody(shape: Shape) {
  const src = (await loadSkin(shape.sex)).find((m) => m.name === 'skin')
  if (!src) throw new Error('找不到参考体表。')
  const fitted = fitSurface(src.geometry, shape.sex, shape.sections || [], shape.build, shape.posture)
  // glTF ignores transforms above skinned meshes. Bake height into the
  // coordinates, morph displacements and bind pose in one unit system.
  const scale = shape.height ? shape.height / 100 / bodyHeight(shape.sex) : 1
  if (scale !== 1) {
    for (const a of [
      fitted.geometry.getAttribute('position'),
      ...(fitted.geometry.morphAttributes.position || []),
    ]) {
      for (let i = 0; i < a.count; i++) a.setXYZ(i, a.getX(i) * scale, a.getY(i) * scale, a.getZ(i) * scale)
    }
    fitted.geometry.computeBoundingSphere()
    fitted.geometry.computeBoundingBox()
  }
  const material = new T.MeshStandardMaterial({
    color: '#a9afc3',
    metalness: 0.28,
    roughness: 0.35,
    vertexColors: !!fitted.geometry.attributes.color,
  })
  const stand = new T.Mesh(fitted.geometry, material)
  stand.name = 'ALTER EGO - Suit'
  stand.morphTargetDictionary = src.morphTargetDictionary
  const rig = bindAvatar(stand, shape.sex, (p) => fitted.project(p).multiplyScalar(scale), src.geometry)
  try {
    // Flatten normalised GLB attributes for viewers without quantisation support.
    const geo = rig.mesh.geometry
    for (const k of ['normal', 'position', 'color']) {
      const a = geo.getAttribute(k)
      if (!a) continue
      const count = a.itemSize
      const result = new Float32Array(count * a.count)
      for (let i = 0; i < a.count; i++) {
        result[i * count] = a.getX(i)
        result[i * count + 1] = a.getY(i)
        result[i * count + 2] = a.getZ(i)
        if (count === 4) result[i * count + 3] = a.getW(i)
      }
      geo.setAttribute(k, new T.BufferAttribute(result, count))
    }
    const body = rig.mesh
    body.userData = {
      title: 'ALTER EGO · 着装分身外形',
      purpose: 'Illustrative clothed avatar. Not a scan or a clinical measurement.',
      license: 'CC BY-SA 4.0 · https://creativecommons.org/licenses/by-sa/4.0/',
      attribution: [
        'Anatomy: BodyParts3D © The Database Center for Life Science (CC BY 4.0). Female organs: Human Reference Atlas 3D Reference Organs, HuBMAP (CC BY 4.0). Female body: MakeHuman (CC0). Modified by open-anatomy-3d (CC BY 4.0).',
        'https://github.com/MervinR07/open-anatomy-3d',
        'BodyParts3D, Copyright© 2008 ライフサイエンス統合データベースセンター licensed by CC表示－継承2.1 日本',
        'ALTER EGO · clothed surface adaptation, breathing morph, silhouette fitting, rig and skinning',
      ],
    }
    body.updateMatrixWorld(true)
    const bytes = await new GLTFExporter().parseAsync(body, { binary: true, onlyVisible: false })
    if (!(bytes instanceof ArrayBuffer)) throw new Error('未能创建二进制三维文件。')
    const url = URL.createObjectURL(new Blob([bytes], { type: 'model/gltf-binary' }))
    const a = document.createElement('a')
    a.href = url
    a.download = 'ALTER-EGO-Avatar.glb'
    a.click()
    setTimeout(() => URL.revokeObjectURL(url), 30000)
  } finally {
    rig.dispose()
    fitted.geometry.dispose()
    material.dispose()
  }
}
