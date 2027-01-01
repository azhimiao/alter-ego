import * as THREE from 'three'

/** Project a narrow contour separately for each eye. A fixed angular offset
 * scales with the eye's projection, not with the whole stereo framebuffer.
 * Respect opaque occluders and leave depth and picking to the original mesh. */
export function nerveInk() {
  return new THREE.ShaderMaterial({
    side: THREE.BackSide,
    toneMapped: false,
    depthTest: true,
    depthWrite: false,
    uniforms: { ink: { value: new THREE.Color(0x00558b) } },
    vertexShader: `
      #include <common>
      #include <morphtarget_pars_vertex>
      void main() {
        #include <morphinstance_vertex>
        #include <begin_vertex>
        #include <morphtarget_vertex>
        vec4 p = projectionMatrix * modelViewMatrix * vec4(transformed, 1.);
        vec2 n = (normalMatrix * normal).xy;
        vec2 focal = vec2(projectionMatrix[0][0], projectionMatrix[1][1]);
        p.xy += p.w * focal * .00165 * n / max(.16, length(n));
        gl_Position = p;
      }
    `,
    fragmentShader: `
      uniform vec3 ink;
      void main() {
        gl_FragColor = vec4(ink, 1.);
        #include <colorspace_fragment>
      }
    `,
  })
}

export function attachStroke(source: THREE.Mesh, ink: THREE.ShaderMaterial) {
  const stroke = new THREE.Mesh(source.geometry, ink)
  stroke.morphTargetInfluences = source.morphTargetInfluences
  stroke.raycast = () => {}
  stroke.renderOrder = 2
  source.add(stroke)
  return stroke
}
