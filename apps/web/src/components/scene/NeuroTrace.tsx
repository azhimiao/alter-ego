import * as T from 'three'
import { useEffect, useMemo } from 'react'
import { useThree } from '@react-three/fiber'
import { byKey, anchors } from '@/lib/atlas'
import type { Tissue } from './shading'

// Screen-space outline around the selected surface. No diameter is changed
// in the source, the ray tests, the spatial anchors or the cutting plane.
export function NeuroTrace({ parts, focus }: { parts: Tissue[]; focus: string }) {
  const { size } = useThree()
  const glow = useMemo(() => {
    const result = new T.Group()
    const included = anchors[focus]?.meshes || []
    for (const t of parts) {
      if (byKey[t.name]?.system !== 'nerves' || !included.includes(t.name)) continue
      for (const [width, alpha, hex] of [
        [4.8, 0.2, 0x1594e6],
        [1.7, 0.94, 0x0068a1],
      ]) {
        const outline = new T.ShaderMaterial({
          uniforms: {
            pixel: { value: new T.Vector2() },
            stroke: { value: width },
            ink: { value: new T.Color(hex) },
            a: { value: alpha },
          },
          transparent: true,
          depthWrite: false,
          depthTest: false,
          side: T.BackSide,
          toneMapped: false,
          vertexShader: `
            uniform vec2 pixel;
            uniform float stroke;
            #include <common>
            #include <morphtarget_pars_vertex>
            void main(){
              #include <morphinstance_vertex>
              #include <begin_vertex>
              #include <morphtarget_vertex>
              vec4 p=projectionMatrix * modelViewMatrix * vec4(transformed,1.);
              vec2 n=(normalMatrix * normal).xy;
              p.xy+=p.w*pixel*stroke*n/max(.16,length(n));
              gl_Position=p;
            }`,
          fragmentShader: `
            uniform vec3 ink;
            uniform float a;
            void main(){
              gl_FragColor=vec4(ink,a);
              #include <colorspace_fragment>
            }`,
        })
        const mesh = new T.Mesh(t.mesh.geometry, outline)
        if (t.mesh.morphTargetInfluences) mesh.morphTargetInfluences = t.mesh.morphTargetInfluences
        mesh.renderOrder = width > 3 ? 6 : 7
        mesh.raycast = () => {}
        result.add(mesh)
      }
    }
    return result
  }, [parts, focus])
  useEffect(
    () => () => {
      for (const m of glow.children) (m as T.Mesh<T.BufferGeometry, T.ShaderMaterial>).material.dispose()
    },
    [glow],
  )
  for (const m of glow.children)
    (m as T.Mesh<T.BufferGeometry, T.ShaderMaterial>).material.uniforms.pixel.value.set(
      2 / Math.max(1, size.width),
      2 / Math.max(1, size.height),
    )
  return <primitive object={glow} dispose={null} />
}
