'use client'
import { useMemo, useRef, useEffect } from 'react'
import { useFrame } from '@react-three/fiber'
import * as T from 'three'
import { soft } from './Platform'
import type { Shape } from '@/lib/atlas'
import { bodyHeight, pointOf } from '@/lib/atlas'

/** Gallery lighting, separate from selectable meshes and anatomical systems. */
export function Signals({
  shape,
  pulse = 72,
  reduced = false,
}: {
  shape: Shape
  pulse?: number
  reduced?: boolean
}) {
  const heart = pointOf('heart', shape.sex)
  const h = bodyHeight(shape.sex)
  const p = new T.Vector3(heart?.[0] || 0.043, heart?.[1] || h * 0.73, (heart?.[2] || 0.04) + 0.02)
  const pool = useRef<T.Group>(null),
    core = useRef<T.Group>(null)
  const particles = useMemo(() => {
    // A deterministic field avoids a jump when switching between layers.
    let seed = 187
    const random = () => (seed = (1664525 * seed + 1013904223) >>> 0) / 4294967296
    const coords = [],
      colors = []
    for (let i = 0; i < 122; i++) {
      const angle = random() * Math.PI * 2,
        r = 0.277 + random() * 0.29
      coords.push(Math.cos(angle) * r, (0.06 + Math.sqrt(random()) * 0.983) * h, Math.sin(angle) * r)
      const t = random()
      colors.push(...(t > 0.68 ? [1, 0.76, 0.45] : t > 0.46 ? [0.41, 0.9, 1] : [1, 1, 0.99]))
    }
    const g = new T.BufferGeometry()
    g.setAttribute('position', new T.Float32BufferAttribute(coords, 3))
    g.setAttribute('color', new T.Float32BufferAttribute(colors, 3))
    return g
  }, [h])
  const lines = useMemo(() => {
    const coords = [],
      colors = []
    for (let i = 0; i < 3; i++) {
      const r = 0.33 + 0.075 * i,
        phi = i === 0 ? -0.51 : i === 1 ? 0.34 : -0.18
      for (let j = 0; j <= 160; j++) {
        const t = j / 160
        const a = t * 4.18 + 0.45 + i * 2.7
        const f = Math.sin(t * Math.PI) ** 1.7 * 0.66
        coords.push(
          r * Math.cos(a),
          Math.sin(a) * 0.08 + Math.cos(a) * Math.sin(phi) * r + (i === 0 ? -0.03 : i === 1 ? 0.033 : -0.11),
          r * 0.67 * Math.sin(a),
        )
        colors.push(...(i === 1 ? [1, 0.83, 0.49, f] : [0.85, 0.97, 1, f]))
      }
    }
    const g = new T.BufferGeometry()
    g.setAttribute('position', new T.Float32BufferAttribute(coords, 3))
    g.setAttribute('color', new T.Float32BufferAttribute(colors, 4))
    return new T.Line(
      g,
      new T.LineBasicMaterial({
        transparent: true,
        depthWrite: false,
        vertexColors: true,
        toneMapped: false,
      }),
    )
  }, [])
  useEffect(
    () => () => {
      lines.geometry.dispose()
      lines.material.dispose()
    },
    [lines],
  )
  useEffect(() => () => particles.dispose(), [particles])
  const track = useRef<T.Group>(null)
  useFrame(({ clock }) => {
    const t = reduced ? 0.16 : clock.elapsedTime
    const phase = ((t * T.MathUtils.clamp(pulse, 32, 185)) / 60) % 1
    const beat = reduced
      ? 0.45
      : Math.exp(-Math.pow((phase - 0.16) * 13, 2)) + 0.35 * Math.exp(-Math.pow((phase - 0.38) * 18, 2))
    core.current?.scale.setScalar(0.93 + beat * 0.32)
    if (pool.current) {
      pool.current.rotation.y = t * 0.034
      pool.current.position.y = Math.sin(t * 0.62) * 0.012
    }
    if (track.current) track.current.rotation.y = -0.11 + Math.sin(t * 0.36) * 0.12
  })
  return (
    <>
      <group ref={pool}>
        <points geometry={particles} renderOrder={5}>
          <pointsMaterial
            size={0.016}
            vertexColors
            map={soft()}
            transparent
            depthWrite={false}
            opacity={0.91}
            toneMapped={false}
          />
        </points>
      </group>
      <group ref={track} position-y={p.y}>
        <primitive object={lines} renderOrder={5} />
      </group>
      <group position={p} ref={core}>
        {[
          [0.246, '#fb872c', 0.55],
          [0.114, '#ffb330', 0.73],
          [0.055, '#fff1aa', 0.91],
          [0.024, '#ffffef', 1],
        ].map(([r, c, a]) => (
          <sprite key={r} renderOrder={7} scale={Number(r)}>
            <spriteMaterial
              color={c as string}
              transparent
              map={soft()}
              depthWrite={false}
              depthTest={false}
              opacity={Number(a)}
              toneMapped={false}
            />
          </sprite>
        ))}
      </group>
    </>
  )
}
