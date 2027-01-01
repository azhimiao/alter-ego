'use client'
import * as T from 'three'
import { useMemo, useRef } from 'react'
import { useFrame } from '@react-three/fiber'

function discTexture(shadow = false) {
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = 192
  const ctx = canvas.getContext('2d')!
  const g = ctx.createRadialGradient(96, 96, 0, 96, 96, 96)
  g.addColorStop(0, shadow ? 'rgba(8,35,59,0.75)' : 'rgba(255,255,255,1)')
  g.addColorStop(0.28, shadow ? 'rgba(12,46,61,0.45)' : 'rgba(255,255,255,0.46)')
  g.addColorStop(0.65, shadow ? 'rgba(10,49,70,0.18)' : 'rgba(255,255,255,0.075)')
  g.addColorStop(1, 'rgba(255,255,255,0)')
  ctx.fillStyle = g
  ctx.fillRect(0, 0, 192, 192)
  return new T.CanvasTexture(canvas)
}
let blur: T.CanvasTexture | undefined, shade: T.CanvasTexture | undefined
export const soft = () => blur ?? (blur = discTexture())
export const shadow = () => shade ?? (shade = discTexture(true))

export function Platform({
  gold = false,
  small = false,
  still = false,
}: {
  gold?: boolean
  small?: boolean
  still?: boolean
}) {
  const ticks = useMemo(() => {
    const pts = []
    for (let i = 0; i < 180; i++) {
      if (i % 45 < 3) continue
      const t = (i * Math.PI) / 90
      const r = i % 15 === 0 ? 0.61 : i % 5 === 0 ? 0.599 : 0.589
      pts.push(0.58 * Math.sin(t), 0.003, 0.58 * Math.cos(t), r * Math.sin(t), 0.003, r * Math.cos(t))
    }
    const g = new T.BufferGeometry()
    g.setAttribute('position', new T.Float32BufferAttribute(pts, 3))
    return g
  }, [])
  const accent = gold ? '#f8b54f' : '#23abe6'
  const rot = useRef<T.Group>(null)
  useFrame(({ clock }) => {
    if (rot.current && !still) rot.current.rotation.y = clock.elapsedTime * 0.034
  })
  return (
    <group position={[0, -0.011, 0]} scale={small ? 0.59 : 0.786}>
      <mesh rotation-x={-Math.PI / 2} position-y={-0.038}>
        <planeGeometry args={[1.76, 1.49]} />
        <meshBasicMaterial map={shadow()} transparent opacity={0.64} depthWrite={false} />
      </mesh>
      <mesh position-y={-0.02}>
        <cylinderGeometry args={[0.546, 0.571, 0.035, 112]} />
        <meshStandardMaterial color={gold ? '#d1b58f' : '#87a7be'} metalness={0.48} roughness={0.21} />
      </mesh>
      <mesh rotation-x={-Math.PI / 2}>
        <circleGeometry args={[0.544, 112]} />
        <meshStandardMaterial color={gold ? '#ffeacc' : '#d3e6ed'} metalness={0.36} roughness={0.31} />
      </mesh>
      {[0.373, 0.438, 0.471, 0.505, 0.538, 0.565, 0.619, 0.705].map((r, i) => (
        <mesh key={i} rotation-x={-Math.PI / 2} position-y={i === 5 ? -0.015 : 0.002}>
          <ringGeometry args={[r, r + ([1, 4, 5].includes(i) ? 0.008 : 0.0025), 120]} />
          <meshBasicMaterial
            color={[1, 2, 4].includes(i) ? '#ffffff' : accent}
            toneMapped={false}
            transparent
            opacity={i === 7 ? 0.34 : 0.93}
            depthWrite={false}
          />
        </mesh>
      ))}
      <group ref={rot}>
        <lineSegments geometry={ticks}>
          <lineBasicMaterial color={gold ? '#be7a32' : '#5387a4'} transparent opacity={0.76} />
        </lineSegments>
        {[0, 1, 2, 3].map((i) => (
          <mesh
            key={i}
            rotation={[-Math.PI / 2, 0, (i * Math.PI) / 2] as [number, number, number]}
            position-y={0.004}
          >
            <ringGeometry args={[0.625, 0.632, 24, 1, 0.15, 0.54]} />
            <meshBasicMaterial color="white" transparent opacity={0.95} />
          </mesh>
        ))}
      </group>
      {[-1, 1].map((sign) => (
        <mesh key={sign} rotation-x={-Math.PI / 2} position={[sign * 0.145, 0.007, 0.021]}>
          <planeGeometry args={[0.3, 0.36]} />
          <meshBasicMaterial map={shadow()} transparent opacity={0.72} depthWrite={false} />
        </mesh>
      ))}
      <mesh rotation-x={-Math.PI / 2} position={[0, 0.005, 0.01]}>
        <planeGeometry args={[1.03, 0.51]} />
        <meshBasicMaterial map={shadow()} transparent opacity={0.49} depthWrite={false} />
      </mesh>
    </group>
  )
}

export function Hotspot({
  point,
  colour,
  amount,
  pulse = 72,
  animate = true,
  follow,
}: {
  point: T.Vector3
  colour: string
  amount: number
  pulse?: number
  animate?: boolean
  follow?: (out: T.Vector3) => T.Vector3
}) {
  const ref = useRef<T.Group>(null)
  const q = useMemo(() => new T.Quaternion(), [])
  useFrame(({ clock, camera }) => {
    const g = ref.current
    if (!g || !g.parent) return
    if (follow) follow(g.position)
    g.parent.getWorldQuaternion(q)
    g.quaternion.copy(q.invert()).multiply(camera.quaternion)
    const phase = animate ? ((clock.elapsedTime * pulse) / 60) % 1 : 0
    g.scale.setScalar(amount * (1 + 0.074 * Math.pow(Math.sin(phase * Math.PI), 8)))
  })
  return (
    <group position={point} ref={ref}>
      <mesh renderOrder={14}>
        <circleGeometry args={[0.012, 40]} />
        <meshBasicMaterial
          color="#fffff4"
          toneMapped={false}
          transparent
          opacity={0.98}
          depthTest={false}
          depthWrite={false}
        />
      </mesh>
      <mesh renderOrder={11}>
        <sphereGeometry args={[0.031, 24, 16]} />
        <meshBasicMaterial
          color={colour}
          transparent
          toneMapped={false}
          opacity={0.46}
          depthTest={false}
          depthWrite={false}
        />
      </mesh>
      <sprite renderOrder={10} scale={[0.23, 0.23, 0.23]}>
        <spriteMaterial
          color={colour}
          map={soft()}
          toneMapped={false}
          transparent
          depthTest={false}
          depthWrite={false}
          opacity={0.96}
        />
      </sprite>
      {[0.022, 0.049, 0.063].map((r, i) => (
        <mesh key={r} renderOrder={12}>
          <ringGeometry args={[r, r + (i === 1 ? 0.0024 : 0.0014), 72]} />
          <meshBasicMaterial
            color={i === 2 ? colour : '#fff8dc'}
            transparent
            opacity={i === 2 ? 0.9 : 0.94}
            side={T.DoubleSide}
            depthTest={false}
            depthWrite={false}
            toneMapped={false}
          />
        </mesh>
      ))}
    </group>
  )
}
