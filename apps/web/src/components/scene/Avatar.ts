import * as T from 'three'
import { useMemo, useEffect } from 'react'
import type { AnatomyView, Shape } from '@/lib/atlas'
import type { Tissue } from './shading'
import { fitSurface } from './fitMesh'
import { bindAvatar } from './rig'
import { refineSurface } from './finish'

export type Rig = ReturnType<typeof bindAvatar> & { finish: ReturnType<typeof refineSurface> }
export const dressed = (v: AnatomyView) =>
  v.layer === 'surface' && !v.systems.length && !v.split && !v.isolate && !v.picking

/** The reference tissues are never scaled to a photograph. Bind a separate
 * display suit, and keep the rest pose and original vertex order for picking. */
export function useAvatar(parts: Tissue[], shape: Shape, active: boolean, enabled: boolean) {
  const input = JSON.stringify(shape)
  const skin = parts.find((x) => x.name === 'skin')
  const fitted = useMemo(() => {
    if (!skin || !enabled) return null
    const state = JSON.parse(input) as Shape
    const ref = skin.mesh.geometry
    const fit = fitSurface(ref, state.sex, state.sections || [], state.build, state.posture)
    const copy = skin.mesh.clone(false)
    copy.geometry = fit.geometry
    const bound = bindAvatar(copy, state.sex, fit.project, ref)
    fit.geometry.dispose()
    // A distinct shader and material allow the suit to have a detailed finish
    // without changing reference tissue appearance in anatomical mode.
    const fabric = skin.material.clone()
    fabric.onBeforeCompile = skin.material.onBeforeCompile
    fabric.customProgramCacheKey = skin.material.customProgramCacheKey
    bound.mesh.material = fabric
    const finish = refineSurface(bound.mesh, ref)
    const suit = { ...skin, mesh: bound.mesh, material: bound.mesh.material as T.MeshStandardMaterial }
    return { bound: { ...bound, finish }, suit }
  }, [skin, input, enabled])
  const list = useMemo(() => {
    if (!active || !fitted) return parts
    return parts.map((x) => (x === skin ? fitted.suit : x))
  }, [active, parts, skin, fitted])
  useEffect(
    () => () => {
      if (fitted) {
        fitted.bound.finish.dispose()
        fitted.suit.material.dispose()
        fitted.bound.dispose()
      }
    },
    [fitted],
  )
  return { parts: list, rig: active ? fitted?.bound : undefined }
}

export function restPoint(hit: T.Intersection, rig?: Rig) {
  return rig ? rig.pick(hit) : hit.object.worldToLocal(hit.point.clone())
}
