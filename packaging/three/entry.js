// The part of three.js that the walkthrough in NutaFlow 3D uses (flow-game.js), bundled into one file so the
// app works offline. To update it, in an empty folder:
//   npm install three@0.188.0 esbuild
//   cp <repo>/packaging/three/entry.js .
//   npx esbuild entry.js --bundle --minify --format=esm --legal-comments=none \
//     --banner:js="/* three.js 0.188.0, MIT License, see licenses/three.txt */" \
//     --outfile=<repo>/desktop/src/nutaflow_desktop/static/three.min.js
export {
  AdditiveBlending, BoxGeometry, BufferAttribute, BufferGeometry, CanvasTexture, CircleGeometry, Color,
  DirectionalLight, DoubleSide, Fog, Group, HalfFloatType, HemisphereLight, IcosahedronGeometry, InstancedBufferAttribute,
  InstancedMesh, LineBasicMaterial, LineSegments, MathUtils, Matrix4, Mesh, MeshBasicMaterial, MeshStandardMaterial,
  NeutralToneMapping, Object3D, OctahedronGeometry, PerspectiveCamera, PlaneGeometry, PointLight, Quaternion, Scene,
  ShaderMaterial, SphereGeometry, Sprite, SpriteMaterial, SRGBColorSpace, TorusGeometry, Vector2, Vector3,
  WebGLRenderer, WebGLRenderTarget, WireframeGeometry
} from 'three'
export { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js'
export { RenderPass } from 'three/addons/postprocessing/RenderPass.js'
export { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js'
export { OutputPass } from 'three/addons/postprocessing/OutputPass.js'
export { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js'
