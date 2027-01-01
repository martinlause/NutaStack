// The glider of the packet: a racer for the trench. Its many parts are joined, so each copy costs only three draw calls.
import * as T from './three.min.js'
import { join, cuboid } from './flow-city.js'

const pi = Math.PI
// A flat part with soft edges, drawn from above: x to the right, y towards the tail. `depth` is its thickness downwards.
function plate(points,depth,bevel=.05){
  const shape = new T.Shape()
  points.forEach(([x,y],i)=>i?shape.lineTo(x,y):shape.moveTo(x,y))
  return new T.ExtrudeGeometry(shape,{depth,bevelEnabled:true,bevelSize:bevel,bevelThickness:bevel,bevelSegments:2}).rotateX(pi/2)
}
const flip = points => points.map(([x,y])=>[-x,y]).reverse()
const both = (points,side) => side>0?points:flip(points)

// Joints between the plates, a number on the wings, stripes and carbon, as a shader that knows the place on the hull
const LINE = (d,w=.012) => `smoothstep(${w},${(w*.35).toFixed(4)},abs(${d}))`
function lacquer(color,stripe){
  const material = new T.MeshPhysicalMaterial({color,roughness:.34,metalness:.28,clearcoat:1,clearcoatRoughness:.06,envMapIntensity:1.5})
  material.onBeforeCompile = shader => {
    shader.uniforms.stripe = {value:new T.Color(stripe)}
    shader.vertexShader = 'varying vec3 vRaw;\n'+shader.vertexShader.replace('#include <begin_vertex>','#include <begin_vertex>\nvRaw=position;')
    shader.fragmentShader = 'uniform vec3 stripe;varying vec3 vRaw;\n'+shader.fragmentShader.replace('#include <color_fragment>',`
      float ax=abs(vRaw.x),z=vRaw.z;
      float cut=max(${LINE('z-.62-ax*.16')}*step(.9,ax),${LINE('ax-1.72')}*step(.3,z));
      cut=max(cut,max(${LINE('z+1.15')},${LINE('z+.28')})*step(ax,.9));
      cut=max(cut,${LINE('ax-.34+(z+2.9)*-.06')}*step(z,-.9));
      cut=max(cut,${LINE('z-1.12-ax*.16')}*step(1.72,ax));
      // One broad stripe across each wing and a thin one beside it
      float way=z*.92-ax*.52;
      float mark=smoothstep(.012,0.,abs(way+.30)-.17)+smoothstep(.012,0.,abs(way+.02)-.035);
      mark*=step(.95,ax);
      mark=max(mark,smoothstep(.012,0.,ax-.11-(z+3.4)*.02)*step(z,-1.3));
      float weave=.65+.7*step(.5,fract((vRaw.x+z)*16.))*step(.5,fract((vRaw.x-z)*16.));
      diffuseColor.rgb=mix(diffuseColor.rgb,stripe,clamp(mark,0.,1.));
      diffuseColor.rgb=mix(diffuseColor.rgb,vec3(.014,.016,.02)*weave,step(vRaw.y,-.03)*.95);
      diffuseColor.rgb*=1.-.85*cut;`)
  }
  material.customProgramCacheKey = () => 'glider'
  return material
}
const trim = new T.MeshStandardMaterial({vertexColors:true,roughness:.38,metalness:.62,envMapIntensity:1.3})
const lit = new T.MeshBasicMaterial({vertexColors:true})

/** One glider. `jet` is the colour of its lights, `stripe` that of its marks. The engines lie at ENGINES, seen from behind. */
export const ENGINE = {x:1.04,y:.1,z:2.02}
export function buildGlider({color='#eef1f2',stripe='#ff7a1a',jet='#6ff0e0'}={}){
  const group = new T.Group(), steel = '#4a535c', dark = '#171b20', black = '#0b0d10'
  const skin = [], parts = [], lamps = []
  // Fuselage: a long nose that gets narrower in two steps, with shoulders beside the seat
  skin.push([plate([[-.10,-3.7],[.10,-3.7],[.30,-2.7],[.50,-1.2],[.78,-.55],[.84,1.55],[-.84,1.55],[-.78,-.55],[-.50,-1.2],[-.30,-2.7]],.17,.1),0,0,.16,0])
  skin.push([plate([[-.07,-3.1],[.07,-3.1],[.24,-2.1],[.30,-1.05],[-.30,-1.05],[-.24,-2.1]],.10,.06),0,0,.33,0])
  for(const s of [-1,1]){
    // Shoulders, main wing, small wings at the nose, fins that lean outwards
    skin.push([plate(both([[.5,-.85],[.78,-.55],[.84,1.5],[.58,1.5]],s),.16,.07),0,0,.44,0])
    skin.push([plate(both([[.8,-.75],[1.25,-.55],[2.5,.62],[2.72,1.02],[2.72,1.62],[2.34,1.5],[1.5,1.22],[.8,1.3]],s),.09,.06),0,0,.10,0])
    skin.push([plate(both([[.3,-2.45],[1.02,-1.95],[1.02,-1.72],[.42,-1.8]],s),.04,.03),0,0,.12,0])
    skin.push([plate([[-.42,-.34],[.20,-.26],[.44,.34],[-.14,.34]],.05,.03).rotateZ(pi/2).rotateX(-pi/2),0,s*.78,.86,1.16,0,0,s*-.34])
    // Engines: a pod with an intake in front, rings and petals around the nozzle
    const x = s*ENGINE.x, y = ENGINE.y
    skin.push([new T.CylinderGeometry(.43,.38,1.5,20).rotateX(pi/2),0,x,y,.72],[new T.TorusGeometry(.385,.055,8,22),0,x,y,-.06])
    parts.push([new T.CylinderGeometry(.34,.2,.5,18,1,true).rotateX(pi/2),black,x,y,.0],[new T.CylinderGeometry(.33,.33,.02,18).rotateX(pi/2),black,x,y,.1],
      [new T.CylinderGeometry(.09,.02,.34,10).rotateX(-pi/2),steel,x,y,-.06],[new T.CylinderGeometry(.40,.44,.34,20,1).rotateX(pi/2),dark,x,y,1.6],
      [new T.TorusGeometry(.405,.035,8,24),'#8b979d',x,y,1.46],[new T.TorusGeometry(.375,.03,8,24),'#8b979d',x,y,1.82])
    for(let k=0;k<12;k++){ const a = k/12*pi*2; parts.push([cuboid(.17,.035,.30).rotateX(.16),k%2?'#59636c':'#39424a',x+Math.sin(a)*.385,y+Math.cos(a)*.385,1.86,0,0,-a]) }
    for(let k=0;k<6;k++){ const a = k/6*pi*2; parts.push([cuboid(.04,.25,.06),steel,x+Math.sin(a)*.2,y+Math.cos(a)*.2,-.02,0,0,-a]) }
    lamps.push([new T.TorusGeometry(.315,.032,6,26),{color:jet,power:2.4},x,y,1.9],[new T.CylinderGeometry(.27,.27,.02,20).rotateX(pi/2),{color:'#dffcff',power:1.9},x,y,1.72])
    // Struts, pipes and a cannon under every wing
    parts.push([cuboid(.5,.1,.5),dark,s*.72,.04,.5],[new T.CylinderGeometry(.035,.035,1.5,8).rotateX(pi/2),'#a8743a',s*.62,.3,.9],[new T.CylinderGeometry(.028,.028,1.3,8).rotateX(pi/2),steel,s*.54,.34,.8])
    parts.push([new T.CylinderGeometry(.075,.095,1.15,12).rotateX(pi/2),dark,s*2.2,-.06,.42],[new T.CylinderGeometry(.045,.045,1.2,10).rotateX(pi/2),steel,s*2.2,-.06,-.35],[new T.CylinderGeometry(.07,.07,.16,10).rotateX(pi/2),black,s*2.2,-.06,-.9])
    // Flaps behind the wings and small plates on their tips
    parts.push([cuboid(.84,.05,.2),dark,s*1.96,.03,1.46,.16,s*-.27],[cuboid(.05,.42,.86),dark,s*2.78,.1,1.26],[cuboid(.06,.1,.3),'#ff7a1a',s*2.79,.26,1.5])
    lamps.push([cuboid(.035,.05,.66),{color:jet,power:2.2},s*2.815,.06,1.24],[cuboid(.05,.05,.05),{color:s<0?'#ff3b2e':'#4ee08a',power:3},s*2.8,.32,.92])
    lamps.push([cuboid(.022,.022,1.5),{color:jet,power:1.7},s*.90,.2,.62],[cuboid(.30,.03,.03),{color:'#ffffff',power:2.4},s*.2,.07,-3.3,0,s*-1.13],[cuboid(.5,.022,.03),{color:jet,power:1.5},s*.74,.14,-2.18,0,s*-.6])
    // Light edge of the fins
    lamps.push([cuboid(.03,.56,.03),{color:'#ff4a1e',power:2},s*.93,.92,1.49,.2,0,s*-.34])
  }
  // Tub with seat, a low windscreen and the instruments; the light band and the grille between the engines
  parts.push([plate([[-.3,-1.15],[.3,-1.15],[.5,-.6],[.5,1.25],[-.5,1.25],[-.5,-.6]],.1,.04),black,0,.38,0],[cuboid(1.0,.26,.12),'#2a3138',0,.46,1.12,-.2],[cuboid(.7,.05,.14),'#ff7a1a',0,.6,1.1,-.2],[cuboid(.64,.14,.24),dark,0,.5,-.62,.4])
  parts.push([cuboid(1.5,.26,.1),black,0,.12,1.66],[cuboid(1.3,.05,.3),dark,0,-.05,1.74,.3])
  for(let i=-3;i<=3;i++) parts.push([cuboid(.025,.16,.2),steel,i*.16,-.04,1.72])
  for(let i=0;i<4;i++) parts.push([cuboid(.9,.018,.03),steel,0,.06+i*.045,1.72])
  lamps.push([cuboid(1.16,.055,.03),{color:jet,power:2.3},0,.27,1.715],[cuboid(.1,.06,.035),{color:'#ff3b2e',power:3},0,.12,1.73],[cuboid(.34,.05,.02),{color:jet,power:1.6},0,.56,-.52,.4],[cuboid(.1,.05,.02),{color:'#ffbb58',power:2},.24,.5,-.49,.4])
  const glass = new T.Mesh(new T.CylinderGeometry(.46,.58,.5,20,1,true,pi-.95,1.9),new T.MeshPhysicalMaterial({color:'#8fe8ff',transparent:true,opacity:.24,roughness:.05,metalness:0,side:T.DoubleSide,depthWrite:false,envMapIntensity:2}))
  glass.position.set(0,.66,-.28); glass.rotation.x = .42
  const paint = new T.Mesh(join(skin.map(([shape,,...at])=>[shape,'#fff',...at])),lacquer(color,stripe)), body = new T.Mesh(join(parts),trim), lights = new T.Mesh(join(lamps),lit)
  group.add(paint,body,lights,glass)
  return group
}
