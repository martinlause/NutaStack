// The part of three.js that the walkthrough in NutaFlow 3D uses (flow-game.js, flow-drive.js and their modules), bundled into one file so the
// app works offline. To update it, in an empty folder:
//   npm install three@0.188.0 esbuild
//   cp <repo>/packaging/three/entry.js .
//   npx esbuild entry.js --bundle --minify --format=esm --legal-comments=none \
//     --banner:js="/* three.js 0.188.0, MIT License, see licenses/three.txt */" \
//     --outfile=<repo>/desktop/src/nutaflow_desktop/static/three.min.js
export {
  AdditiveBlending, BackSide, BoxGeometry, BufferAttribute, BufferGeometry, CanvasTexture, CircleGeometry, Color,
  ConeGeometry, CylinderGeometry, DataTexture, DataUtils, DirectionalLight, DoubleSide, ExtrudeGeometry, Fog, Group, HalfFloatType, HemisphereLight,
  IcosahedronGeometry, InstancedBufferAttribute, InstancedMesh, LinearFilter, LineBasicMaterial, LineSegments, MathUtils, Matrix4, Mesh,
  MeshBasicMaterial, MeshPhysicalMaterial, MeshStandardMaterial, NeutralToneMapping, Object3D, OctahedronGeometry, PerspectiveCamera,
  PlaneGeometry, PMREMGenerator, PointLight, Points, Quaternion, RingGeometry, Scene, ShaderMaterial, Shape, SphereGeometry, Sprite, SpriteMaterial,
  SRGBColorSpace, TorusGeometry, Vector2, Vector3, Vector4, WebGLRenderer, WebGLRenderTarget, WireframeGeometry
} from 'three'
export { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js'
export { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js'
export { RenderPass } from 'three/addons/postprocessing/RenderPass.js'
export { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js'
export { OutputPass } from 'three/addons/postprocessing/OutputPass.js'
export { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js'
