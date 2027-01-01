import { Raycaster, Triangle, Vector3 } from 'three'

// Shoot a short perpendicular ray at an actual triangle of an isolated nerve.
// The original geometry must be hittable, but the display stroke must not be.
function probeNerve(atlas, target, stroke, row) {
  const { index, attributes } = target.geometry
  const triangle = new Triangle()
  const ray = new Raycaster()
  const count = index ? index.count : attributes.position.count
  const vertex = (v, i) =>
    target.localToWorld(v.fromBufferAttribute(attributes.position, index ? index.getX(i) : i))
  for (let i = 0; i < count; i += 3) {
    vertex(triangle.a, i)
    vertex(triangle.b, i + 1)
    vertex(triangle.c, i + 2)
    if (triangle.getArea() <= 1e-12) continue
    const normal = triangle.getNormal(new Vector3())
    const point = triangle.getMidpoint(new Vector3())
    ray.set(point.addScaledVector(normal, 0.01), normal.negate())
    ray.far = 0.02
    if (ray.intersectObject(stroke, false).length) throw Error('Contour entered picker')
    if (atlas.pick(ray) && atlas.selected === row && atlas.mark.visible) return
  }
  throw Error('Could not pick original nerve surface ' + row.label)
}

// Exercise the actual catalog and picker, not duplicated fixture coordinates.
export function audit() {
  const a = S.stage.panel.atlas
  const measurements = {}
  const prior = [a.layer, a.selected, a.root.rotation.y]
  if (!a.nervesLoaded || !a.extensionsLoaded) throw Error('Missing nerve sets')
  for (const layer of ['surface', 'muscle', 'neural', 'visceral']) {
    a.changeLayer(layer)
    const list = a.list
    const count = (measurements[layer] = {
      meshes: a.targets.length,
      labels: list.length,
      isolated: 0,
      enlarged: 0,
      points: 0,
      mirrored: 0,
      outlined: 0,
    })
    if (!list.length || !a.targets.length) throw Error('Empty ' + layer)
    for (let i = 0; i < list.length; i++) {
      const row = list[i]
      a.selectAt(i)
      if (a.selected !== row || !a.selected[a.sex]) throw Error('Select ' + row.label)
      if (!a.targets.every((m) => m.visible)) throw Error('Picked a hidden mesh')
      if (a.detail) {
        const { transform, factor, label } = a.detail
        if (!transform.elements.every(Number.isFinite) || factor <= 1 || factor > 24)
          throw Error('Scale ' + label)
        if (row.mirrored && !label.includes('镜像')) throw Error('Missing mirror label ' + label)
        count.enlarged++
      }
      if (a.canIsolate) {
        a.isolated = true
        a.refresh()
        if (!a.targets.length || !a.targets.every((m) => m.visible && row.meshes.includes(m.name)))
          throw Error('Isolation ' + row.label)
        count.isolated++
        if (row.system === 'nerves') {
          for (const target of [...a.targets]) {
            const trace = a.parts.get(target)?.stroke
            if (
              !trace?.visible ||
              trace.parent !== target ||
              trace.geometry !== target.geometry ||
              !trace.material.depthTest ||
              trace.material.depthWrite
            )
              throw Error('Invalid contour ' + row.label)
            if (trace.morphTargetInfluences !== target.morphTargetInfluences)
              throw Error('Contour morph ' + row.label)
            if (a.detail && trace.material !== a.detail.ink)
              throw Error('Missing contour on magnified copy')
            probeNerve(a, target, trace, row)
            count.outlined++
          }
          if (!a.note.includes('粗细')) throw Error('Missing contour disclaimer')
        }
        if (row.mirrored) {
          if (!a.description.includes('镜像') || !a.note.includes('镜像'))
            throw Error('Missing mirror warning ' + row.label)
          count.mirrored++
        }
        a.isolated = false
        a.refresh()
        if (a.targets.length !== count.meshes) throw Error('Restore ' + row.label)
      }
      if (a.mark.visible) count.points++
      if (row.system === 'joints' && (!a.mark.visible || a.canIsolate)) throw Error('Joint ' + row.label)
    }
  }
  a.changeLayer(prior[0])
  a.selected = prior[1]
  a.root.rotation.y = prior[2]
  a.refresh()
  a.root.updateWorldMatrix(true, true)
  return measurements
}

// Catch GPU-resource leaks or double disposal when stroke, surface, and
// magnified copy share geometry. The end event is delivered synchronously.
export async function exitAndCheck() {
  const stage = S.stage
  const resources = new Map()
  function record(resource) {
    if (!resource || resources.has(resource)) return
    resources.set(resource, 0)
    resource.addEventListener('dispose', () => resources.set(resource, resources.get(resource) + 1))
  }
  stage.scene.traverse((o) => {
    if (o.isMesh) record(o.geometry)
    if (o.isMesh || o.isSprite) {
      for (const m of Array.isArray(o.material) ? o.material : [o.material]) {
        record(m)
        record(m.map)
      }
    }
  })
  const exits = S.exits
  await S.session.end()
  S.quit()
  S.quit()
  if (S.exits !== exits + 1 || S.session.cb || stage.scene.children.length || stage.panel.atlas)
    throw Error('XR session cleanup')
  for (const [k, n] of resources) if (n !== 1) throw Error('Disposed ' + k.type + ' ' + n + ' times')
  return resources.size
}
