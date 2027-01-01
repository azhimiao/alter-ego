// Compare every accelerated hit to the real Three.js triangle test.
export function compareRays() {
  const st = S.stage,
    atlas = st.panel.atlas,
    p = atlas.picker
  const prior = [atlas.layer, atlas.selected, atlas.root.rotation.y]
  const result = {}
  let build = 0,
    tasks = 0,
    worst = 0
  while (p.pending) {
    const start = performance.now()
    p.warm()
    const ms = performance.now() - start
    build += ms
    worst = Math.max(worst, ms)
    tasks++
  }
  result.warm = { build, tasks, worst }
  for (const layer of ['surface', 'muscle', 'neural', 'visceral']) {
    atlas.changeLayer(layer)
    const meshes = atlas.targets
    const costs = [],
      references = []
    let n = 0,
      hits = 0
    for (let turn = 0; turn < 12; turn++) {
      atlas.root.rotation.y = (Math.PI / 6) * turn
      atlas.root.updateWorldMatrix(true, true)
      for (let i = 0; i < 24; i++) {
        const mesh = meshes[(i + turn * 24) % meshes.length],
          point = st.eye.clone()
        mesh.geometry.boundingBox.getCenter(point)
        mesh.localToWorld(point)
        if (layer === 'surface') {
          // Fallback to 'local' places the room below the headset origin.
          point.y = st.room.position.y + 0.2 + 0.061 * i
          point.x = st.room.position.x + 0.07 * Math.sin(turn + i)
        }
        aim(point.x, point.y, point.z)
        st.aim(S.session.fakeFrame, S.session.inputSources[0])
        let start = performance.now()
        const ref = st.ray.intersectObjects(meshes, false)[0]
        references.push(performance.now() - start)
        start = performance.now()
        const found = p.nearest(st.ray, meshes)
        costs.push(performance.now() - start)
        if (found?.object !== ref?.object || found?.distance !== ref?.distance) {
          throw Error(
            'ray mismatch ' +
              i +
              ' ' +
              layer +
              ' ' +
              turn +
              ' ' +
              found?.object.name +
              ' ' +
              ref?.object.name,
          )
        }
        if (found) hits++
        n++
        if (meshes.some((m) => m.geometry.drawRange.count !== Infinity || m.geometry.drawRange.start !== 0))
          throw Error('draw range')
      }
    }
    references.sort((a, b) => a - b)
    costs.sort((a, b) => a - b)
    result[layer] = {
      n,
      hits,
      referenceP95: references[Math.floor(n * 0.95)],
      optimizedP95: costs[Math.floor(n * 0.95)],
    }
  }
  atlas.changeLayer(prior[0])
  atlas.selected = prior[1]
  atlas.root.rotation.y = prior[2]
  atlas.refresh()
  atlas.root.updateWorldMatrix(true, true)
  return result
}
