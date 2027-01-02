// The walkthrough of NutaFlow 3D as a game. The player is a data packet that runs through the firewall paths.
// Exploring opens every gate. In a mission the player has to find the port that the rule allows.
// flow-explorer.html loads this file on demand and falls back to its canvas walkthrough without WebGL.
import * as T from './three.min.js'
import { createGuide } from './flow-guide.js'
import { EPISODES, createProgress, createChooser, starsOf, starRow } from './flow-levels.js'
import { createSound } from './flow-sound.js'
import { createTrench } from './flow-trench.js'
import { createFlight } from './flow-flight.js'
import { createPace, smoothing, thrifty } from './flow-quality.js'

const PITCH = 44            // distance between two gates
const FLAT = 12             // level ground before and after a gate
const WIDE = 8 // half width of the landing
const WALL = 5, DOOR = 3.2
const REACH = 1             // how close the player gets to a wall
const RACK_S = 6, RACK_U = 6.8
const GUARD_S = 9, GUARD_U = -4.9
const BLOCK_S = 4.2, BLOCK_Y = 2.45, HEAD = 1.45
const RUN = 10, SPRINT = 15
const HINT = 5              // seconds a hint costs
const LENGTH = 10, SHIELDS = 3
// Jumping and the clock. The calm walkthrough keeps the short jump, the Real Game Mode forgives much more.
const CALM = {
  jump:8.6,up:23,down:23,tap:4,   // speed of a jump, gravity on the way up and down, speed left when the key is let go early
  steer:6,late:.1,early:.13,      // control in the air, seconds a key press may come too late or too early
  lip:.12,rim:0,lost:1.2,         // how far the packet may stand past an edge or a gap, how deep below the deck it is lost
  beam:4.2,low:.55,thick:.45,     // distance of beams and bugs from the middle of a ramp, height and depth of a beam
  ttl:45,gate:6,hit:3,fall:5      // seconds at the start, won by a right port, lost by a hit and by a fall
}
const GAME = {
  jump:9.2,up:20,down:24,tap:6,
  steer:9,late:.18,early:.2,
  lip:.35,rim:.3,lost:2.4,
  beam:5,low:.42,thick:.3,
  ttl:64,gate:10,hit:2,fall:3
}
const DASH = {speed:27,time:.2,rest:1}, SLAM = 27, QUAKE = 4.6   // a short burst forward, a dive to the ground and how far that shakes
const SPRING = 12.5, FLOAT = 17   // speed of a spring upwards and the gentle pull on the way
const BAR = 2.4                   // half length of the turning bar
const TWICE = 7.6           // speed of the second jump in the air
// In the glider the packet travels in a new frame with the highest TTL there is. On foot it was that of Linux.
const BOARDING = 320
const PIT = -14, RIM = 26, WALLS = 22   // floor, top and half width of the trench around the path
const INK = '#eef1f1', RED = '#ff4d3d', GREEN = '#4ee08a'
const TINTS = [['internet','#ffbb58'],['unknown','#c6b8fb']]

const clamp = (v,lo,hi) => Math.max(lo,Math.min(v,hi))
const smooth = v => { v = clamp(v,0,1); return v*v*(3-2*v) }
const ease = (from,to,rate,dt) => to+(from-to)*Math.exp(-rate*dt)
const tintOf = (node,target) => TINTS.find(([kind])=>kind===node.kind)?.[1] || (target ? '#67baff' : '#5bf3db')
const mono = '"Red Hat Mono",ui-monospace,Menlo,monospace'

/* Ports */

export function parseChannel(name){
  const m = name.match(/^(\S+)\s+(\d{1,5})(?:\s*[-–:]\s*(\d{1,5}))?$/)
  return m && {protocol:m[1].toUpperCase(),from:+m[2],to:+(m[3]??m[2])}
}
// Whether a rule for one channel also lets traffic of the other pass.
export function overlaps(a,b){
  const x = parseChannel(a), y = parseChannel(b)
  if(!x||!y) return a.toUpperCase()===b.toUpperCase()
  return x.protocol===y.protocol && x.from<=y.to && y.from<=x.to
}
const USUAL = ['TCP 22','TCP 25','UDP 53','TCP 80','UDP 123','UDP 161','TCP 389','TCP 443','UDP 514','TCP 636','TCP 2049','TCP 3260','TCP 3389','TCP 8443','TCP 9440']
const shuffle = list => {
  for(let i=list.length-1;i>0;i--){
    const j = Math.floor(Math.random()*(i+1))
    ;[list[i],list[j]] = [list[j],list[i]]
  }
  return list
}
/** Picks questions with one allowed port and two that no rule between the same endpoints allows. */
export function buildQuestions(links,allowedFor,length=LENGTH){
  const pool = [...new Set([...links.flatMap(link=>[...link.ports]),...USUAL])].filter(parseChannel)
  const first = [], more = []
  for(const link of shuffle([...links])){
    const allowed = allowedFor(link)
    // "Any" and named services say nothing about a single port.
    if(!allowed.every(name=>parseChannel(name)||/^ICMP/i.test(name))) continue
    const wrong = pool.filter(name=>!allowed.some(rule=>overlaps(rule,name)))
    if(wrong.length<2) continue
    shuffle([...link.ports].filter(parseChannel)).forEach((answer,i)=>{
      const near = shuffle(wrong.filter(name=>!overlaps(name,answer)))
      const options = [answer,near[0],near.find(name=>!overlaps(name,near[0]))]
      if(options[2]) (i?more:first).push({link,answer,options:shuffle(options)})
    })
  }
  return [...first,...shuffle(more)].slice(0,length)
}

/* Scenery */

const fogUniforms = {fogColor:{value:new T.Color('#0b0e10')},fogNear:{value:38},fogFar:{value:190}}
const shaderEnd = `
  gl_FragColor.rgb=mix(gl_FragColor.rgb,fogColor,smoothstep(fogNear,fogFar,vDepth));
  #include <tonemapping_fragment>
  #include <colorspace_fragment>`

// Racks with height units, vents and blinking lights, drawn in the shader so hundreds of them cost little.
function rackMaterial(time){
  return new T.ShaderMaterial({
    uniforms:{...fogUniforms,time},
    vertexShader:`
      varying vec3 vPos; varying vec3 vN; varying float vDepth; varying float vSeed; varying float vWorldY;
      void main(){
        vec4 world=modelMatrix*instanceMatrix*vec4(position,1.);
        vec3 size=vec3(length(instanceMatrix[0].xyz),length(instanceMatrix[1].xyz),length(instanceMatrix[2].xyz));
        vPos=position*size; vN=normal; vWorldY=world.y;
        // World position survives the wrap-around, so a rack keeps its lights.
        vSeed=fract(sin(dot(instanceMatrix[3].xz,vec2(12.99,78.23)))*4375.5);
        vec4 view=viewMatrix*world; vDepth=-view.z;
        gl_Position=projectionMatrix*view;
      }`,
    fragmentShader:`
      uniform float time; uniform vec3 fogColor; uniform float fogNear; uniform float fogFar;
      varying vec3 vPos; varying vec3 vN; varying float vDepth; varying float vSeed; varying float vWorldY;
      float hash(vec2 p){return fract(sin(dot(p,vec2(41.3,289.1))+vSeed*91.7)*43758.5);}
      void main(){
        vec2 p=abs(vN.x)>.5?vec2(vPos.z,vPos.y):vec2(vPos.x,vPos.y);
        vec3 c=vec3(.021,.025,.028)*(abs(vN.x)>.5?1.5:1.);
        if(abs(vN.y)<.5){
          float row=floor(p.y/.62), y=fract(p.y/.62);
          float kind=hash(vec2(row,3.));
          float near=1.-smoothstep(45.,95.,vDepth);
          c*=.75+.7*kind;
          c*=mix(1.,smoothstep(0.,.07,y)*smoothstep(1.,.93,y)*.7+.3,near);
          float slot=fract(p.x*3.2);
          if(kind<.55) c*=mix(1.,.55+.45*step(.3,slot),near);
          vec2 cell=vec2(floor(p.x*3.2),row);
          vec2 q=vec2(slot-.5,(y-.5)*1.9);
          // Every rack has one or two busy storage units whose whole row glows.
          float busy=step(.9,hash(vec2(row,8.)))*near;
          c+=mix(vec3(.05,.42,.36),vec3(.1,.28,.55),hash(vec2(row,9.)))*busy*smoothstep(.5,.2,abs(y-.5))*step(.18,slot)*(.35+.3*sin(time*1.6+row*2.+floor(p.x*3.2)));
          float led=smoothstep(.2,.09,length(q));
          float live=step(.8,hash(cell))*(.35+.65*step(.45,fract(time*(.25+hash(cell+7.)*1.4)+hash(cell+3.))));
          vec3 tint=mix(vec3(.18,.95,.62),vec3(1.,.62,.2),step(.8,hash(cell+11.)));
          tint=mix(tint,vec3(.35,.68,1.),step(.86,hash(cell+17.)));
          c+=tint*led*live*1.5;
        }
        // The edges catch the light from the ceiling.
        c+=vec3(.05,.075,.09)*smoothstep(-6.,26.,vWorldY)*(abs(vN.y)<.5?.55:1.6);
        gl_FragColor=vec4(c,1.);${shaderEnd}
      }`
  })
}
function floorMaterial(){
  return new T.ShaderMaterial({
    uniforms:fogUniforms,
    vertexShader:`varying vec2 vPos; varying vec3 vSpot; varying float vDepth;
      void main(){vec4 w=modelMatrix*vec4(position,1.);vPos=w.xz;vSpot=w.xyz;vec4 v=viewMatrix*w;vDepth=-v.z;gl_Position=projectionMatrix*v;}`,
    fragmentShader:`uniform vec3 fogColor; uniform float fogNear; uniform float fogFar; varying vec2 vPos; varying vec3 vSpot; varying float vDepth;
      float hash(vec2 p){p=fract(p*vec2(123.34,456.21));p+=dot(p,p+45.32);return fract(p.x*p.y);}
      void main(){
        vec2 g=abs(fract(vPos/6.)-.5)/fwidth(vPos/6.);
        float l=1.-min(min(g.x,g.y),1.);
        // The polished floor mirrors the rows of racks as long streaks.
        float side=abs(vPos.x),line=floor(vPos.y/.7);
        float streak=fract(sin(line*127.1+floor(side/9.)*31.)*43758.5);
        vec3 tint=mix(vec3(.1,.75,.6),vec3(.95,.55,.2),step(.82,fract(streak*7.3)));
        vec3 shine=tint*step(.62,streak)*(smoothstep(23.,3.,side)*.5+smoothstep(12.,0.,abs(side-34.))*.6)*.16*smoothstep(.5,.1,abs(fract(vPos.y/.7)-.5));
        shine+=vec3(.16,.22,.26)*smoothstep(3.4,.4,abs(fract(vPos.y/24.+.5)-.5)*24.)*smoothstep(26.,4.,side)*.22;
        // A polished floor: it shows the racks beside it and the lamps under the ceiling, a little blurred.
        vec3 view=normalize(vSpot-cameraPosition); vec2 tile=floor(vPos/6.), e=abs(fract(vPos/6.)-.5);
        vec2 askew=(vec2(hash(tile),hash(tile+7.))-.5)*.012;
        vec3 r=reflect(view,normalize(vec3(askew.x,1.,askew.y)));
        float facing=clamp(-view.y,0.,1.), fresnel=.10+.90*pow(1.-facing,3.);
        float way=r.x>0.?1.:-1., toWall=max((25.5-way*vPos.x)/max(abs(r.x),.001),0.), toLamp=41.6/max(r.y,.001);
        if(side>25.) toWall=max((42.-way*vPos.x)/max(abs(r.x),.001),0.);
        float go=min(toWall,toLamp), far=go+vDepth; vec3 hit=vec3(vPos.x,0.,vPos.y)+r*go, seen=vec3(0.);
        if(toWall<toLamp){
          float soft=1.+hit.y*.05, rack=floor(hit.z/8.+.5), gap=smoothstep(.5,.40,abs(fract(hit.z/8.)-.5)), high=26.+hash(vec2(rack,way))*22.;
          float unit_=floor(hit.y/.62), kind=hash(vec2(unit_,rack*3.+way));
          vec2 led=vec2(hit.z*3.2,hit.y/.62);
          float on=step(.72,hash(floor(led)+way))*smoothstep(.5,.1,abs(fract(led.x)-.5))/soft;
          vec3 tone_=mix(vec3(.18,.95,.62),vec3(.35,.68,1.),step(.6,hash(floor(led)+3.))); tone_=mix(tone_,vec3(1.,.62,.2),step(.9,hash(floor(led)+5.)));
          float fine=max(fwidth(led.x),fwidth(led.y)); on=mix(on,.07,smoothstep(.35,1.1,fine));
          seen=vec3(.022,.028,.032)*(.6+.8*kind)+mix(vec3(.05,.42,.36),vec3(.1,.28,.55),hash(vec2(unit_,rack)))*step(.9,kind)*.5/soft+tone_*on*.55;
          seen*=gap*smoothstep(high+2.,high-2.,hit.y);
        }else{
          float row=abs(fract(hit.z/24.+.5)-.5)*24.;
          seen=vec3(.87,.95,1.)*smoothstep(1.3,.2,row)*smoothstep(7.4,5.6,abs(abs(hit.x)-11.))*1.5;
        }
        seen=mix(seen,fogColor,smoothstep(fogNear,fogFar,far));
        float clean=smoothstep(.5,.485,max(e.x,e.y));
        gl_FragColor=vec4(vec3(.012,.016,.019)+shine*.45+seen*fresnel*clean*1.5+l*vec3(.03,.045,.05),1.);${shaderEnd}
      }`
  })
}
// The closed gate. It burns away from the middle when it opens.
function fieldMaterial(color,time){
  return new T.ShaderMaterial({
    transparent:true,depthWrite:false,side:T.DoubleSide,
    uniforms:{...fogUniforms,time,color:{value:new T.Color(color)},open:{value:0},flash:{value:0}},
    vertexShader:`varying vec2 vUv; varying float vDepth;
      void main(){vUv=uv;vec4 v=modelViewMatrix*vec4(position,1.);vDepth=-v.z;gl_Position=projectionMatrix*v;}`,
    fragmentShader:`uniform float time; uniform float open; uniform float flash; uniform vec3 color;
      uniform vec3 fogColor; uniform float fogNear; uniform float fogFar; varying vec2 vUv; varying float vDepth;
      float hash(vec2 p){return fract(sin(dot(p,vec2(12.98,78.2)))*43758.5);}
      void main(){
        vec2 cell=floor(vUv*vec2(14.,12.));
        float burn=length(vUv-.5)*.8+hash(cell)*.3;
        if(burn<open*1.05) discard;
        float bars=.5+.5*sin(vUv.y*70.-time*5.);
        float edge=smoothstep(.42,.5,max(abs(vUv.x-.5),abs(vUv.y-.5)));
        float rim=smoothstep(.14,0.,burn-open*1.05)*step(.01,open);
        float a=.2+bars*.13+edge*.5+rim+flash*.5;
        gl_FragColor=vec4(color*(.75+edge*1.1+rim*2.+flash*2.),clamp(a,0.,.95));${shaderEnd}
      }`
  })
}

// Fills the trench around a firewall, so nothing gets past it. Opens from above the gate.
function shieldMaterial(color,time){
  return new T.ShaderMaterial({
    transparent:true,depthWrite:false,side:T.DoubleSide,blending:T.AdditiveBlending,
    uniforms:{...fogUniforms,time,color:{value:new T.Color(color)},open:{value:0},hole:{value:null}},
    vertexShader:`varying vec2 vPos; varying float vDepth;
      void main(){vPos=position.xy;vec4 v=modelViewMatrix*vec4(position,1.);vDepth=-v.z;gl_Position=projectionMatrix*v;}`,
    fragmentShader:`uniform float time; uniform float open; uniform vec3 color; uniform vec3 hole;
      uniform vec3 fogColor; uniform float fogNear; uniform float fogFar; varying vec2 vPos; varying float vDepth;
      float hash(vec2 p){return fract(sin(dot(p,vec2(12.98,78.2)))*43758.5);}
      void main(){
        if(abs(vPos.x)<hole.x&&vPos.y>hole.y&&vPos.y<hole.z) discard;
        // Hexagons
        vec2 p=vPos/2.4, r=vec2(1.,1.732), a=mod(p,r)-r*.5, b=mod(p-r*.5,r)-r*.5;
        vec2 q=dot(a,a)<dot(b,b)?a:b, id=p-q; q=abs(q);
        float edge=.5-max(dot(q,normalize(r)),q.x), px=fwidth(p.x);
        float gone=length((id*2.4-vec2(0.,hole.z+5.))*vec2(1.,.9))+hash(id)*7.;
        float burn=gone-open*60.;
        if(burn<0.) discard;
        float line=smoothstep(.05+px,.0,edge)*(1.-smoothstep(.12,.4,px));
        float beat=pow(abs(sin(time*.65+hash(id)*40.)),28.);
        float glow=line*(.07+.16*smoothstep(26.,6.,length(vPos-vec2(0.,hole.z))))+beat*.07+.008+smoothstep(3.,0.,burn)*step(.01,open)*1.6;
        glow*=1.-smoothstep(fogNear,fogFar*.8,vDepth);
        gl_FragColor=vec4(color*glow,glow);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`
  })
}

export function createGame(page){
  const {t,main,classic} = page
  const $ = id => document.getElementById(id)
  const reduce = matchMedia('(prefers-reduced-motion: reduce)')
  const surface = $('world')
  // Throws when the browser has no WebGL. The page then keeps the canvas walkthrough.
  const renderer = new T.WebGLRenderer({canvas:surface,antialias:true,powerPreference:'high-performance'})
  renderer.toneMapping = T.NeutralToneMapping
  renderer.toneMappingExposure = 1.15
  // Real Game Mode: the player can fall, hits question blocks and bugs, and Ziggy explains the rules.
  // Without it the walkthrough stays a calm tour.
  let real = false
  try { real = localStorage.getItem('nutaflow_walk_real')==='on' } catch { /* Storage can be disabled. */ }
  const rules = () => real?GAME:CALM
  const narrow = () => real?3.2:2.3      // half width of the path
  const side = () => WIDE+(real?2.2:.3)  // half width of the wall. Wider than the ground, so nobody jumps around it.
  const sound = createSound()
  const guide = createGuide(t)
  const scene = new T.Scene()
  scene.background = fogUniforms.fogColor.value
  scene.fog = new T.Fog(fogUniforms.fogColor.value,fogUniforms.fogNear.value,fogUniforms.fogFar.value)
  const lens = new T.PerspectiveCamera(62,1,.12,1200)
  scene.add(new T.HemisphereLight('#dfe9ee','#1a2024',1.05))
  const sun = new T.DirectionalLight('#fff3e2',2.1)
  scene.add(sun,sun.target)
  // Real shadows fall on the part of the path around the player.
  renderer.shadowMap.enabled = true
  sun.castShadow = true
  sun.shadow.mapSize.set(1024,1024)
  sun.shadow.bias = -.0006
  sun.shadow.normalBias = .035
  sun.shadow.radius = 2.5
  Object.assign(sun.shadow.camera,{left:-19,right:19,top:23,bottom:-19,near:1,far:62})
  const grounded = group => {
    group.traverse(node=>{ if(node.isMesh&&node.material.isMeshStandardMaterial) node.castShadow = node.receiveShadow = true })
    return group
  }
  // What metal and paint mirror: long lamps on a dark ceiling
  {
    const room = new T.Scene(), box = new T.BoxGeometry(1,1,1)
    const add = (x,y,z,w,h,d,color,power,side) => {
      const mesh = new T.Mesh(box,new T.MeshBasicMaterial({color:new T.Color(color).multiplyScalar(power),...side!=null&&{side}}))
      mesh.position.set(x,y,z); mesh.scale.set(w,h,d); room.add(mesh)
    }
    add(0,0,0,60,40,60,'#1a242c',1,T.BackSide)
    for(let i=-2;i<=2;i++) add(i*9,17,0,1.4,.5,44,'#e6f3ff',9)
    for(const s of [-1,1]) add(s*26,0,0,1,10,40,s<0?'#3fe0cf':'#ffb468',1.7)
    const maker = new T.PMREMGenerator(renderer)
    scene.environment = maker.fromScene(room,.03).texture
    scene.environmentIntensity = .55
    maker.dispose()
    room.traverse(node=>node.material?.dispose())
    box.dispose()
  }
  const time = {value:0}

  /* Shared shapes and materials */

  const unit = new T.BoxGeometry(1,1,1)
  const solid = {}, light = {}
  const metal = (color,rough=.55,metalness=.35) =>
    solid[color+rough+metalness] ??= new T.MeshStandardMaterial({color,roughness:rough,metalness})
  // Colours above 1 are what the bloom pass picks up.
  const lamp = (color,power=1.5) =>
    light[color+power] ??= new T.MeshBasicMaterial({color:new T.Color(color).multiplyScalar(power)})
  function box(parent,material,x,y,z,w,h,d){
    const mesh = new T.Mesh(unit,material)
    mesh.position.set(x,y,z)
    mesh.scale.set(w,h,d)
    parent.add(mesh)
    return mesh
  }
  function drawText(canvas,text,{color=INK,background='#0f1214',border=color,size=64,maxWidth=900}={}){
    const g = canvas.getContext('2d')
    g.font = `600 ${size}px ${mono}`
    let label = text
    while(label.length>3&&g.measureText(label+'…').width>maxWidth) label = label.slice(0,-1)
    if(label!==text) label += '…'
    canvas.width = Math.ceil(g.measureText(label).width)+size
    canvas.height = Math.round(size*1.7)
    g.font = `600 ${size}px ${mono}`
    if(background){
      g.beginPath()
      g.roundRect(3,3,canvas.width-6,canvas.height-6,14)
      g.fillStyle = background
      g.fill()
      g.strokeStyle = border
      g.lineWidth = 5
      g.stroke()
    }
    g.fillStyle = color
    g.textAlign = 'center'
    g.textBaseline = 'middle'
    g.fillText(label,canvas.width/2,canvas.height*.53)
    return canvas.width/canvas.height
  }
  function textTexture(text,options){
    const canvas = document.createElement('canvas')
    const aspect = drawText(canvas,text,options)
    const map = new T.CanvasTexture(canvas)
    map.colorSpace = T.SRGBColorSpace
    map.anisotropy = 4
    return {map,aspect}
  }
  function plate(text,height,maxWidth,options){
    const {map,aspect} = textTexture(text,options)
    const h = Math.min(height,maxWidth/aspect)
    const mesh = new T.Mesh(new T.PlaneGeometry(h*aspect,h),new T.MeshBasicMaterial({map,transparent:true}))
    mesh.userData.own = true
    return mesh
  }
  // A port to be read from far away: the protocol small, the number as large as it fits
  function portSign(label,w,h){
    const canvas = document.createElement('canvas'), g = canvas.getContext('2d'), [kind,...rest] = label.split(' ')
    canvas.width = w*64
    canvas.height = h*64
    const wide = canvas.width, tall = canvas.height
    g.fillStyle = '#0b1012d0'
    g.fillRect(0,0,wide,tall)
    g.fillStyle = '#fff'
    g.textAlign = 'center'
    g.textBaseline = 'middle'
    const write = (text,size,y) => {
      g.font = `700 ${size}px ${mono}`
      g.font = `700 ${Math.min(size,size*wide*.9/g.measureText(text).width)}px ${mono}`
      g.fillText(text,wide/2,tall*y)
    }
    if(rest.length){ write(kind,tall*.23,.22); write(rest.join(' '),tall*.62,.63) }
    else write(kind,tall*.62,.53)
    const map = new T.CanvasTexture(canvas)
    map.colorSpace = T.SRGBColorSpace
    map.anisotropy = 4
    const mesh = new T.Mesh(new T.PlaneGeometry(w,h),new T.MeshBasicMaterial({map,transparent:true,depthWrite:false}))
    mesh.userData.own = true
    return mesh
  }
  function sign(text,height,options){
    const {map,aspect} = textTexture(text,options)
    const sprite = new T.Sprite(new T.SpriteMaterial({map,transparent:true}))
    sprite.scale.set(height*aspect,height,1)
    sprite.userData.own = true
    return sprite
  }
  // Frees what belongs to one part of the course. Shared shapes and materials stay.
  function discard(group){
    group.removeFromParent()
    group.traverse(node=>{
      if(node.isInstancedMesh) node.dispose()
      if(!node.userData.own) return
      if(!node.isSprite) node.geometry.dispose()
      node.material.map?.dispose()
      if(node.userData.own===true) node.material.dispose()
    })
  }

  /* Data centre around the path */

  const place = new T.Object3D()
  const RACKS = 26, STEP = 8
  const hall = new T.InstancedMesh(unit,rackMaterial(time),RACKS*4)
  hall.frustumCulled = false
  const ground = new T.Mesh(new T.PlaneGeometry(420,420),floorMaterial())
  ground.rotation.x = -Math.PI/2
  ground.position.y = -16
  const streaks = new T.InstancedMesh(unit,lamp('#8fd8ff',1.3),46)
  streaks.frustumCulled = false
  // Lamps and cable trays under the ceiling, and the light that falls from them
  const LAMPS = 9, LAMP_GAP = 24
  const lamps = new T.InstancedMesh(unit,lamp('#dff1ff',1.25),LAMPS*2), trays = new T.InstancedMesh(unit,metal('#2b343a',.6,.5),LAMPS*3)
  const falls = new T.InstancedMesh(new T.PlaneGeometry(1,1),new T.ShaderMaterial({
    transparent:true,depthWrite:false,side:T.DoubleSide,blending:T.AdditiveBlending,uniforms:{time},
    vertexShader:`varying vec2 vUv;varying float vNear;void main(){vUv=uv;vec4 v=viewMatrix*modelMatrix*instanceMatrix*vec4(position,1.);vNear=smoothstep(6.,24.,-v.z)*smoothstep(190.,90.,-v.z);gl_Position=projectionMatrix*v;}`,
    fragmentShader:`uniform float time;varying vec2 vUv;varying float vNear;void main(){
      float spread=mix(.5,.2,vUv.y),x=abs(vUv.x-.5);
      float a=smoothstep(spread,spread*.2,x)*pow(vUv.y,1.4)*(.85+.15*sin(vUv.x*40.+time*.6));
      gl_FragColor=vec4(vec3(.55,.75,.9)*a*.1*vNear,1.);}`
  }),LAMPS*2)
  for(const mesh of [lamps,trays,falls]) mesh.frustumCulled = false
  const MOTES = 260, motes = (()=>{
    const at = new Float32Array(MOTES*3), shape = new T.BufferGeometry()
    for(let i=0;i<at.length;i++) at[i] = Math.random()*44
    shape.setAttribute('position',new T.BufferAttribute(at,3))
    const mesh = new T.Points(shape,new T.ShaderMaterial({
      transparent:true,depthWrite:false,blending:T.AdditiveBlending,uniforms:{time,high:{value:700}},
      vertexShader:`uniform float time,high;varying float vA;void main(){
        vec3 p=position+vec3(sin(time*.21+position.y),time*.32,cos(time*.17+position.x));
        p=mod(p-cameraPosition,44.)-22.+cameraPosition;vec4 v=viewMatrix*vec4(p,1.);
        vA=smoothstep(22.,8.,-v.z)*smoothstep(1.,4.,-v.z)*(.5+.5*sin(time*.9+position.z*3.));
        gl_Position=projectionMatrix*v;gl_PointSize=min(7.,.055*high/max(-v.z,1.));}`,
      fragmentShader:`varying float vA;void main(){float d=length(gl_PointCoord-.5)*2.;gl_FragColor=vec4(vec3(.6,.82,.9)*smoothstep(1.,0.,d)*vA*.5,1.);}`
    }))
    mesh.frustumCulled = false
    return mesh
  })()
  scene.add(hall,ground,streaks,lamps,trays,falls,motes)
  const random = n => { const v = Math.sin(n*127.1)*43758.5453; return v-Math.floor(v) }
  const calm = [hall,ground,streaks,lamps,trays,falls,motes]
  let hallAt = null
  function layHall(s){
    const at = Math.floor(s/STEP)
    if(at===hallAt) return
    hallAt = at
    let n = 0
    for(let i=0;i<RACKS;i++){
      const cell = at-5+i
      for(const side of [-1,1]) for(const row of [0,1]){
        const seed = cell*4+side+row*7
        const height = 26+random(seed)*22+row*16
        place.position.set(side*(27+row*17+random(seed+.3)*5),-16+height/2,-cell*STEP)
        place.scale.set(6.5+random(seed+.6)*3,height,STEP*(.72+random(seed+.9)*.2))
        place.updateMatrix()
        hall.setMatrixAt(n++,place.matrix)
      }
    }
    hall.instanceMatrix.needsUpdate = true
    const first = Math.floor(s/LAMP_GAP)-1
    for(let i=0;i<LAMPS;i++){
      const z = -(first+i)*LAMP_GAP
      const put = (mesh,k,x,y,w,h,d) => { place.position.set(x,y,z); place.scale.set(w,h,d); place.updateMatrix(); mesh.setMatrixAt(k,place.matrix) }
      for(const side of [-1,1]){
        const k = i*2+(side>0?1:0)
        put(lamps,k,side*11,25.6,13,.22,.7)
        put(falls,k,side*11,8,21,35,1)
      }
      put(trays,i*3,0,27,64,.5,1.6)
      for(const side of [-1,1]) put(trays,i*3+(side>0?2:1),side*19,26.3,2.4,.35,LAMP_GAP+.2)
    }
    for(const mesh of [lamps,falls,trays]) mesh.instanceMatrix.needsUpdate = true
  }
  function layStreaks(s){
    for(let i=0;i<streaks.count;i++){
      const way = i%2?1:-1, span = 210
      const z = ((random(i)*span+way*time.value*(16+random(i+.5)*26)-s)%span+span)%span-50
      place.position.set((i%4<2?-1:1)*(13+random(i+.2)*10),-10+random(i+.7)*28,-(s+z))
      place.scale.set(.09,.09,1.6+random(i+.4)*2.6)
      place.updateMatrix()
      streaks.setMatrixAt(i,place.matrix)
    }
    streaks.instanceMatrix.needsUpdate = true
  }

  /* The player: a packet with a face */

  const hero = new T.Group(), body = new T.Group(), feet = []
  {
    const shell = new T.Mesh(new T.RoundedBoxGeometry(.95,.86,.82,4,.16),new T.MeshPhysicalMaterial({color:'#eef1f2',roughness:.32,metalness:.08,clearcoat:1,clearcoatRoughness:.07,envMapIntensity:1.5}))
    shell.position.y = .78
    const visor = new T.Mesh(new T.RoundedBoxGeometry(.74,.46,.1,3,.05),metal('#111416',.2,.6))
    visor.position.set(0,.84,-.4)
    body.add(shell,visor)
    for(const side of [-1,1]){
      const eye = box(body,lamp('#7ff5e2',1.8),side*.17,.86,-.46,.11,.17,.03)
      eye.name = 'eye'
      box(body,metal('#2a3034'),side*.51,.74,0,.09,.34,.34)
      const foot = new T.Mesh(new T.RoundedBoxGeometry(.3,.2,.44,3,.08),metal('#2a3034'))
      foot.position.set(side*.25,.11,0)
      hero.add(foot)
      feet.push(foot)
    }
    box(body,metal('#2a3034'),0,1.33,.12,.045,.28,.045)
    hero.add(body)
  }
  const antenna = new T.Mesh(new T.SphereGeometry(.09,14,10),lamp(GREEN))
  antenna.position.set(0,1.5,.12)
  const badgeCanvas = document.createElement('canvas')
  const badge = new T.Mesh(new T.PlaneGeometry(1,1),new T.MeshBasicMaterial({map:new T.CanvasTexture(badgeCanvas),transparent:true}))
  badge.material.map.colorSpace = T.SRGBColorSpace
  badge.position.set(0,.78,.42)
  body.add(antenna,badge)
  const shadow = new T.Mesh(new T.CircleGeometry(.62,28),new T.MeshBasicMaterial({color:'#000',transparent:true,opacity:.45,depthWrite:false}))
  shadow.rotation.x = -Math.PI/2
  // In the Real Game Mode a ring shows where a jump ends, red above nothing.
  const ring = new T.Mesh(new T.RingGeometry(.5,.65,40),new T.MeshBasicMaterial({transparent:true,opacity:.85,depthWrite:false}))
  ring.visible = false
  scene.add(hero,shadow,ring)
  let badgeText = ''
  function carry(text,color){
    antenna.material = lamp(color)
    if(text===badgeText) return
    badgeText = text
    const aspect = drawText(badgeCanvas,text,{color:'#14181a',background:null,size:60,maxWidth:420})
    const map = new T.CanvasTexture(badgeCanvas)
    map.colorSpace = T.SRGBColorSpace
    badge.material.map.dispose()
    badge.material.map = map
    const h = Math.min(.5,.86/aspect)
    badge.scale.set(h*aspect,h,1)
  }

  // Gloves, headphones and a scarf that flies behind
  const hands = [-1,1].map(side=>{
    const hand = new T.Group()
    const glove = new T.Mesh(new T.SphereGeometry(.15,14,10),metal('#ffbb58',.55,.05))
    const cuff = new T.Mesh(new T.CylinderGeometry(.09,.11,.1,12),metal('#2a3034'))
    cuff.position.y = .15
    hand.add(glove,cuff)
    hero.add(hand)
    const muff = new T.Mesh(new T.CylinderGeometry(.19,.19,.12,18).rotateZ(Math.PI/2),metal('#ffbb58',.45,.1))
    muff.position.set(side*.53,.92,0)
    body.add(muff)
    return hand
  })
  {
    const bow = new T.Mesh(new T.TorusGeometry(.53,.045,8,24,Math.PI),metal('#2a3034',.4,.4))
    bow.position.y = .92
    body.add(bow)
  }
  const KNOTS = 8, scarf = Array.from({length:KNOTS},()=>new T.Vector3()), clothShape = new T.BufferGeometry(), clothAt = new Float32Array(KNOTS*6)
  clothShape.setAttribute('position',new T.BufferAttribute(clothAt,3))
  clothShape.setAttribute('normal',new T.BufferAttribute(new Float32Array(KNOTS*6).map((_,i)=>i%3===1?1:0),3))
  clothShape.setIndex(Array.from({length:KNOTS-1},(_,i)=>[i*2,i*2+1,i*2+2,i*2+1,i*2+3,i*2+2]).flat())
  const cloth = new T.Mesh(clothShape,new T.MeshStandardMaterial({color:'#e2503a',roughness:.8,side:T.DoubleSide,emissive:'#a02a14',emissiveIntensity:.75}))
  cloth.frustumCulled = false
  cloth.castShadow = true
  scene.add(cloth)
  let tied = false
  function moveScarf(dt){
    const s = Math.sin(-player.heading), c = Math.cos(-player.heading)
    // The knot sits at the back of the neck.
    scarf[0].set(hero.position.x+s*.4,hero.position.y+body.position.y+.52,hero.position.z+c*.4)
    if(!tied||scarf[1].distanceTo(scarf[0])>4) for(let i=1;i<KNOTS;i++) scarf[i].set(scarf[0].x+s*i*.13,scarf[0].y-i*.05,scarf[0].z+c*i*.13)
    tied = true
    const t_ = time.value
    for(let i=1;i<KNOTS;i++){
      const p = scarf[i], q = scarf[i-1]
      p.y -= dt*.9; p.x += Math.sin(t_*7+i*.8)*dt*.35+s*dt*.5; p.z += c*dt*.5; p.y += Math.cos(t_*8.3+i)*dt*.5
      const dx = p.x-q.x, dy = p.y-q.y, dz = p.z-q.z, l = Math.hypot(dx,dy,dz)||1
      p.set(q.x+dx/l*.12,Math.max(q.y+dy/l*.12,hero.position.y+.1),q.z+dz/l*.12)
    }
    for(let i=0;i<KNOTS;i++) for(const k of [0,1]){
      // It flutters from side to side, more towards its end.
      const w = (k?1:-1)*(.12-.009*i)+Math.sin(t_*9-i*.95)*.032*i, n = (i*2+k)*3
      clothAt[n] = scarf[i].x+c*w; clothAt[n+1] = scarf[i].y+(k?.03:-.03); clothAt[n+2] = scarf[i].z-s*w
    }
    clothShape.attributes.position.needsUpdate = true
  }
  grounded(hero)
  // A wave that runs over the deck when the packet dives to the ground
  const quake = new T.Mesh(new T.RingGeometry(.86,1,56).rotateX(-Math.PI/2),new T.MeshBasicMaterial({color:new T.Color('#7ff5e2').multiplyScalar(1.6),transparent:true,depthWrite:false,blending:T.AdditiveBlending}))
  quake.visible = false
  scene.add(quake)
  let quaking = 0

  /* Sparks */

  const sparks = new T.InstancedMesh(unit,new T.MeshBasicMaterial(),160)
  sparks.frustumCulled = false
  const pieces = Array.from({length:sparks.count},()=>({life:0,x:0,y:-99,z:0,vx:0,vy:0,vz:0}))
  for(let i=0;i<sparks.count;i++) sparks.setColorAt(i,new T.Color(1,1,1))
  scene.add(sparks)
  let nextPiece = 0
  const mix = new T.Color()
  function burst(x,y,z,color,count,speed=5){
    if(reduce.matches) return
    mix.set(color).multiplyScalar(1.7)
    for(let i=0;i<count;i++){
      const n = nextPiece++%pieces.length, a = Math.random()*Math.PI*2, up = Math.random()
      Object.assign(pieces[n],{life:.5+Math.random()*.5,x,y,z,
        vx:Math.cos(a)*speed*Math.random(),vz:Math.sin(a)*speed*Math.random(),vy:up*speed})
      sparks.setColorAt(n,mix)
    }
    sparks.instanceColor.needsUpdate = true
  }
  function moveSparks(dt){
    pieces.forEach((p,i)=>{
      const size = p.life>0 ? .13*Math.min(1,p.life*2.5) : 0
      if(p.life>0){
        p.life -= dt
        p.vy -= 12*dt
        p.x += p.vx*dt; p.y += p.vy*dt; p.z += p.vz*dt
      }
      place.position.set(p.x,p.y,p.z)
      place.scale.setScalar(size)
      place.updateMatrix()
      sparks.setMatrixAt(i,place.matrix)
    })
    sparks.instanceMatrix.needsUpdate = true
  }

  /* Course: one station per gate, one ramp to the next */

  let stops = [], mission = null
  const chunks = new Map(), course = new T.Group()
  scene.add(course)
  const seen = new Set(), found = new Set()
  let coins = 0, walkTime = 0
  const where = new T.Vector3()
  // Ports in the order of their number, services without a number first
  const portsOf = link => [...link.ports].sort((a,b)=>(parseChannel(a)?.from??0)-(parseChannel(b)?.from??0)||a.localeCompare(b))
  const pathKey = b => JSON.stringify([b.a.id,b.b.id])
  const bendAt = i => 11*Math.sin(i*1.73)
  const START = -17
  // Where the glider waits at the end of the path. Only the trench run of the Real Game Mode has one.
  let pad = null
  const lastS = () => stops[stops.length-1].at
  const endS = () => pad?pad.s+6:lastS()+(mission?24:17)
  // The last gate that lies behind a place, -1 before the first
  function legOf(s){
    let i = stops.length-1
    while(i>=0&&stops[i].at>s) i--
    return i
  }
  function gateNear(s){
    const i = Math.max(0,legOf(s))
    return i+1<stops.length&&stops[i+1].at-s<=s-stops[i].at?i+1:i
  }
  // The way as a list of points. Between two of them everything changes softly.
  let way = [], spot = 0
  function layWay(rest=[]){
    way = stops.filter(stop=>stop.kind==='foot').flatMap(stop=>[-FLAT,FLAT].map(d=>({s:stop.at+d,x:stop.x,stop})))
    if(pad) way.push({s:pad.s-FLAT,x:pad.x,y:pad.y},{s:pad.s+8,x:pad.x,y:pad.y})
    way.push(...rest)
    spot = 0
    trench.relay()
  }
  const follow = get => s => {
    while(spot>0&&way[spot].s>s) spot--
    while(spot<way.length-2&&way[spot+1].s<=s) spot++
    const a = way[spot], b = way[spot+1]
    if(!b||s<=a.s) return get(a)
    const from = get(a), to = get(b)
    return from===to?from:from+(to-from)*smooth((s-a.s)/(b.s-a.s))
  }
  const centre = follow(p=>p.x), height = follow(p=>p.stop?p.stop.level:p.y)
  const track = {
    centre,height,near:gateNear,bed:follow(p=>p.bed??PIT),rim:follow(p=>p.rim??RIM),wide:follow(p=>p.wide??WALLS),inside:follow(p=>p.in??0),
    // No bridges right in front of a firewall, where the ports have to be seen
    bridges:s=>stops.every(stop=>stop.at-s>70||stop.at-s<-12)
  }
  const half = s => {
    const d = Math.min(Math.abs(s-stops[gateNear(s)].at),pad?Math.abs(s-pad.s):Infinity)
    return WIDE+(narrow()-WIDE)*smooth((d-8.5)/3.5)
  }
  const offDeck = (s,u) => real&&(s<START-.6||s>endS()+.6||Math.abs(u)>half(s)+rules().lip)
  const inGap = (s,rim=0) => {
    const ramp = stops[legOf(s)]?.ramp
    return ramp?.kind==='gap' && Math.abs(s-ramp.at)<2-rim
  }
  // What carries the player at a place: the deck, the top of a block, or nothing
  function groundAt(s,u,y){
    if(inGap(s,rules().rim)||offDeck(s,u)) return -Infinity
    const stop = stops[gateNear(s)], top = stop.level+BLOCK_Y+1
    const onTop = stop.blocks&&y>top-.5&&Math.abs(s-(stop.at-BLOCK_S))<.8&&stop.blocks.some(b=>Math.abs(b.u-u)<.95)
    return onTop?top:height(s)
  }

  // Plates of dark metal with grooves and a grip in the middle. The lights along both edges shine on them.
  const deckMaterial = new T.MeshStandardMaterial({color:'#2a3036',roughness:.36,metalness:.5,envMapIntensity:1.5})
  deckMaterial.onBeforeCompile = shader => {
    shader.vertexShader = 'attribute vec4 lane;attribute vec3 tint;varying vec3 vLane,vTint;varying float vEdge;\n'+shader.vertexShader.replace('#include <begin_vertex>','#include <begin_vertex>\nvLane=lane.xyz;vEdge=lane.w;vTint=tint;')
    shader.fragmentShader = 'varying vec3 vLane,vTint;varying float vEdge;float dHash(vec2 p){p=fract(p*vec2(123.34,456.21));p+=dot(p,p+45.32);return fract(p.x*p.y);}\n'+shader.fragmentShader
      .replace('#include <color_fragment>',`
        float u=vLane.x,px=fwidth(vLane.y)+fwidth(u)+.0001,far_=smoothstep(.03,.22,px),top_=vLane.z;
        vec2 q=vec2(u/1.15+.5,vLane.y/2.3),id=floor(q),e=min(fract(q),1.-fract(q))*vec2(1.15,2.3);
        float joint=smoothstep(.016+px*.6,.0,min(e.x,e.y))*(1.-far_)*top_;
        float bolt=smoothstep(.045,.03,length(e-.13))*(1.-far_)*top_;
        float grip=step(abs(u),1.05)*top_*(1.-far_)*smoothstep(.28,.36,abs(fract((u+vLane.y)*3.1)-.5)*2.)*smoothstep(.28,.36,abs(fract((u-vLane.y)*3.1)-.5)*2.);
        diffuseColor.rgb*=mix(1.,.72+.5*dHash(id),top_*(1.-far_*.6));
        diffuseColor.rgb*=1.-.8*joint;diffuseColor.rgb+=vec3(.05)*bolt;diffuseColor.rgb*=1.+.28*grip;`)
      .replace('#include <roughnessmap_fragment>','#include <roughnessmap_fragment>\nroughnessFactor=mix(roughnessFactor+(dHash(id+4.)-.5)*.16*(1.-far_),.7,max(joint,grip*.5));')
      .replace('#include <emissivemap_fragment>',`#include <emissivemap_fragment>
        totalEmissiveRadiance+=vTint*top_*(.30*exp(-max(vEdge,0.)*3.2)+.055*exp(-max(vEdge,0.)*.7))*(1.-.6*joint);`)
  }
  const edgeMaterial = new T.MeshBasicMaterial({vertexColors:true})
  // A strip of deck between s0 and s1 with side walls. Colours of the edge lights run from one path to the next.
  function deck(group,s0,s1,y,from,to){
    const n = Math.max(2,Math.ceil((s1-s0)/1.1)), top = [], lanes = [], tints = [], glowing = [], colors = []
    const a = new T.Color(from).multiplyScalar(1.45), b = new T.Color(to).multiplyScalar(1.45)
    const cut = []
    for(let i=0;i<=n;i++){
      const s = s0+(s1-s0)*i/n
      cut.push({s,x:centre(s),y:y(s),w:half(s),c:a.clone().lerp(b,i/n)})
    }
    const quad = (list,p,q,r,o) => list.push(...p,...q,...r,...p,...r,...o)
    for(let i=0;i<n;i++){
      const p = cut[i], q = cut[i+1]
      if(inGap((p.s+q.s)/2)) continue
      const at = (c,u,h) => [c.x+u*c.w,c.y+h,-c.s]
      // The distance to the nearest edge has its crest in the middle, so the top consists of two halves.
      for(const [l,r] of [[-1,0],[0,1]]){
        quad(top,at(p,l,0),at(p,r,0),at(q,r,0),at(q,l,0))
        const mark = (c,u) => [u*c.w,c.s,1,(1-Math.abs(u))*c.w]
        quad(lanes,mark(p,l),mark(p,r),mark(q,r),mark(q,l))
        tints.push(...[p,p,q,p,q,q].flatMap(({c})=>[c.r,c.g,c.b]))
      }
      quad(top,at(p,1,-.55),at(q,1,-.55),at(q,1,0),at(p,1,0))
      quad(top,at(q,-1,-.55),at(p,-1,-.55),at(p,-1,0),at(q,-1,0))
      quad(top,at(p,-1,-.55),at(q,-1,-.55),at(q,1,-.55),at(p,1,-.55))
      if(i===0||inGap(p.s-1)) quad(top,at(p,-1,-.55),at(p,1,-.55),at(p,1,0),at(p,-1,0))
      if(i===n-1||inGap(q.s+1)) quad(top,at(q,1,-.55),at(q,-1,-.55),at(q,-1,0),at(q,1,0))
      // Sides and bottom have no pattern.
      while(lanes.length/4<top.length/3) lanes.push(0,0,0,9)
      while(tints.length<top.length) tints.push(0,0,0)
      for(const side of [-1,1]){
        const line = (c,o,h) => [c.x+side*(c.w-o),c.y+h,-c.s]
        const strip = side<0
          ? [line(p,.02,.02),line(p,.14,.02),line(q,.14,.02),line(q,.02,.02)]
          : [line(p,.14,.02),line(p,.02,.02),line(q,.02,.02),line(q,.14,.02)]
        quad(glowing,...strip)
        colors.push(...[p,p,q,p,q,q].flatMap(({c})=>[c.r,c.g,c.b]))
      }
    }
    const surface = new T.BufferGeometry()
    surface.setAttribute('position',new T.BufferAttribute(new Float32Array(top),3))
    surface.setAttribute('lane',new T.BufferAttribute(new Float32Array(lanes),4))
    surface.setAttribute('tint',new T.BufferAttribute(new Float32Array(tints),3))
    surface.computeVertexNormals()
    const edges = new T.BufferGeometry()
    edges.setAttribute('position',new T.BufferAttribute(new Float32Array(glowing),3))
    edges.setAttribute('color',new T.BufferAttribute(new Float32Array(colors),3))
    for(const mesh of [new T.Mesh(surface,deckMaterial),new T.Mesh(edges,edgeMaterial)]){
      mesh.userData.own = 'shape'
      group.add(mesh)
    }
  }
  const chevron = new T.BufferGeometry()
  chevron.setAttribute('position',new T.BufferAttribute(new Float32Array([
    -.5,0,.3, 0,0,-.1, 0,0,-.35, -.5,0,.3, 0,0,-.35, -.5,0,.05,
    .5,0,.3, .5,0,.05, 0,0,-.35, .5,0,.3, 0,0,-.35, 0,0,-.1]),3))

  function buildRamp(i){
    const stop = stops[i], group = new T.Group()
    const final = i===stops.length-1||stops[i+1].kind!=='foot'
    const s0 = stop.at+FLAT, s1 = final ? endS()+.6 : s0+PITCH-2*FLAT
    const to = stops[Math.min(i+1,stops.length-1)]
    deck(group,s0,s1,height,stop.color,to.color)
    for(let s=s0+1.5;s<s1-1;s+=3.4){
      if(inGap(s)||inGap(s+.6)||inGap(s-.6)) continue
      const arrow = new T.Mesh(chevron,lamp(to.color,.6))
      const ahead = s+.5
      arrow.position.set(centre(s),height(s)+.03,-s)
      arrow.lookAt(centre(ahead)*2-centre(s)*1,height(ahead)*2-height(s)+.03,-(ahead*2-s))
      arrow.rotateY(Math.PI)
      group.add(arrow)
    }
    const ramp = stop.ramp, moving = {}
    if(ramp){
      const y = ramp.at?height(ramp.at):0, x = ramp.at?centre(ramp.at):0
      if(ramp.kind==='gap'){
        for(const end of [-2,2]) box(group,lamp(RED,1.6),centre(ramp.at+end),height(ramp.at+end)+.03,-(ramp.at+end*1.06),narrow()*2-.3,.04,.12)
      }
      if(ramp.kind==='beams') for(const s of ramp.spots){
        box(group,lamp(RED,2),centre(s),height(s)+.5,-s,narrow()*2,.09,.09)
        for(const side of [-1,1]) box(group,metal('#3a4246'),centre(s)+side*narrow(),height(s)+.35,-s,.26,.7,.36)
      }
      if(ramp.kind==='sweep'){
        moving.sweep = new T.Group()
        moving.sweep.position.set(x,y,-ramp.at)
        box(moving.sweep,lamp(RED,1.7),0,1.2,0,1.5,2.4,.1)
        box(moving.sweep,metal('#3a4246'),0,2.5,0,1.7,.22,.4)
        box(moving.sweep,metal('#3a4246'),0,.06,0,1.7,.12,.4)
        group.add(moving.sweep)
      }
      const p = stop.pad
      if(p!=null){
        const pad = box(group,lamp('#ffbb58',.85),centre(p),height(p)+.04,-p,2.4,.05,1.8)
        pad.rotation.x = Math.atan2(height(p+1)-height(p-1),2)
      }
      moving.bugs = stop.bugs.map(()=>{
        const bug = makeBug()
        group.add(bug)
        return bug
      })
      moving.bits = layBits(group,stop)
      if(final&&mission&&!real){
        moving.goal = new T.Mesh(new T.TorusGeometry(2.3,.16,14,60),lamp(GREEN,1.7))
        moving.goal.position.set(centre(endS()-5),height(endS())+2.2,-(endS()-5))
        group.add(moving.goal)
      }
      if(final&&mission&&real){
        // A pole with a flag, like at the end of a level
        const s = flagS()
        moving.goal = new T.Group()
        moving.goal.position.set(centre(s)+(pad?-3.4:0),height(s),-s)
        box(moving.goal,metal('#4a5459'),0,.2,0,1,.4,1)
        box(moving.goal,metal('#dfe7ea',.3,.5),0,3.4,0,.13,6.4,.13)
        const knob = new T.Mesh(bitShape,lamp('#ffd873',1.05))
        knob.position.y = 6.8
        const flag = plate('ACK',1.5,2.4,{color:'#101314',background:GREEN,border:GREEN,size:80})
        flag.material.side = T.DoubleSide
        flag.position.set(1.28,5.6,0)
        moving.goal.add(knob,flag)
        group.add(moving.goal)
      }
      if(final&&pad) buildPad(group)
    }
    if(ramp?.kind==='spin'){
      const y = height(ramp.at), x = centre(ramp.at)
      moving.spin = new T.Group()
      moving.spin.position.set(x,y,-ramp.at)
      box(moving.spin,lamp(RED,1.9),0,.42,0,BAR*2,.16,.16)
      for(const side of [-1,1]) box(moving.spin,metal('#3a4246'),side*(BAR-.1),.42,0,.3,.34,.34)
      box(moving.spin,metal('#3a4246'),0,.42,0,.56,.84,.56)
      box(moving.spin,lamp('#ffbb58',1.4),0,.87,0,.3,.08,.3)
      group.add(moving.spin)
    }
    if(ramp?.kind==='spring'){
      moving.spring = new T.Group()
      moving.spring.position.set(centre(ramp.at),height(ramp.at),-ramp.at)
      moving.spring.rotation.x = Math.atan2(height(ramp.at+1)-height(ramp.at-1),2)
      const plateau = box(moving.spring,lamp('#4ee08a',1.1),0,.2,0,2.6,.1,1.7)
      plateau.name = 'top'
      box(moving.spring,metal('#3a4246'),0,.06,0,2.9,.12,2)
      for(const side of [-1,1]) for(const k of [-1,1]) box(moving.spring,metal('#8b979d',.3,.7),side*1.05,.13,k*.6,.14,.16,.14)
      group.add(moving.spring)
    }
    course.add(grounded(group))
    return {group,...moving}
  }
  const bitShape = new T.OctahedronGeometry(.24)
  const flagS = () => pad?pad.s-8.5:endS()-5
  // The calm mission has small crystals, the Real Game Mode coins. In flight they are large, to be seen from far away.
  const gold = new T.MeshStandardMaterial({color:'#ffc53d',roughness:.5,metalness:.55,emissive:'#c47a12',emissiveIntensity:.55})
  const discShape = join(new T.CylinderGeometry(1,1,.2,30).rotateX(Math.PI/2),
    ...[-1,1].map(side=>new T.TorusGeometry(.78,.11,8,30).translate(0,0,side*.08)))
  // Several shapes as one, so a coin is a single draw call
  function join(...shapes){
    const flat = shapes.map(shape=>shape.toNonIndexed()), whole = new T.BufferGeometry()
    for(const name of ['position','normal'])
      whole.setAttribute(name,new T.BufferAttribute(new Float32Array(flat.flatMap(shape=>[...shape.attributes[name].array])),3))
    return whole
  }
  function layBits(group,stop){
    const small = real&&stop.kind==='foot'
    return stop.bits.map(bit=>{
      const mesh = new T.Mesh(real?discShape:bitShape,real?gold:lamp('#ffd873',1.05))
      if(small) mesh.scale.setScalar(.36)
      mesh.position.set(centre(bit.s)+bit.u,height(bit.s)+bit.h,-bit.s)
      mesh.visible = !bit.taken
      group.add(mesh)
      return mesh
    })
  }
  // The launch pad with lights that run towards the edge
  function buildPad(group){
    const base = new T.Group()
    base.position.set(pad.x,pad.y,-pad.s)
    const ring = new T.Mesh(new T.RingGeometry(3.1,3.35,60),lamp('#ffbb58',1.6))
    ring.rotation.x = -Math.PI/2
    ring.position.y = .05
    ring.userData.own = 'shape'
    base.add(ring)
    for(const side of [-1,1]) for(let k=0;k<5;k++){
      box(base,metal('#3a4246'),side*5.2,.25,3-k*2.1,.5,.5,.9)
      box(base,lamp('#ffbb58',2),side*5.2,.56,3-k*2.1,.34,.1,.6)
    }
    box(base,lamp(RED,1.8),0,.04,-6.2,14,.05,.2)
    group.add(base)
  }

  // Turns the still boxes of a group into one draw call for each material.
  function batch(group){
    const sets = new Map()
    for(const node of group.children) if(node.geometry===unit&&!node.children.length&&!node.userData.way){
      if(!sets.has(node.material)) sets.set(node.material,[])
      sets.get(node.material).push(node)
    }
    for(const [material,nodes] of sets) if(nodes.length>1){
      const mesh = new T.InstancedMesh(unit,material,nodes.length)
      nodes.forEach((node,i)=>{ node.updateMatrix(); mesh.setMatrixAt(i,node.matrix) })
      group.remove(...nodes)
      group.add(mesh)
    }
  }
  function rack(group,node,u,z,color){
    const base = new T.Group()
    base.position.set(u,0,z)
    box(base,metal('#30373b'),0,.1,0,2.6,.2,2.6)
    box(base,lamp(color),0,.23,0,2.3,.05,2.3)
    if(node.kind==='internet'){
      const globe = new T.LineSegments(globeShape,new T.LineBasicMaterial({color:new T.Color(color).multiplyScalar(1.3)}))
      globe.position.y = 2.1
      globe.name = 'globe'
      const core = new T.Mesh(sphereShape,metal('#4a3216',.6,.1))
      core.scale.setScalar(1.38)
      globe.add(core)
      base.add(globe)
    }else{
      box(base,metal('#1b1f22',.5,.5),0,1.95,0,1.9,3.4,1.8)
      for(let k=0;k<8;k++){
        const y = .55+k*.4
        box(base,metal(k%3===1?'#4a5459':'#3a4246',.45,.5),0,y,.88,1.7,.32,.14)
        box(base,lamp(color,1.3),.62,y,.965,.22,.06,.02)
        for(let v=0;v<3;v++) box(base,metal('#14181a'),-.62+v*.3,y,.96,.2,.16,.02)
      }
    }
    const caption = sign((node.kind==='internet'?'Internet · ':'')+node.name,.62,{color,size:56,maxWidth:760})
    caption.position.set(0,node.kind==='internet'?4:4.25,0)
    base.add(caption)
    batch(base)
    group.add(base)
  }
  // One question block for every port
  const askFace = (()=>{
    const canvas = document.createElement('canvas'), g = canvas.getContext('2d')
    canvas.width = canvas.height = 128
    g.fillStyle = '#eda72c'
    g.fillRect(0,0,128,128)
    g.strokeStyle = '#8a5410'
    g.lineWidth = 8
    g.strokeRect(4,4,120,120)
    g.fillStyle = '#8a5410'
    for(const [x,y] of [[18,18],[110,18],[18,110],[110,110]]) g.fillRect(x-5,y-5,10,10)
    g.font = `800 92px ${mono}`
    g.textAlign = 'center'
    g.textBaseline = 'middle'
    g.fillText('?',68,73)
    g.fillStyle = '#fff8e2'
    g.fillText('?',64,69)
    const map = new T.CanvasTexture(canvas)
    map.colorSpace = T.SRGBColorSpace
    return new T.MeshStandardMaterial({map,roughness:.5,emissive:'#eda72c',emissiveMap:map,emissiveIntensity:.35})
  })()
  function makeBlock(group,block){
    const mesh = new T.Group(), used = new T.Group()
    mesh.position.set(block.u,BLOCK_Y+.5,BLOCK_S)
    const ask = box(mesh,askFace,0,0,0,1,1,1)
    box(used,metal('#59646a',.6,.4),0,0,0,1,1,1)
    const label = plate(block.port,.5,1.42,{size:60})
    label.position.z = .53
    used.add(label)
    mesh.add(used)
    mesh.userData = {ask,used}
    group.add(mesh)
    return mesh
  }
  const roundShape = new T.RoundedBoxGeometry(1,1,1,4,.18)
  const domeShape = new T.SphereGeometry(.5,20,10,0,Math.PI*2,0,Math.PI/2)
  function part3(parent,shape,material,x,y,z,w,h,d){
    const mesh = new T.Mesh(shape,material)
    mesh.position.set(x,y,z)
    mesh.scale.set(w,h,d)
    parent.add(mesh)
    return mesh
  }
  // Ziggy is made of the same bricks as the wall.
  function makeGuard(group){
    const guard = new T.Group(), brick = metal('#c25a41',.8,.05), dark = metal('#2a3034')
    part3(guard,roundShape,brick,0,.82,0,1.05,1.1,.8)
    for(const y of [.62,.98]) box(guard,metal('#8f3627',.9,0),0,y,0,1.06,.035,.81)
    part3(guard,domeShape,metal('#ffbb58',.35,.3),0,1.33,0,1.2,.75,1)
    box(guard,metal('#e09a34',.4,.3),0,1.34,.1,1.25,.07,1.15)
    for(const side of [-1,1]){
      part3(guard,sphereShape,metal('#f6f4ee',.4,0),side*.2,1.06,.38,.11,.13,.07)
      part3(guard,sphereShape,dark,side*.18,1.05,.47,.045,.06,.03)
      part3(guard,roundShape,dark,side*.27,.12,.05,.34,.24,.5)
    }
    box(guard,dark,0,.74,.41,.3,.05,.03)
    const arm = new T.Group()
    arm.position.set(.55,.95,0)
    part3(arm,roundShape,brick,0,-.28,0,.2,.6,.24)
    const shield = part3(guard,roundShape,metal('#7fd8ff',.35,.3),-.66,.68,.2,.14,.72,.6)
    box(shield,lamp('#ffffff',1),-.52,0,0,.1,.5,.14)
    const mark = sign('?',.62,{color:'#ffbb58',size:64})
    mark.position.y = 2.25
    guard.add(arm,mark)
    guard.position.set(GUARD_U,0,GUARD_S)
    guard.scale.setScalar(1.15)
    guard.userData = {arm,mark}
    group.add(guard)
    return guard
  }
  function makeBug(){
    const bug = new T.Group(), shell = metal('#a93bb5',.45,.1), dark = metal('#1d2225')
    part3(bug,domeShape,shell,0,.22,0,1.15,1.15,1.05)
    box(bug,dark,0,.24,0,1.1,.08,1)
    for(const side of [-1,1]){
      part3(bug,sphereShape,metal('#f6f4ee',.4,0),side*.2,.45,.42,.11,.12,.06)
      part3(bug,sphereShape,dark,side*.17,.43,.49,.05,.06,.03)
      box(bug,dark,side*.2,.62,.44,.24,.06,.05).rotation.z = side*.45
      for(const z of [-.25,.25]) box(bug,dark,side*.42,.1,z,.2,.2,.16)
    }
    return bug
  }
  const globeShape = new T.WireframeGeometry(new T.SphereGeometry(1.45,14,9))
  const sphereShape = new T.SphereGeometry(1,24,16)

  const brickShape = new T.BoxGeometry(1,.46,.7)
  const brickColors = ['#a8432f','#b94f38','#9c3d2c','#c25a41','#8f3627'].map(c=>new T.Color(c))
  const brickMaterial = new T.MeshStandardMaterial({color:'#fff',roughness:.85})
  function bricks(group,doors){
    const spots = [], end = side()
    for(let row=0;row<WALL*2;row++){
      // The openings split the lower rows into piers. Every other row is shifted by half a brick.
      let from = -end
      const holes = row*.5<DOOR?doors:[]
      for(const to of [...holes.map(d=>d.u-d.w/2),end]){
        for(let x=from,k=0;x<to-.01;k++){
          const size = Math.min(k===0&&row%2?.5:1,to-x)
          spots.push([x+size/2,row*.5+.25,size,row])
          x += size
        }
        const hole = holes.find(d=>d.u-d.w/2===to)
        if(hole) from = hole.u+hole.w/2
      }
    }
    const wall = new T.InstancedMesh(brickShape,brickMaterial,spots.length)
    spots.forEach(([x,y,size,row],n)=>{
      place.position.set(x,y,0)
      place.scale.set(size-.04,1,1)
      place.updateMatrix()
      wall.setMatrixAt(n,place.matrix)
      wall.setColorAt(n,brickColors[Math.floor(random(n+row)*brickColors.length)])
    })
    place.scale.setScalar(1)
    group.add(wall)
  }
  function buildStation(i){
    const stop = stops[i], group = new T.Group(), g = stop.at
    if(stop.kind!=='foot'){
      const built = stop.kind==='core'?flight.buildCore(stop):flight.buildGate(stop)
      course.add(built.group)
      return {parcels:[],globes:[],...built}
    }
    const landing = new T.Group()
    // The landing is drawn in place, everything else around the gate.
    deck(landing,i===0?START-.6:g-FLAT,g+FLAT,()=>0,stop.color,stop.color)
    landing.position.set(-stop.x,0,g)
    group.add(landing)
    group.position.set(stop.x,stop.level,-g)
    bricks(group,stop.doors)
    box(group,metal('#3a4246'),0,WALL+.12,0,side()*2+.4,.24,1)
    box(group,lamp(stop.color),0,WALL+.28,0,side()*2+.4,.07,.25)
    const fields = stop.doors.map(door=>{
      const frame = mission?'#dfe7ea':stop.color
      // Dark lining with a thin light in front. The camera passes close by, a glowing lining would fill the screen.
      for(const side of [-1,1]){
        box(group,metal('#2a3034'),door.u+side*(door.w/2+.04),DOOR/2,0,.12,DOOR,.8)
        box(group,lamp(frame,1.2),door.u+side*(door.w/2+.05),DOOR/2,.41,.12,DOOR,.04)
      }
      box(group,metal('#2a3034'),door.u,DOOR+.04,0,door.w+.2,.12,.8)
      box(group,lamp(frame,1.2),door.u,DOOR+.05,.41,door.w+.22,.12,.04)
      const field = new T.Mesh(new T.PlaneGeometry(door.w,DOOR),fieldMaterial(mission?'#8fb4c4':stop.color,time))
      field.position.set(door.u,DOOR/2,0)
      field.userData.own = true
      group.add(field)
      const label = plate(door.label,.86,door.w+1.3,{color:mission?INK:stop.color,size:72})
      label.position.set(door.u,4.08,.4)
      group.add(label)
      return field
    })
    let shield = null
    if(real){
      shield = new T.Mesh(new T.PlaneGeometry(WALLS*2+5,RIM-PIT),shieldMaterial(mission?'#8fb4c4':stop.color,time))
      const middle = (RIM+PIT)/2-stop.level
      shield.material.uniforms.hole.value = new T.Vector3(side(),-.55-middle,WALL+.3-middle)
      shield.position.y = middle
      shield.userData.own = true
      group.add(shield)
    }
    const {a,b} = stop.link
    rack(group,a,-RACK_U,RACK_S,tintOf(a,false))
    rack(group,b,RACK_U,-RACK_S,tintOf(b,true))
    const guard = real?makeGuard(group):null
    const blocks = stop.blocks?.map(block=>makeBlock(group,block))
    const parcels = []
    if(!mission||stop.solved){
      const u = stop.doors.find(d=>d.right).u
      const way = [[-RACK_U+1.3,RACK_S],[u,3],[u,-3],[RACK_U-1.3,-RACK_S]]
      for(let k=0;k<3;k++){
        const [x0,z0] = way[k], [x1,z1] = way[k+1]
        const c = k===0?tintOf(a,false):k===2?tintOf(b,true):stop.color
        const cable = box(group,lamp(c,1),(x0+x1)/2,.035,(z0+z1)/2,.12,.03,Math.hypot(x1-x0,z1-z0))
        cable.rotation.y = Math.atan2(x1-x0,z1-z0)
      }
      for(let k=0;k<4;k++){
        const parcel = box(group,lamp('#ffffff',1.2),0,.22,0,.26,.26,.26)
        parcel.userData.way = way
        parcels.push(parcel)
      }
    }
    batch(group)
    course.add(grounded(group))
    const globes = []
    group.traverse(node=>{ if(node.name==='globe') globes.push(node) })
    return {group,fields,parcels,globes,guard,blocks,shield}
  }
  function dropChunks(){
    for(const chunk of chunks.values()){ discard(chunk.station.group); discard(chunk.ramp.group) }
    chunks.clear()
  }
  function refresh(i){
    const chunk = chunks.get(i)
    if(!chunk) return
    discard(chunk.station.group)
    chunk.station = buildStation(i)
  }
  function buildWay(i){
    const stop = stops[i]
    if(stop.kind==='foot') return buildRamp(i)
    const leg = flight.buildLeg(stop)
    leg.bits = layBits(leg.group,stop)
    course.add(leg.group)
    return leg
  }
  // Prepares all shaders before they are needed, so the picture does not stop when the first firewall or the core
  // comes into view. For that, one of each is built and thrown away again.
  function warmUp(){
    const early = [stops.findIndex(stop=>stop.kind==='fly'),stops.findIndex(stop=>stop.kind==='core')].filter(i=>i>=0)
      .flatMap(i=>[buildStation(i).group,buildWay(i).group])
    renderer.setRenderTarget(LEVELS[pace_.level][1]?target:null)
    renderer.compile(scene,lens)
    renderer.compile(new T.Mesh(new T.PlaneGeometry().deleteAttribute('normal'),rush.material),lens)
    renderer.setRenderTarget(null)
    early.forEach(discard)
  }
  // Only the part of the course around the player exists.
  function lay(){
    const at = gateNear(player.s), ahead = real?6:4
    const wanted = (i,more) => stops[i].kind==='foot'?i>=at-2&&i<=at+ahead+more:stops[i].at>player.s-70&&stops[i].from<player.s+(more?380:340)
    for(const [i,chunk] of chunks) if(!wanted(i,1)){
      discard(chunk.station.group)
      discard(chunk.ramp.group)
      chunks.delete(i)
    }
    for(let i=0;i<stops.length;i++) if(!chunks.has(i)&&wanted(i,0)) chunks.set(i,{station:buildStation(i),ramp:buildWay(i)})
  }

  /* State of the player */

  const keys = new Set()
  const player = {fly:false,h:0,s:-14,u:0,y:0,vs:0,vu:0,vy:0,grounded:true,heading:0,stride:0,boost:0,hurt:0,squash:0,coyote:0,air:0,twice:false,twirl:0,dash:0,rest:0,slam:false,float:false}
  const view = {yaw:0,turn:0,u:0,y:0,fov:62,shake:0,first:false}
  // A soft spot of light for flames, flashes and steam
  const glow = (()=>{
    const canvas = document.createElement('canvas'), g = canvas.getContext('2d')
    canvas.width = canvas.height = 128
    const light = g.createRadialGradient(64,64,0,64,64,64)
    for(const [at,a] of [[0,1],[.18,.72],[.45,.2],[1,0]]) light.addColorStop(at,`rgba(255,255,255,${a})`)
    g.fillStyle = light
    g.fillRect(0,0,128,128)
    return new T.CanvasTexture(canvas)
  })()
  const trench = createTrench({scene,lens,time,fog:fogUniforms,track,metal,lamp,box,reduce,glow})
  const flight = createFlight({
    scene,lens,time,track,trench,metal,lamp,box,plate,portSign,glow,makeBug,brickMaterial,brickColors,burst,sound,reduce,t,player,keys,
    makeField:color=>fieldMaterial(color,time),
    events:{
      mission:()=>mission,stops:()=>stops,answer,flash,delivered:()=>finish('delivered'),
      radio:(key,who)=>{ if(mission) radio(guide.radio(key),4.6,who) },
      hurt(cost,kind){
        flash(RED)
        if(mission) mission.ttl -= cost
        const text = {spam:'Spam!',crash:t('Autsch!','Ouch!'),wall:t('Da ist Mauer.','That is a wall.'),late:t('Zu spät gezündet','Fired too late')}[kind]
        toast(mission?`TTL −${cost}`:text,RED,mission?text:'')
        if(kind==='late') radio(guide.radio('late'))
      },
      killed(points,text){
        coins++
        if(mission){ mission.score += points; showScore() }
        toast(text+(mission?` · +${points}`:''),GREEN)
      }
    }
  })
  try { flight.state.pro = localStorage.getItem('nutaflow_walk_pro')==='on' } catch { /* Storage can be disabled. */ }
  let zoom = 1, last = 0, idle = 0, stale = true, jumpAsked = 0, tangentYaw = 0
  function placeAt(s){
    flight.clear()
    Object.assign(player,{fly:false,s,u:0,y:height(s),vs:0,vu:0,vy:0,grounded:true,heading:0,boost:0,hurt:0,falling:false,air:0,twice:false,twirl:0,dash:0,rest:0,slam:false,float:false})
    game.angle = 0
    game.horizon = .44
    view.yaw = tangent(s)
    view.turn = view.u = 0
    view.y = player.y
    stale = true
  }
  const tangent = s => Math.atan2(centre(s+2.5)-centre(s-2.5),5)

  /* Rules of the mission */

  // The episodes of the Real Game Mode. The last one that was played stays on.
  const progress = createProgress('nutaflow_walk_levels')
  let episode = EPISODES[0]
  // An episode asks for its own services first. The other half stays a surprise.
  function questionsOf(){
    const {prefer} = episode
    if(!real||!prefer) return buildQuestions(page.bundles(),allowedFor)
    const all = buildQuestions(page.bundles(),allowedFor,400)
    const text = ({link,answer}) => { const {row} = serviceOf(link,answer); return [row.Product,row.Service,link.a.name,link.b.name,answer].join(' ') }
    const liked = all.filter(q=>prefer.test(text(q))).slice(0,Math.ceil(LENGTH/2))
    return shuffle([...liked,...all.filter(q=>!liked.includes(q)).slice(0,LENGTH-liked.length)])
  }

  const best = {
    // The trench run gives more points than the mission on foot, so it has its own best score.
    get key(){return real?'nutaflow_walk_best_flight':'nutaflow_walk_best'},
    get(){
      let old = 0
      try { old = Number(localStorage.getItem(this.key))||0 } catch { /* Storage can be disabled. */ }
      return !real?old:Math.max(progress.of(episode.key).score,episode===EPISODES[0]?old:0)
    },
    set(v){ if(!real) try { localStorage.setItem(this.key,String(v)) } catch { /* Storage can be disabled. */ } }
  }
  function allowedFor(link){
    // All rules count here, not only the filtered ones. A port that another product allows is not a wrong answer.
    const names = new Set()
    for(const r of page.rows()){
      if(page.endpoint(r,'Source').id===link.a.id&&page.endpoint(r,'Destination').id===link.b.id)
        for(const name of page.channels(r)) names.add(name)
    }
    return [...names]
  }
  function serviceOf(link,answer){
    const row = link.indices.map(i=>page.rows()[i]).find(r=>page.channels(r).includes(answer))
    return {row,text:[row.Product,row.Service].filter(Boolean).join(' · ')}
  }
  function startMission(key){
    chooser.hide()
    episode = EPISODES.find(e=>e.key===key)||episode
    if(real) trench.settle(episode.world)
    pace_.renew()
    $('gameStory').hidden = true
    hud.style.setProperty('--tone',real?episode.tone:'#ffbb58')
    const questions = questionsOf()
    if(!questions.length){
      toast(t('Für diese Auswahl gibt es keine Ports zum Abfragen.','This selection has no ports to ask for.'),RED)
      return
    }
    sound.wake()
    keys.clear()
    mission = {phase:'count',count:2.4,ttl:rules().ttl,shields:SHIELDS,score:0,streak:0,bestStreak:0,flag:0,first:0,elapsed:0,log:[],paused:false}
    trench.space(false)
    const kinds = shuffle(real?['gap','beams','sweep','bugs','spin','spring']:['gap','beams','sweep'])
    stops = questions.map(({link,answer,options},i)=>({
      link,answer,kind:'foot',at:i*PITCH,x:bendAt(i),level:3,
      color:page.colorOf(page.rows()[link.indices[0]]),
      solved:false,tries:0,...serviceOf(link,answer),
      doors:options.map((name,k)=>({u:(k-1)*4.6,w:2.8,label:name,right:name===answer,denied:false,open:0,wanted:0}))
    }))
    // A gap uphill could not be jumped, so those ramps lead gently down.
    stops.forEach((stop,i)=>{
      if(!i) return
      const change = kinds[(i-1)%kinds.length]==='gap'?-2.5*Math.random():(1.5+2.5*Math.random())*(Math.random()<.35?-1:1)
      stop.level = clamp(stops[i-1].level+change,0,12)
    })
    // The Real Game Mode begins on foot. Then the packet boards a glider and flies through the trench to the core.
    const count = stops.length, foot = !real||count<2?count:count>=10?3:count>=6?2:1
    const last = stops[foot-1]
    pad = foot===count?null:{s:foot*PITCH,x:bendAt(foot),y:clamp(last.level+(kinds[(foot-1)%kinds.length]==='gap'?-1:1),1,12)}
    layWay(pad?flight.plan(stops,foot,pad,episode):[])
    if(real) trench.zone('start',true)
    stops.slice(0,foot).forEach((stop,i)=>{
      const from = stop.at+FLAT
      const kind = i===stops.length-1?'none':kinds[i%kinds.length]
      stop.ramp = layRamp(from,kind)
      stop.pad = kind==='gap'?from+4.5:['none','spring'].includes(kind)?null:from+18
      fill(stop,i,kind)
    })
    dropChunks()
    placeAt(-14)
    if(pad){ flight.park(pad.s); warmUp() }
    hush()
    document.body.classList.add('mission')
    askButton()
    panel(null)
    $('gameToast').classList.remove('on')
    showQuestion()
    showScore()
    sound.tick(false)
    $('scene').focus({preventScroll:true})
    stale = true
  }
  // A spring throws the packet over the rest of the ramp, the turning bar has to be jumped before its reach begins.
  const layRamp = (from,kind) => kind==='spring'?{kind,at:from+8,spots:[]}:{kind,at:from+11,spots:kind==='spin'?[from+9.7]:pair(from+11)}
  // The places of two beams or bugs around the middle of a ramp
  const pair = at => [at-rules().beam,at+rules().beam]
  // Coins and bugs on the ramp after a gate
  function fill(stop,i,kind){
    const from = stop.at+FLAT, at = from+11
    // Coins above a beam draw the jump that clears it.
    if(real&&kind==='beams') stop.bits = pair(at).flatMap(s=>[-1.9,0,1.9].map(d=>({s:s+d,u:0,h:d?1.15:2.1,taken:false})))
    else if(kind==='spring') stop.bits = Array.from({length:8},(_,k)=>{ const q = .14+k*.15, s = stop.ramp.at+q*RUN; return {s,u:0,h:Math.max(.75,.7+height(stop.ramp.at)-height(s)+SPRING*q-FLOAT/2*q*q),taken:false} })
    else stop.bits = i===stops.length-1?[]:[0,1,2,3,4].map(k=>{
      const s = from+6+k*2.5
      const arc = kind==='gap'?Math.max(0,1.6-Math.abs(s-at)*.35):0
      return {s,u:kind==='gap'?0:Math.sin(i*2+k*.9)*1.3,h:.75+arc,taken:false}
    })
    stop.bugs = kind==='bugs'?pair(at).map((s,k)=>({s,phase:k*2+i,flat:0})):[]
  }
  const currentGate = () => stops.findIndex(stop=>!stop.solved)
  function answer(i,k){
    const stop = stops[i], door = stop.doors[k], walking = stop.kind==='foot'
    if(door.denied||stop.solved||mission.phase!=='run') return
    stop.tries++
    const z = -stop.at, y = stop.level+(door.h??1.6)
    if(door.right){
      stop.solved = true
      door.wanted = 1
      mission.streak++
      mission.bestStreak = Math.max(mission.bestStreak,mission.streak)
      if(stop.tries===1) mission.first++
      const points = 100*Math.min(5,mission.streak)
      mission.score += points
      mission.ttl = Math.min(BOARDING,mission.ttl+rules().gate)
      mission.log.push(stop)
      sound.open()
      burst(stop.x+door.u,y,z,GREEN,46,walking?8:16)
      toast(`${door.label} ${t('freigegeben','allowed')} · +${points}`,GREEN,stop.text)
      if(walking) refresh(i)
      const field = chunks.get(i)?.station.fields[k]
      field?.material.uniforms.color.value.set(GREEN)
    }else{
      door.denied = true
      mission.shields--
      mission.streak = 0
      if(walking) knock(-11)
      flash(RED)
      sound.deny()
      burst(stop.x+door.u,y,z,RED,30,walking?7:14)
      const field = chunks.get(i)?.station.fields[k]
      field?.material.uniforms.color.value.set(RED)
      if(field) field.material.uniforms.flash.value = 1
      toast(`${door.label} ${t('verworfen','dropped')}`,RED,mission.shields?'':t('Kein Schild mehr','No shields left'))
      if(!mission.shields) finish('dropped')
    }
    showQuestion()
    showScore()
  }
  function knock(speed){
    player.vs = speed
    player.vy = 4.5
    player.grounded = false
    player.boost = 0
    player.hurt = .7
    view.shake = 1
  }
  function hit(){
    if(player.hurt>0||player.dash>0) return
    const cost = rules().hit
    if(mission) mission.ttl -= cost
    knock(-8)
    sound.hit()
    burst(centre(player.s)+player.u,player.y+.8,-player.s,RED,16)
    toast(mission?`TTL −${cost}`:t('Autsch!','Ouch!'),RED)
  }
  // Whoever has used the second jump does not need to be told about it any more.
  let skilled = false
  const secondJump = () => t('In der Luft kannst du noch einmal springen.','You can jump once more in the air.')
  // The packet fell off the path and starts again at the last safe spot.
  function resend(){
    const g = gateNear(player.s), rest = player.s-stops[g].at, onPad = pad&&player.s>pad.s-FLAT
    const passed = rest>-1&&(!mission||stops[g].solved)
    placeAt(Math.max(START+3,onPad?pad.s-10:Math.abs(rest)<FLAT+2?stops[g].at+(passed?3:-11):stops[Math.max(0,legOf(player.s))].at+FLAT-3))
    if(pad) flight.park(pad.s)
    burst(centre(player.s),player.y+.8,-player.s,'#7ff5e2',18)
    const cost = rules().fall
    if(mission) mission.ttl -= cost
    const udp = !mission&&/^UDP/.test(stops[g].link.channel)
    toast(mission?`TTL −${cost}`:udp?t('UDP: Hat keiner gemerkt.','UDP: nobody noticed.'):t('Paket verloren','Packet lost'),RED,
      real&&!skilled?secondJump():udp?'':t('TCP schickt dich einfach noch mal.','TCP simply sends you again.'))
  }
  /* Blocks to hit from below. Each one holds a port of the path. */
  function hitBlock(dt){
    const p = player, i = gateNear(p.s), stop = stops[i], top = stop.level+BLOCK_Y-HEAD
    if(!stop.blocks||p.y<top||p.y>top+1.9||Math.abs(p.s-(stop.at-BLOCK_S))>.85) return
    const block = stop.blocks.find(b=>Math.abs(b.u-p.u)<.85)
    if(!block) return
    if(p.vy>0){
      block.bump = 1
      if(!found.has(block.key)){
        found.add(block.key)
        coins++
        burst(stop.x+block.u,stop.level+BLOCK_Y+1.3,-(stop.at-BLOCK_S),'#ffd873',12,5)
      }
      sound.block()
      speak(i,block.port)
    }
    // Whoever jumps into it from the side slides below it.
    p.y = Math.max(top,p.y-16*dt)
    p.vy = Math.min(p.vy,-1.5)
  }
  /* Bugs on the ramps. Jumping on one squashes it, touching it throws the player back. */
  function meet(dt){
    const p = player
    walkTime += dt
    const stop = stops[legOf(p.s)]
    if(p.fly){
      if(!flight.showing) for(const leg of [stop,stops[legOf(p.s)+1]]) collect(leg,p.y,2.6,2.2)
      return
    }
    if(!stop) return
    collect(stop,p.y+.7,.95,1.1)
    const above_ = p.y-height(p.s), {kind,at} = stop.ramp||{}
    if(kind==='spring'&&p.grounded&&Math.abs(p.s-at)<.95&&Math.abs(p.u)<1.4){
      Object.assign(p,{vy:SPRING,grounded:false,coyote:0,short:false,twice:false,air:0,twirl:1,squash:-.35,slam:false,float:true})
      p.vs = Math.max(p.vs,RUN*.96)
      stop.sprung = 1
      sound.spring()
      burst(centre(p.s)+p.u,p.y+.2,-p.s,GREEN,16,5)
    }
    if(kind==='spin'&&above_<.5&&above_>-.3&&Math.abs(p.s-at)<BAR+.3){
      const turn = spinAt(stop), ds = p.s-at, r = Math.hypot(ds,p.u)
      // How far the packet is from the bar, which turns around the middle of the path
      if(r<BAR+.25&&(r<.62||Math.abs(p.u*Math.sin(turn)-ds*Math.cos(turn))<.34)) hit()
    }
    for(const bug of stop.bugs||[]){
      if(bug.flat) continue
      const above = p.y-height(bug.s), ds = Math.abs(p.s-bug.s), du = Math.abs(p.u-bugAt(bug))
      // Coming down close to a bug is enough to hit it, but only a real touch hurts.
      if(p.dash>0&&above<1.2&&ds<1.1&&du<1.1){
        squash(bug)
      }else if(p.vy<0&&above>0&&above<1.15&&ds<1.15&&du<1.25&&!p.slam){
        p.vy = keys.has(' ')?10:7.5
        p.air = 0
        p.short = p.twice = false
        squash(bug)
      }else if(p.vy<=0&&above>-.5&&above<.6&&ds<.7&&du<.8) hit()
    }
  }
  function squash(bug){
    bug.flat = 1
    coins++
    sound.stomp()
    burst(centre(bug.s)+bugAt(bug),height(bug.s)+.4,-bug.s,'#c44ad0',14,5)
    if(mission){ mission.score += 50; showScore() }
    toast(t('Bug behoben','Bug fixed')+(mission?' · +50':''),GREEN)
  }
  const spinAt = stop => walkTime*1.7+stop.at
  /* Two moves of the Real Game Mode: a burst forward that nothing stops, and a dive that shakes the ground. */
  function dash(){
    const p = player
    if(!real||p.fly||p.falling||p.rest>0||p.hurt>.35||mission&&mission.phase!=='run') return
    Object.assign(p,{dash:DASH.time,rest:DASH.rest,slam:false,squash:-.18})
    p.way = p.heading
    sound.dash()
    burst(centre(p.s)+p.u,p.y+.6,-p.s,'#7ff5e2',18,4)
  }
  function slam(){
    const p = player
    if(!real||p.fly||p.falling||p.grounded||p.slam) return
    Object.assign(p,{slam:true,float:false,vy:-SLAM,dash:0,twirl:1})
    sound.dive()
  }
  function land(){
    const p = player
    p.slam = false
    p.squash = .5
    view.shake = Math.max(view.shake,.9)
    quaking = 1
    quake.position.set(centre(p.s)+p.u,p.y+.08,-p.s)
    sound.quake()
    burst(centre(p.s)+p.u,p.y+.2,-p.s,'#7ff5e2',30,8)
    for(const stop of [stops[legOf(p.s)],stops[legOf(p.s)+1]]) for(const bug of stop?.bugs||[])
      if(!bug.flat&&Math.hypot(bug.s-p.s,bugAt(bug)-p.u)<QUAKE) squash(bug)
  }
  // Coins in quick succession are worth more and more.
  let chain = 0, chained = -9
  function collect(stop,at,side,up){
    const p = player
    for(const bit of stop?.bits||[]){
      const y = height(bit.s)+bit.h
      if(bit.taken||Math.abs(bit.s-p.s)>.8||Math.abs(bit.u-p.u)>side||Math.abs(y-at)>up) continue
      bit.taken = true
      chain = walkTime-chained<1.6?chain+1:1
      chained = walkTime
      coins++
      sound.bit(chain-1)
      const worth = 10*Math.min(5,1+Math.floor(chain/5))
      if(chain>4&&chain%5===0) toast(t(`Münzserie ×${chain}`,`Coin streak ×${chain}`),'#ffd873',mission?t(`Jede Münze zählt jetzt ${worth}`,`Each coin counts ${worth} now`):'')
      burst(centre(bit.s)+bit.u,y,-bit.s,'#ffe08a',7,4)
      if(mission){
        mission.score += worth
        part('#gameScore b').textContent = mission.score
      }else showPath(page.active())
    }
  }
  const upcoming = () => clamp(legOf(player.s-3)+1,0,stops.length-1)
  const bugAt = bug => Math.sin(walkTime*1.4+bug.phase)*1.5

  /* Ziggy, the guard, explains the path or gives a hint */

  let talking = -1
  const greeted = new Set()
  function speak(i,port){
    const stop = stops[i], text = document.createDocumentFragment()
    const say = (parent,tag,content,name) => {
      const node = document.createElement(tag)
      node.textContent = content
      if(name) node.className = name
      parent.append(node)
      return node
    }
    if(mission){
      if(mission.phase!=='run'||stop.solved) return
      if(!stop.hinted){ stop.hinted = true; mission.ttl -= HINT; toast(`TTL −${HINT}`,'#ffbb58') }
      const lines = guide.hint(stop.row)
      // In flight the hint comes over the radio, so the way stays in sight.
      if(player.fly){ radio(lines.join(' '),9); return }
      for(const line of lines) say(text,'p',line)
    }else{
      const {link} = stop, rows = page.rows()
      for(const line of guide.route(link,rows)) say(text,'p',line)
      const ports = portsOf(link)
      say(text,'h3',ports.length===1?t('Dieser Port ist offen','This port is open'):t(`Diese ${ports.length} Ports sind offen`,`These ${ports.length} ports are open`))
      for(const name of ports){
        const item = document.createElement('details'), head = document.createElement('summary')
        const rules = guide.port(link,name,rows,page.channels)
        item.name = 'guide-port'
        item.open = port?name===port:ports.length===1
        say(head,'b',name)
        say(head,'span',[...new Set(rules.map(rule=>rule.service))].join(', '))
        item.append(head)
        for(const rule of rules){
          if(rule.about) say(item,'p',rule.about)
          if(rule.note) say(item,'p',`${t('In der Regel steht','The rule says')}: ${rule.note}`,'note')
          const more = say(item,'p','','more')
          say(more,'span',[...rule.products].join(', ')+(rule.reverse?t(' · gilt in beide Richtungen',' · applies in both directions'):''))
          const open = say(more,'button',t('Zur Regel','Open rule'))
          open.onclick = () => { page.show(rule.index,name); page.openRule() }
        }
        text.append(item)
      }
    }
    greeted.add(pathKey(stop.link))
    talking = i
    $('guideText').replaceChildren(text)
    $('gameGuide').hidden = false
    $('guideText').scrollTop = 0
    $('guideText').querySelector('details[open]')?.scrollIntoView({block:'nearest'})
    stale = true
  }
  function hush(){
    talking = -1
    $('gameGuide').hidden = true
  }
  function ask(){
    if(!real) return
    if(talking>=0) hush()
    else{
      sound.talk()
      speak(mission?Math.max(0,currentGate()):upcoming())
    }
  }
  function listen(){
    if(!real) return
    if(talking>=0&&(Math.abs(player.s-stops[talking].at)>19||mission&&stops[talking].solved)) hush()
    if(mission||talking>=0||player.fly) return
    const i = gateNear(player.s)
    if(!greeted.has(pathKey(stops[i].link))&&Math.hypot(player.s-(stops[i].at-GUARD_S),player.u-GUARD_U)<5.6){ sound.talk(); speak(i) }
  }

  function finish(reason){
    if(mission.phase==='over') return
    mission.phase = 'over'
    hush()
    radio('')
    mission.reason = reason
    keys.clear()
    const done = reason==='delivered'
    if(done) mission.score += Math.round(mission.ttl)*5+mission.shields*100
    const record = mission.score>best.get()
    if(record) best.set(mission.score)
    ;(done?sound.win:sound.lose)()
    showScore()
    document.exitPointerLock?.()
    const summary = document.createDocumentFragment()
    const say = (tag,text,name) => {
      const node = document.createElement(tag)
      node.textContent = text
      if(name) node.className = name
      summary.append(node)
      return node
    }
    let next
    if(done){
      const share = mission.first/stops.length*62+mission.shields/SHIELDS*22+Math.min(1,mission.ttl/(real?110:55))*16
      const rank = share>=94?'S':share>=80?'A':share>=64?'B':share>=45?'C':'D'
      say('span',rank,'game-rank').dataset.rank = rank
      if(real){
        const stars = starsOf(share/100)
        summary.append(starRow(stars,t(`${stars} von 3 Sternen`,`${stars} of 3 stars`)))
        progress.note(episode.key,{score:mission.score,stars,rank})
        next = EPISODES[EPISODES.indexOf(episode)+1]
      }
    }
    say('h2',{delivered:t('Paket zugestellt','Packet delivered'),dropped:t('Paket verworfen','Packet dropped'),expired:t('TTL abgelaufen','TTL expired')}[reason])
    say('p',`${mission.score} ${t('Punkte','points')}`+(record?` · ${t('neuer Bestwert','new best')}`:` · ${t('Bestwert','best')} ${best.get()}`),'game-total')
    if(done&&player.fly) say('p',t(...episode.end))
    if(mission.flag) say('p',t(`Fahnenbonus +${mission.flag}`,`Flag bonus +${mission.flag}`))
    say('p',t(`${mission.first} von ${stops.length} Ports auf Anhieb · beste Serie ${mission.bestStreak} · ${Math.round(mission.elapsed)} Sekunden`,
      `${mission.first} of ${stops.length} ports at first try · best streak ${mission.bestStreak} · ${Math.round(mission.elapsed)} seconds`))
    const list = say('ol','')
    for(const stop of stops){
      // Gates that were never reached stay open questions for the next run.
      if(!stop.tries) continue
      const item = document.createElement('li'), open = document.createElement('button')
      item.className = stop.solved&&stop.tries===1?'right':'wrong'
      const route = document.createElement('span'), port = document.createElement('b'), what = document.createElement('small')
      route.textContent = `${stop.link.a.name} → ${stop.link.b.name}`
      port.textContent = stop.answer
      what.textContent = stop.text
      open.title = t('Im Rundgang ansehen','Show in the walkthrough')
      open.append(route,port,what)
      open.onclick = () => leave(stop)
      item.append(open)
      list.append(item)
    }
    panel(summary,[...next?[[t(`Weiter: ${next.name[0]}`,`Next: ${next.name[1]}`),()=>play(next.key)]]:[],[t('Nochmal','Play again'),()=>startMission()],...real?[[t('Episoden','Episodes'),choose]]:[],[t('Frei erkunden','Explore freely'),()=>leave()]])
  }
  function leave(stop){
    mission = null
    pad = null
    player.fly = false
    flight.clear()
    flight.state.parked = null
    trench.space(false)
    trench.zone('start',true)
    radio('')
    $('gameStory').hidden = true
    document.body.classList.remove('mission')
    askButton()
    hush()
    panel(null)
    buildCourse()
    const link = stop&&page.bundles().find(b=>b===stop.link)
    game.current = null
    if(link) page.show(page.rows().indexOf(stop.row),stop.answer)
    else if(page.active()) page.show(page.active().row,page.active().channel)
    $('scene').focus({preventScroll:true})
  }
  function pause(on=true){
    if(!mission||mission.phase==='over'||mission.paused===on) return
    mission.paused = on
    keys.clear()
    if(!on){ panel(null); $('scene').focus({preventScroll:true}); return }
    const text = document.createDocumentFragment()
    const title = document.createElement('h2')
    title.textContent = 'Pause'
    text.append(title)
    panel(text,[[t('Weiter','Resume'),()=>pause(false)],[t('Neu starten','Restart'),()=>startMission()],[t('Beenden','Quit'),()=>leave()]])
  }

  /* Display on top of the scene */

  const hud = $('game')
  hud.innerHTML = `
    <div id="gameCard"><span class="game-route"></span><span class="game-ask"></span><canvas id="gameComputer" width="360" height="236" aria-hidden="true"></canvas><span class="game-ports"></span><span class="game-buttons"><button id="guideOpen"></button><button id="flyButton"></button><button id="proSpeed"></button><button id="missionStart"></button></span></div>
    <div id="gameStats">
      <span id="gameShields"></span><span id="gameTtl"><i>TTL</i><b></b></span>
      <span id="gameScore"><b></b><i></i></span><span id="gameDots"></span>
    </div>
    <div id="gameSpeed" aria-hidden="true"><svg viewBox="0 0 200 176"></svg><p></p><i>Mbit/s</i><em></em></div>
    <div id="gameRadio" aria-live="polite"><svg viewBox="0 0 32 32" aria-hidden="true"><use href="#ziggy"/></svg><p></p></div>
    <svg hidden><g id="packet"><path d="M16 9V4" stroke="#8b979d" stroke-width="2"/><circle cx="16" cy="4" r="2.4" fill="#4ee08a"/><rect x="4" y="9" width="24" height="20" rx="5" fill="#e9edee"/><rect x="7.5" y="13" width="17" height="10" rx="3" fill="#14181a"/><path d="M12.5 16v4M19.5 16v4" stroke="#7ff5e2" stroke-width="2.6"/></g></svg>
    <div id="gameDuel" hidden><b></b><span aria-hidden="true"></span></div>
    <div id="gameToast" aria-live="polite"><b></b><span></span></div>
    <section id="gameGuide" hidden>
      <header><svg viewBox="0 0 32 32" aria-hidden="true"><g id="ziggy"><rect x="5" y="12" width="22" height="17" rx="4" fill="#c25a41"/><path d="M5 21h22M12 25v4M20 25v4" stroke="#8f3627"/><path d="M4 13a12 9 0 0 1 24 0z" fill="#ffbb58"/><circle cx="12" cy="17" r="2.4" fill="#fff"/><circle cx="20" cy="17" r="2.4" fill="#fff"/><circle cx="12.5" cy="17.3" r="1.1"/><circle cx="19.5" cy="17.3" r="1.1"/></g></svg>
        <strong></strong><button id="guideClose">×</button></header>
      <div id="guideText"></div>
    </section>
    <div id="gameCount" aria-hidden="true"></div>
    <div id="gameFlash" aria-hidden="true"></div>
    <div id="gameStory" hidden><div></div><button></button></div>
    <div id="gamePanel" role="dialog" aria-modal="true" hidden><div></div><p></p></div>`
  const part = selector => hud.querySelector(selector)
  // Speed of the glider: a ring of fine bars like in Firewall City
  {
    const dot = (r,q) => { const a = (-212+q*244)*Math.PI/180; return `${(100+Math.cos(a)*r).toFixed(1)} ${(100+Math.sin(a)*r).toFixed(1)}` }
    const arc = (r,name) => `<path class="${name}" pathLength="100" d="M${dot(r,0)}A${r} ${r} 0 1 1 ${dot(r,1)}"/>`
    const bars = Array.from({length:61},(_,i)=>`M${dot(74,i/60)}L${dot(i%10?86:91,i/60)}`).join('')
    part('#gameSpeed svg').innerHTML = `<defs><mask id="gameBars"><path d="${bars}"/></mask></defs><g mask="url(#gameBars)">${arc(81,'rim')}${arc(81,'fast')}</g>${arc(95,'tank')}`
  }
  let shownSpeed = ''
  function drawSpeed(){
    const speed = String(Math.round(Math.max(0,player.vs)*10)), q = clamp(player.vs/(flight.state.pro?118:62),0,1)
    if(speed===shownSpeed) return
    shownSpeed = speed
    part('#gameSpeed p').textContent = speed
    part('#gameSpeed em').textContent = flight.state.pro?'PRO':player.boost>0?'QoS':'IP'
    part('#gameSpeed .fast').style.strokeDasharray = `${q*100} 200`
  }
  $('missionStart').onclick = () => begin()
  $('flyButton').onclick = () => { takeOff(); $('scene').focus({preventScroll:true}) }
  $('proSpeed').onclick = () => { switchSpeed(); $('scene').focus({preventScroll:true}) }
  part('#gameGuide strong').textContent = t('Ziggy, Wächter der Firewall','Ziggy, guard of the firewall')
  $('gameGuide').setAttribute('aria-label',part('#gameGuide strong').textContent)
  $('guideClose').title = $('guideClose').ariaLabel = t('Schließen','Close')
  $('guideClose').onclick = () => { hush(); $('scene').focus({preventScroll:true}) }
  $('guideOpen').onclick = () => { ask(); $('scene').focus({preventScroll:true}) }
  // Running goes on while the explanation is open, also after a click into it.
  $('gameGuide').onkeydown = e => {
    if(['Enter',' ','Tab'].includes(e.key)) return
    $('scene').focus({preventScroll:true})
    if(e.key==='Escape'){ hush(); e.preventDefault() }
    else game.key(e)
  }
  function askButton(){
    $('guideOpen').hidden = !real
    $('flyButton').hidden = !real||Boolean(mission)
    $('flyButton').textContent = player.fly?t('Landen (R)','Land (R)'):t('Fliegen (R)','Fly (R)')
    $('proSpeed').hidden = !player.fly
    $('proSpeed').textContent = t('Profi-Tempo (T)','Pro speed (T)')
    $('proSpeed').title = t('Doppelt so schnell fliegen','Fly twice as fast')
    $('proSpeed').setAttribute('aria-pressed',String(flight.state.pro))
    $('missionStart').textContent = real?t('▶ Episode wählen','▶ Choose an episode'):t('▶ Port-Mission starten','▶ Start port mission')
    $('missionStart').title = t('Finde an jeder Firewall den freigegebenen Port, bevor die TTL abläuft.','Find the allowed port at every firewall before the TTL runs out.')
    $('realMode').setAttribute('aria-pressed',String(real))
    $('realMode').textContent = 'Real Game Mode'
    document.body.classList.toggle('real',real)
    $('realMode').title = t('Mit Herunterfallen, ?-Blöcken, Gegnern und Ziggy, der die Regeln erklärt (G)','With falling, question blocks, enemies and Ziggy, who explains the rules (G)')
    $('instructions').textContent = player.fly?t('WASD steuern · Leertaste schießt · Umschalt gibt Gas · T Profi-Tempo · Q/E Rolle','WASD steer · Space shoots · Shift gives thrust · T pro speed · Q/E roll'):
      t('WASD laufen · Leertaste springen','WASD run · Space jump')+(real?t(', zweimal für den Doppelsprung',', twice for a double jump'):'')+
      t(' · Umschalt sprinten · ',' · Shift sprint · ')+
      (real?t('C Dash · X Stampfer · I erklärt · R fliegt','C dash · X slam · I explains · R flies'):t('Ziehen zum Umsehen','Drag to look'))
    document.body.classList.toggle('flying',player.fly)
    $('guideOpen').textContent = mission?t(`Tipp (I) · TTL −${HINT}`,`Hint (I) · TTL −${HINT}`):t('Erklären (I)','Explain (I)')
  }
  // The calm tour stays in the hall of racks, the Real Game Mode takes place in the trench.
  function showWorld(){
    for(const mesh of calm) mesh.visible = !real
    trench.show(real)
    if(real){ trench.zone('start',true); return }
    fogUniforms.fogColor.value.set('#0b0e10')
    fogUniforms.fogNear.value = 38
    fogUniforms.fogFar.value = 190
  }
  function takeOff(){
    if(!real||mission) return
    sound.wake()
    hush()
    if(player.fly) flight.land()
    else flight.launch()
    askButton()
  }
  // The glider flies calmly unless a pro asks for more.
  function switchSpeed(){
    const pro = flight.state.pro = !flight.state.pro
    try { localStorage.setItem('nutaflow_walk_pro',pro?'on':'off') } catch { /* Storage can be disabled. */ }
    askButton()
    sound.tick(pro)
    toast(pro?t('Profi-Tempo','Pro speed'):t('Ruhiges Tempo','Calm speed'),'#ffbb58',pro?t('T schaltet zurück.','T switches back.'):t('Umschalt gibt Gas.','Shift gives thrust.'))
  }
  // Ziggy over the radio
  let radioTime = 0
  function radio(text,seconds=4.6,who='ziggy'){
    $('gameRadio').classList.toggle('on',Boolean(text))
    if(!text) return
    part('#gameRadio p').textContent = text
    part('#gameRadio use').setAttribute('href','#'+who)
    radioTime = seconds
    sound.radio()
  }
  function flash(color='#dff6ff'){
    const node = $('gameFlash')
    node.style.background = color===RED?'radial-gradient(transparent 40%,#ff3a2ab0)':color
    node.classList.remove('on')
    void node.offsetWidth
    node.classList.add('on')
  }
  // The story before the first run. Any key skips it.
  const told = new Set(), STORY = 21
  const chooser = createChooser({host:hud,t,levels:EPISODES,progress,pictures:'levels',run:key=>play(key),closed(){ document.body.classList.remove('choosing'); $('scene').focus({preventScroll:true}) }})
  const begin = () => real?choose():startMission()
  /** Shows all episodes. */
  function choose(){
    if(mission) leave()
    sound.wake()
    keys.clear()
    hush()
    document.body.classList.add('choosing')
    chooser.show('Real Game Mode',t('Fünf Episoden, fünf Welten. Erst zu Fuß über die Firewalls, dann mit dem Gleiter durch den Kanal bis zum Core.','Five episodes, five worlds. First across the firewalls on foot, then through the trench to the core in the glider.'),
      [[t('Frei erkunden','Explore freely'),()=>{}]])
  }
  function play(key){
    startMission(key)
    if(told.has(episode.key)) return
    told.add(episode.key)
    if(!mission||!pad) return
    mission.phase = 'story'
    mission.story = 0
    const text = document.createDocumentFragment()
    for(const [tag,...line] of [['h2',`Episode ${episode.number}`,`Episode ${episode.number}`],['h3',...episode.name],...episode.story.map(q=>['p',...q])]){
      const node = document.createElement(tag)
      node.textContent = t(...line)
      text.append(node)
    }
    part('#gameStory div').replaceChildren(text)
    part('#gameStory button').textContent = t('Überspringen','Skip')
    $('gameStory').hidden = false
    trench.space(true)
    trench.zone('space',true)
  }
  function endStory(){
    if(mission?.phase!=='story') return
    mission.phase = 'count'
    $('gameStory').hidden = true
    trench.space(false)
    trench.zone('start',true)
    flash()
    sound.tick(false)
    $('scene').focus({preventScroll:true})
  }
  part('#gameStory button').onclick = endStory
  $('realMode').onclick = switchReal
  function switchReal(){
    if(mission) return
    real = !real
    try { localStorage.setItem('nutaflow_walk_real',real?'on':'off') } catch { /* Storage can be disabled. */ }
    sound.wake()
    if(real) sound.win()
    hush()
    showWorld()
    const at = gateNear(player.s)
    buildCourse()
    placeAt(stops[at].at-14)
    if(real) warmUp()
    askButton()
    if(page.active()) showPath(page.active())
    toast(real?'Real Game Mode':t('Rundgang','Walkthrough'),'#ffbb58',real?t('Vorsicht, Absturzgefahr!','Watch your step!')+' '+secondJump():'')
    $('scene').focus({preventScroll:true})
  }
  askButton()
  function panel(content,actions=[]){
    const box = $('gamePanel')
    box.hidden = !content
    if(!content) return
    box.firstElementChild.replaceChildren(content)
    box.setAttribute('aria-label',box.querySelector('h2').textContent)
    box.lastElementChild.replaceChildren(...actions.map(([name,run])=>{
      const button = document.createElement('button')
      button.textContent = name
      button.onclick = run
      return button
    }))
    box.querySelector('p:last-child button').focus({preventScroll:true})
  }
  let toastTimer
  function toast(text,color,more=''){
    const node = $('gameToast')
    node.style.setProperty('--tone',color)
    node.firstElementChild.textContent = text
    node.lastElementChild.textContent = more
    node.classList.remove('on')
    void node.offsetWidth
    node.classList.add('on')
    clearTimeout(toastTimer)
    toastTimer = setTimeout(()=>node.classList.remove('on'),more?3200:1700)
  }
  function chips(list){
    part('.game-ports').replaceChildren(...list.map(([text,state])=>{
      const chip = document.createElement('span')
      chip.textContent = text
      if(state) chip.className = state
      return chip
    }))
  }
  function card(link){
    part('.game-route').textContent = `${link.a.name} → ${link.b.name}`
    part('.game-route').title = part('.game-route').textContent
  }
  function showQuestion(){
    const i = currentGate(), stop = stops[i<0?stops.length-1:i]
    card(stop.link)
    part('.game-ask').textContent = i<0?t('Alle Firewalls passiert. Lauf durchs Ziel!','All firewalls passed. Run to the finish!'):
      t('Welcher Port ist freigegeben?','Which port is allowed?')
    chips(i<0?[]:stop.doors.map(d=>[d.label,d.denied?'denied':'']))
    carry('?', '#ffbb58')
  }
  function showPath(b){
    card(b)
    part('.game-ask').textContent = t(`${pathCount()} von ${page.bundles().length} Pfaden besucht`+(real?` · ${coins} Münzen`:''),`${pathCount()} of ${page.bundles().length} paths visited`+(real?` · ${coins} coins`:''))
    const ports = [...b.ports]
    chips([[b.channel,'on'],...ports.filter(name=>name!==b.channel).slice(0,5).map(name=>[name,''])].concat(ports.length>6?[['+'+(ports.length-6),'']]:[]))
    carry(b.channel,page.colorOf(page.rows()[b.row]))
  }
  const pathCount = () => page.bundles().filter(b=>seen.has(pathKey(b))).length
  let shownTtl = null
  function showScore(){
    $('gameShields').replaceChildren(...Array.from({length:SHIELDS},(_,i)=>{
      const icon = document.createElement('i')
      if(i>=mission.shields) icon.className = 'off'
      return icon
    }))
    $('gameShields').title = $('gameShields').ariaLabel = t(`${mission.shields} Schilde`,`${mission.shields} shields`)
    part('#gameScore b').textContent = mission.score
    part('#gameScore i').textContent = mission.streak>1?`×${Math.min(5,mission.streak)}`:''
    $('gameDots').replaceChildren(...stops.map((stop,i)=>{
      const dot = document.createElement('i')
      dot.className = stop.solved?(stop.tries===1?'right':'late'):i===currentGate()?'now':''
      return dot
    }))
    shownTtl = null
  }
  let shownDuel = ''
  function tickDisplay(){
    // Nothing covers the finale.
    document.body.classList.toggle('finale',flight.showing)
    if(!mission) return
    const ttl = Math.max(0,Math.ceil(mission.ttl))
    if(ttl!==shownTtl){
      shownTtl = ttl
      part('#gameTtl b').textContent = ttl
      $('gameTtl').style.setProperty('--left',clamp(ttl/(player.fly?BOARDING:rules().ttl),0,1))
      $('gameTtl').classList.toggle('low',ttl<=10)
    }
    if(player.fly&&!flight.showing){ flight.drawComputer($('gameComputer')); drawSpeed() }
    const duel = player.fly&&mission.phase==='run'?flight.duel:null, line = duel?duel.name+duel.pips.map(Number).join(''):''
    if(line!==shownDuel){
      shownDuel = line
      $('gameDuel').hidden = !duel
      if(duel){
        part('#gameDuel b').textContent = duel.name
        part('#gameDuel span').replaceChildren(...duel.pips.map(on=>{ const pip = document.createElement('i'); pip.classList.toggle('off',!on); return pip }))
      }
    }
    const count = mission.phase==='count'?String(Math.ceil(mission.count/.8)):mission.elapsed<.7?t('Los!','Go!'):''
    if($('gameCount').textContent!==count) $('gameCount').textContent = count
  }

  /* One step of the world, 1/120 second */

  function blocked(s,u){
    // Whoever is falling past the deck hits nothing.
    if(real?player.falling:player.y<height(s)-1) return false
    const i = gateNear(s), g = stops[i].at, d = Math.abs(s-g)
    if(stops[i].kind!=='foot') return false
    if(d<REACH&&Math.abs(u)<side()+.3){
      const door = stops[i].doors.find(door=>Math.abs(u-door.u)<door.w/2-.42)
      // The second jump reaches above the doors, but there are bricks.
      if(!door||door.open<.6||real&&player.y-stops[i].level>DOOR-HEAD+.6) return true
    }
    const stopU = side => Math.hypot(u-side*RACK_U,s-(g+side*RACK_S))<1.75
    return stopU(-1)||stopU(1)||real&&Math.hypot(u-GUARD_U,s-(g-GUARD_S))<.95
  }
  function step(dt){
    const p = player
    if(mission?.phase==='story'){
      mission.story += dt
      if(mission.story>STORY) endStory()
      return
    }
    if(p.fly){
      flight.step(dt)
      if(mission) return stepClock(dt)
      openNear(42)
      return meet(dt)
    }
    const free = !mission||mission.phase==='run'
    const f = free?keys.has('w')-keys.has('s'):0, r = free?keys.has('d')-keys.has('a'):0
    game.angle += (keys.has('e')-keys.has('q'))*dt*2
    const yaw = game.angle, size = Math.max(1,Math.hypot(f,r))
    const top = keys.has('shift')?SPRINT:RUN
    p.boost = Math.max(0,p.boost-dt)
    p.hurt = Math.max(0,p.hurt-dt)
    const speed = p.boost>0?Math.max(top,21):top
    const feel = rules(), steer = p.hurt>.35?0:p.grounded?10:feel.steer
    const ws = (Math.cos(yaw)*f-Math.sin(yaw)*r)/size*speed, wu = (Math.sin(yaw)*f+Math.cos(yaw)*r)/size*speed*(real?.68:.8)
    p.vs = ease(p.vs,ws,steer,dt)
    p.vu = ease(p.vu,wu,steer,dt)
    p.rest = Math.max(0,p.rest-dt)
    if(p.dash>0){
      p.dash = Math.max(0,p.dash-dt)
      p.vs = Math.cos(p.way)*DASH.speed; p.vu = Math.sin(p.way)*DASH.speed*.7
      p.vy = Math.max(0,p.vy)
      if(!p.dash){ p.vs *= .5; p.vu *= .4 }
      if(Math.random()<dt*70) burst(centre(p.s)+p.u,p.y+.6,-p.s,'#7ff5e2',1,1)
    }
    if(p.slam){ p.vs *= Math.exp(-7*dt); p.vu *= Math.exp(-7*dt) }

    const s = real?clamp(p.s+p.vs*dt,START-5,endS()+5):clamp(p.s+p.vs*dt,START,endS())
    const g = gateNear(p.s), gate = stops[g]
    if(blocked(s,p.u)&&!blocked(p.s,p.u)){
      if(mission?.phase==='run'&&Math.abs(s-gate.at)<REACH&&p.s<gate.at&&p.vs>0){
        const k = gate.doors.findIndex(d=>Math.abs(p.u-d.u)<d.w/2-.1)
        if(k>=0&&g===currentGate()) answer(g,k)
      }
      if(p.vs>0) p.vs = Math.min(p.vs,0)
      else if(p.hurt<=0) p.vs = 0
    }else p.s = s
    const edge = real?side()+6:half(p.s)-.5
    const u = clamp(p.u+p.vu*dt,-edge,edge)
    if(blocked(p.s,u)&&!blocked(p.s,p.u)) p.vu = 0
    else p.u = u

    // Jump a moment too early or too late still counts.
    jumpAsked = Math.max(0,jumpAsked-dt)
    p.coyote = p.grounded?feel.late:Math.max(0,p.coyote-dt)
    p.air = p.grounded?0:p.air+dt
    if(p.grounded) p.twice = false
    // The second jump in the air also saves a packet that has already run past the edge.
    const again = real&&!p.twice&&p.coyote<=0&&p.air>.15&&!p.falling
    if(jumpAsked>0&&free&&(p.coyote>0||again)){
      p.float = false
      p.vy = again?Math.sqrt(TWICE**2+2*feel.up*Math.max(0,height(p.s)-p.y)):feel.jump
      p.grounded = false
      p.coyote = jumpAsked = 0
      p.short = real&&!again&&keys.has(' ')
      p.squash = -.22
      if(again){
        p.twice = skilled = true
        p.twirl = 1
        burst(centre(p.s)+p.u,p.y+.1,-p.s,'#7ff5e2',12,3)
      }
      sound.jump(again)
    }
    // Letting go of the key early makes a small jump.
    if(p.short&&!keys.has(' ')&&p.vy>feel.tap){ p.vy = feel.tap; p.short = false }
    const floor = groundAt(p.s,p.u,p.y)
    if(p.grounded&&p.y-floor<.7) p.y = floor
    else{
      p.grounded = false
      if(p.dash<=0) p.vy -= (p.float?FLOAT:p.vy>0?feel.up:feel.down)*dt
      p.y += p.vy*dt
      // Below the edge of the deck the player has missed it.
      if(p.y<=floor&&p.y>floor-.9&&p.vy<=0){
        if(p.vy<-5){ sound.land(); p.squash = .3 }
        p.y = floor
        p.vy = 0
        p.grounded = true
        p.float = false
        if(p.slam) land()
      }
    }
    if(!p.falling&&p.y<height(p.s)-feel.lost){ p.falling = true; sound.fall() }
    if(p.falling) p.slam = false
    if(p.y<height(p.s)-13) resend()
    if(!p.grounded) hitBlock(dt)
    if(!mission||mission.phase==='run') meet(dt)

    if(f||r||Math.abs(p.vs)>1){
      const goal = Math.atan2(p.vu,p.vs)
      if(p.hurt<=0) p.heading += Math.atan2(Math.sin(goal-p.heading),Math.cos(goal-p.heading))*(1-Math.exp(-14*dt))
    }
    p.stride += Math.hypot(p.vs,p.vu)*dt
    if(p.grounded&&Math.hypot(p.vs,p.vu)>SPRINT-1&&Math.random()<dt*16) burst(centre(p.s)+p.u,p.y+.08,-p.s,'#8fb4c0',1,1.6)
    p.squash = ease(p.squash,0,11,dt)

    // The view swings back behind the player when running on.
    if(f>0&&!page.dragging()&&Math.abs(game.angle)<1.6) game.angle = ease(game.angle,0,.9,dt)
    tangentYaw = tangent(p.s)

    if(mission) return stepMission(dt)
    openNear(10)
  }
  // When exploring, a gate opens as the player comes near.
  function openNear(reach){
    for(const stop of stops){
      const door = stop.doors[0]
      if(!door.wanted&&Math.abs(player.s-stop.at)<reach){
        door.wanted = 1
        sound.seen()
        burst(stop.x,stop.level+1.6,-stop.at,stop.color,20,5)
      }
    }
  }
  // Time in flight. It stands still while boarding and during the finale.
  function stepClock(dt){
    const m = mission
    if(m.phase!=='run') return
    meet(dt)
    if(flight.boarding||flight.showing) return
    m.elapsed += dt
    m.ttl -= dt
    if(m.ttl<=0) finish('expired')
  }
  function stepMission(dt){
    const m = mission, p = player
    if(m.phase==='count'){
      const before = Math.ceil(m.count/.8)
      m.count -= dt
      const now = Math.ceil(m.count/.8)
      if(now<before) sound.tick(now<=0)
      if(m.count>0) return
      m.phase = 'run'
      if(real&&!skilled) toast(t('Doppelsprung','Double jump'),'#7ff5e2',secondJump())
      return
    }
    if(m.phase!=='run') return
    m.elapsed += dt
    m.ttl -= dt
    const stop = stops[legOf(p.s)]
    if(stop){
      const {kind,at,spots} = stop.ramp, above = p.y-height(p.s), feel = rules()
      // In the Real Game Mode a jump that has only just begun still clears the beam.
      if(kind==='beams'&&above<feel.low&&!(real&&p.vy>0)&&spots.some(s=>Math.abs(p.s-s)<feel.thick)) hit()
      if(kind==='sweep'&&Math.abs(p.s-at)<.5&&above<2.4&&Math.abs(p.u-sweepAt(stop))<(real?.95:1.15)) hit()
      if(stop.pad!=null&&p.grounded&&p.boost<=0&&p.vs>0&&Math.abs(p.s-stop.pad)<1&&Math.abs(p.u)<1.5){
        p.boost = kind==='gap'?.75:.9
        sound.boost()
      }
    }
    if(real&&!m.flagged&&p.s>flagS()-.6){
      // The higher the packet reaches the flag, the better.
      m.flagged = true
      m.flag = Math.round(clamp((p.y-height(p.s))/1.5,0,1)*20)*10
      m.score += m.flag
      sound.block()
      burst(centre(p.s)+p.u,p.y+1.4,-p.s,GREEN,24,7)
      toast(m.flag?`ACK · +${m.flag}`:'ACK',GREEN,pad?t('Einsteigen, ab hier wird geflogen!','Get on board, from here on we fly!'):'')
      showScore()
    }
    if(pad&&p.s>pad.s-4){
      hush()
      // Packed into a new frame, the packet gets a fresh time to live.
      m.ttl = Math.max(m.ttl,BOARDING)
      flight.launch()
      askButton()
      radio(guide.radio('board'))
    }
    else if(p.s>endS()-5.6&&currentGate()<0) finish('delivered')
    else if(m.ttl<=0) finish('expired')
  }
  const sweepAt = stop => Math.sin((mission.elapsed+stop.ramp.at)*(real?1.5:1.9))*1.5

  // Follows the jump to its end and puts the ring there.
  function aim(){
    const p = player, feel = rules()
    ring.visible = real&&!p.grounded&&!p.fly&&!p.falling
    if(!ring.visible) return
    let {s,u,y,vy} = p, floor = -Infinity
    for(let i=0;i<80;i++){
      vy -= (p.float?FLOAT:vy>0?feel.up:feel.down)/40
      y += vy/40
      if(!blocked(s+p.vs/40,u)) s += p.vs/40
      u += p.vu/40
      floor = groundAt(s,u,y)
      if(vy<0&&y<=Math.max(floor,height(s))) break
    }
    ring.position.set(centre(s)+u,Math.max(floor,height(s))+.06,-s)
    ring.rotation.x = Math.atan(height(s+.5)-height(s-.5))-Math.PI/2
    ring.material.color.set(floor>-Infinity?'#7ff5e2':RED).multiplyScalar(1.25)
  }

  /* Everything that moves but does not decide */

  function animate(dt,ambient){
    if(ambient) time.value += dt
    const p = player, x = centre(p.s)+p.u
    const still = reduce.matches
    for(const [i,{station,ramp}] of chunks){
      const stop = stops[i]
      stop.doors.forEach((door,k)=>{
        door.open = still?door.wanted:clamp(door.open+(door.wanted-door.open>0?dt*(stop.kind==='foot'?2.6:6):0),0,1)
        const field = station.fields[k], uniforms = field.material.uniforms
        uniforms.open.value = door.open
        uniforms.flash.value = ease(uniforms.flash.value,0,4,dt)
        if(door.denied) uniforms.color.value.set(RED)
        field.visible = door.open<1
      })
      station.parcels.forEach((parcel,k)=>{
        const way = parcel.userData.way, q = ((time.value*.22+k/4)%1)*3, n = Math.floor(q)
        parcel.position.x = way[n][0]+(way[n+1][0]-way[n][0])*(q-n)
        parcel.position.z = way[n][1]+(way[n+1][1]-way[n][1])*(q-n)
        parcel.rotation.y = time.value*2
      })
      for(const globe of station.globes) globe.rotation.y = time.value*.3
      if(station.shield){
        const open = station.shield.material.uniforms.open
        open.value = ease(open.value,stop.doors.some(door=>door.wanted)?1:0,3,dt)
        station.shield.visible = open.value<.97
      }
      if(stop.things) moveLeg(stop,station,ramp)
      ramp.bits?.forEach((bit,k)=>{
        bit.visible = !stop.bits[k].taken
        bit.rotation.y = time.value*2.4+k
      })
      if(ramp.spin) ramp.spin.rotation.y = spinAt(stop)
      if(ramp.spring){ stop.sprung = Math.max(0,(stop.sprung||0)-dt*3); ramp.spring.getObjectByName('top').position.y = .2+Math.sin(stop.sprung*Math.PI)*.75 }
      if(ramp.sweep) ramp.sweep.position.x = centre(stop.ramp.at)+sweepAt(stop)
      if(ramp.goal) ramp.goal.rotation.y = Math.sin(time.value*1.4)*.25
      ramp.bugs?.forEach((mesh,k)=>{
        const bug = stop.bugs[k]
        if(bug.flat) bug.flat += dt
        mesh.visible = !bug.flat||bug.flat<1.5
        mesh.position.set(centre(bug.s)+(bug.flat?mesh.position.x-centre(bug.s):bugAt(bug)),height(bug.s),-bug.s)
        mesh.scale.set(bug.flat?1.35:1,bug.flat?.15:1+Math.sin(walkTime*11)*.06,bug.flat?1.35:1)
        mesh.rotation.z = bug.flat?0:Math.sin(walkTime*11)*.09
      })
      if(station.guard){
        const g = station.guard, dx = x-(stop.x+GUARD_U), dz = -p.s+stop.at-GUARD_S, near = Math.hypot(dx,dz)<9
        g.rotation.y = ease(g.rotation.y,near?Math.atan2(dx,dz):.5,6,dt)
        g.position.y = still?0:Math.abs(Math.sin(time.value*(talking===i?9:2.2)))*(talking===i?.14:.05)
        g.userData.arm.rotation.z = near?-2.3+Math.sin(time.value*7)*.35:-.25
        g.userData.mark.visible = talking!==i
      }
      station.blocks?.forEach((mesh,k)=>{
        const block = stop.blocks[k], known = found.has(block.key)
        block.bump = Math.max(0,block.bump-dt*4)
        mesh.position.y = BLOCK_Y+.5+Math.sin(block.bump*Math.PI)*.45
        mesh.userData.ask.visible = !known
        mesh.userData.used.visible = known
        // The camera flies through the row, so near blocks step aside.
        mesh.visible = lens.position.distanceTo(where.set(stop.x+block.u,stop.level+mesh.position.y,-(stop.at-BLOCK_S)))>2.6
      })
    }
    // Seen from space there is only the Monolith.
    course.visible = !real||trench.open
    if(real) trench.animate(dt,p.s)
    else{
      layHall(p.s)
      layStreaks(p.s)
      ground.position.set(x,-16,-p.s)
    }
    scene.fog.color.copy(fogUniforms.fogColor.value)
    scene.fog.near = fogUniforms.fogNear.value
    scene.fog.far = fogUniforms.fogFar.value
    moveSparks(dt)
    if(radioTime>0&&(radioTime -= dt)<=0) radio('')
    flight.animate(dt)
    for(const foot of feet) foot.visible = !p.fly

    // Running figure
    const pace = Math.min(1,Math.hypot(p.vs,p.vu)/RUN)
    const phase = p.stride*1.5
    hero.position.set(x,p.y,-p.s)
    // Head over heels past the edge
    p.twirl = Math.max(0,p.twirl-dt*2.2)
    hero.rotation.set(p.falling&&!still?hero.rotation.x-dt*8:0,-p.heading+(still?0:smooth(p.twirl)*Math.PI*2),0)
    feet.forEach((foot,k)=>{
      const swing = Math.sin(phase+k*Math.PI)
      foot.position.z = p.grounded?-swing*.42*pace:.12
      foot.position.y = p.grounded?.11+Math.max(0,Math.cos(phase+k*Math.PI))*.24*pace:.18
    })
    hands.forEach((hand,k)=>{
      const side = k?1:-1, swing = Math.sin(phase+(1-k)*Math.PI)
      const up = p.grounded?0:clamp(p.vy*.05,-.2,.45)
      hand.visible = !p.fly
      hand.position.set(side*(.68+(p.grounded?0:.1)),.56+Math.abs(swing)*.07*pace+up,p.dash>0?.45:-swing*.36*pace-(p.grounded?0:.1))
      hand.rotation.x = swing*.7*pace
    })
    cloth.visible = !p.fly&&!view.first&&hero.visible
    if(!p.fly) moveScarf(Math.min(dt,.05))
    quaking = Math.max(0,quaking-dt*2.3)
    quake.visible = quaking>0
    quake.scale.setScalar(.3+(1-quaking)*QUAKE)
    quake.material.opacity = quaking
    body.position.y = p.grounded?Math.abs(Math.sin(phase))*.09*pace+(still?0:Math.sin(time.value*2.6)*.015):.05
    body.scale.set(1+p.squash*.5,1-p.squash,1+p.squash*.5)
    body.rotation.x = -.16*pace-(p.boost>0?.14:0)
    body.rotation.z = ease(body.rotation.z,clamp(-p.vu*.02,-.2,.2),10,dt)
    const blink = !still&&time.value%3.7<.12
    for(const part of body.children) if(part.name==='eye') part.scale.y = blink?.03:p.hurt>0?.07:p.dash>0||p.slam?.1:chain>3&&walkTime-chained<.7?.23:.17
    hero.visible = !view.first&&!(p.hurt>0&&!still&&Math.floor(p.hurt*18)%2)
    const under = Math.max(-99,groundAt(p.s,p.u,p.y))
    shadow.position.set(x,under+.04,-p.s)
    shadow.scale.setScalar(clamp(1.1-(p.y-under)*.18,.35,1.1))
    shadow.visible = !view.first
    shadow.material.opacity = sun.castShadow?.26:.45
    aim()

    if(p.fly){
      flight.seat(hero,body)
      shadow.visible = false
    }
    rush.uniforms.power.value = still||!p.fly||flight.showing?0:clamp((p.vs-44)/46,0,1)
    rush.enabled = rush.uniforms.power.value>.02
    if(mission?.phase==='story') return watchStory()
    if(p.fly){
      if(!page.dragging()) game.angle = ease(game.angle,0,3,dt)
      const tilt = clamp((game.horizon-.44)*3.2,-1.3,1.3)
      const angle = flight.camera(dt,view.first,tilt,game.angle)
      view.fov = ease(view.fov,clamp(angle/Math.sqrt(zoom),38,100),5,dt)
      view.y = p.y
      view.yaw = tangent(p.s)
      view.turn = 0
      view.u = p.u
      return finishView(x)
    }
    lens.up.set(0,1,0)
    // Camera on a soft arm behind the player
    const turn = tangentYaw*.85+game.angle
    // A spring without swinging: it sets in and stops softly.
    const firm = 9, pull = Math.min(dt,.05)
    view.turn += (Math.atan2(Math.sin(turn-view.yaw),Math.cos(turn-view.yaw))*firm*firm-2*firm*view.turn)*pull
    view.yaw += view.turn*pull
    view.u = ease(view.u,p.u,6,dt)
    view.y = p.falling?view.y:ease(view.y,p.y,p.grounded?7:4,dt)
    const tilt = clamp((game.horizon-.44)*3.2,-1.3,1.3)
    const sin = Math.sin(view.yaw), cos = Math.cos(view.yaw)
    const wantFov = clamp(62/Math.sqrt(zoom),38,86)+(still?0:Math.max(0,Math.hypot(p.vs,p.vu)-SPRINT)*1.6)
    view.fov = ease(view.fov,wantFov,4,dt)
    if(view.first){
      lens.position.set(x,p.y+1.15,-p.s)
      lens.lookAt(x+sin*6,p.y+1.15+tilt*3+(height(clamp(p.s+cos*6,START,endS()))-height(p.s))*.6,-p.s-cos*6)
    }else{
      const back = 6.4
      const s = p.s-cos*back
      // Sideways the camera follows a little later than the figure.
      const mid = x+view.u-p.u
      let cx = mid-sin*back
      const near = clamp(s,START,endS())
      let cy = Math.max(view.y+2.9-tilt*1.2,height(near)+1.7)
      // The camera follows through the same door instead of through the bricks.
      const stop = stops[gateNear(s)], d = Math.abs(s-stop.at)
      if(d<1.4&&stop.kind==='foot'){
        const door = stop.doors.reduce((a,b)=>Math.abs(b.u-(cx-stop.x))<Math.abs(a.u-(cx-stop.x))&&b.open||!a.open?b:a)
        const share = smooth((1.4-d)/.6), room = door.w/2-.5
        cx += (stop.x+clamp(cx-stop.x-door.u,-room,room)+door.u-cx)*share
        cy += (Math.min(cy,stop.level+DOOR-.35)-cy)*share
      }
      lens.position.set(cx,cy,-s)
      if(view.shake>.01&&!still){
        lens.position.x += Math.sin(now()*43)*view.shake*.09
        lens.position.y += Math.sin(now()*37)*view.shake*.09
      }
      // While falling the camera stays up and looks after the player.
      const drop = p.falling?clamp(view.y-p.y,0,12):0
      lens.lookAt(mid+(x-mid)*.35+sin*4,view.y+1.35+tilt-drop,-p.s-cos*4)
    }
    view.shake = ease(view.shake,0,7,dt)
    finishView(x)
  }
  function finishView(x){
    const p = player
    if(Math.abs(lens.fov-view.fov)>.01){ lens.fov = view.fov; lens.updateProjectionMatrix() }
    // Whole steps keep the edges of the shadows still.
    sun.target.position.set(Math.round(x*4)/4,Math.round(p.y*4)/4,Math.round((-p.s-(p.fly?0:5))*4)/4)
    sun.position.copy(sun.target.position)
    if(real) sun.position.addScaledVector(trench.SUN,20)
    else sun.position.add(where.set(9,22,11))
    // Close enough to fall over the path at all, far enough to reach over the wall
    if(real&&sun.castShadow) sun.position.y = Math.max(sun.position.y,p.y+14)
    sun.castShadow = pace_.level<2
    tickDisplay()
  }
  // The opening: the text rolls over the stars while the camera nears the Monolith.
  function watchStory(){
    const q = mission.story/STORY
    part('#gameStory div').style.setProperty('--roll',q)
    trench.burstMonolith(-1-q*3)
    const far = 190+740*(1-smooth((q-.4)/.6))
    lens.up.set(0,1,0)
    lens.position.set(-far*.22,30+far*.18,far)
    lens.lookAt(0,28-20*q,0)
    hero.visible = shadow.visible = false
    view.fov = 58
    finishView(0)
  }
  // Obstacles, cannons and the core
  function moveLeg(stop,station,ramp){
    station.signs?.forEach((sign,k)=>{
      const door = stop.doors[k]
      sign.material.opacity = station.eye?1:1-door.open
      sign.material.color.set(door.denied?'#ff6a5c':'#fff')
    })
    stop.things.forEach((thing,k)=>flight.poseThing(thing,ramp.things[k]))
    stop.guns.forEach((gun,k)=>{
      const {node,head} = ramp.guns[k]
      node.visible = gun.alive
      if(gun.alive) head.lookAt(where.set(centre(player.s)+player.u,player.y,-player.s))
    })
    if(!station.eye) return
    const power = station.eye.material.uniforms.power
    power.value = stop.solved?Math.min(1,power.value+.05):0
    station.rings.forEach((ring,k)=>{ ring.rotation.z = time.value*(k?-.5:.3) })
    station.sockets.forEach(({leds},k)=>{
      const door = stop.doors[k], on = stop.solved&&door.right
      const blink = on?Math.sin(time.value*30)>-.2:Math.sin(time.value*5+k)>0
      leds[0].material = lamp(on?GREEN:RED,2.4)
      leds[1].material = lamp(on&&blink?'#ffbb58':on?'#3a2a10':RED,2.4)
      leds[1].visible = blink||on
    })
  }
  const now = () => performance.now()/1000

  /* Picture quality follows the speed of the computer */

  const target = new T.WebGLRenderTarget(1,1,{type:T.HalfFloatType,samples:4})
  const composer = new T.EffectComposer(renderer,target)
  const bloom = new T.UnrealBloomPass(new T.Vector2(1,1),.42,.5,1)
  // A coin that mirrors the sun for a moment must not flood the whole picture with light.
  const bright = bloom.materialHighPassFilter, sample = 'vec4 texel = texture2D( tDiffuse, vUv );'
  bright.fragmentShader = bright.fragmentShader.replace(sample,sample+' texel.rgb = min( max( texel.rgb, 0.0 ), 6.0 );')
  thrifty(composer)
  composer.addPass(new T.RenderPass(scene,lens))
  composer.addPass(bloom)
  // Speed blurs the edge of the picture towards the middle.
  const rush = new T.ShaderPass(new T.ShaderMaterial({
    uniforms:{tDiffuse:{value:null},power:{value:0}},
    vertexShader:'varying vec2 vUv;void main(){vUv=uv;gl_Position=vec4(position.xy,0.,1.);}',
    fragmentShader:`uniform sampler2D tDiffuse;uniform float power;varying vec2 vUv;
      void main(){
        vec2 d=vUv-.5;float r=dot(d,d)*4.;vec3 c=vec3(0.);
        for(int i=0;i<9;i++)c+=texture2D(tDiffuse,vUv-d*r*power*.075*float(i)/8.).rgb;
        gl_FragColor=vec4(c/9.,1.);
      }`
  }))
  rush.enabled = false
  composer.addPass(rush)
  composer.addPass(new T.OutputPass())
  const LEVELS = [[2,true],[1.4,true],[1.1,true],[.9,false],[.75,false]]
  const pace_ = createPace(renderer,LEVELS.map(([most])=>most),()=>render())
  let sized = ''
  function render(){
    const w = main.clientWidth, h = main.clientHeight
    if(!w||!h) return
    const ratio = pace_.ratio(w,h), shade = pace_.ultra?2048:1024
    if(sun.shadow.mapSize.x!==shade){ sun.shadow.mapSize.set(shade,shade); sun.shadow.map?.dispose(); sun.shadow.map = null }
    const key = [w,h,ratio].join()
    if(key!==sized){
      sized = key
      smoothing(composer,pace_.level,ratio)
      renderer.setPixelRatio(ratio)
      renderer.setSize(w,h,false)
      composer.setPixelRatio(ratio)
      composer.setSize(w,h)
      lens.aspect = w/h
      lens.updateProjectionMatrix()
    }
    if(LEVELS[pace_.level][1]) composer.render()
    else renderer.render(scene,lens)
  }
  /* What the page calls. The canvas walkthrough has the same interface. */

  function buildCourse(){
    pad = null
    dropChunks()
    stops = page.bundles().map((b,i)=>{
      const ports = portsOf(b).slice(0,9)
      return {
        link:b,kind:'foot',at:i*PITCH,x:bendAt(i),get level(){return b.level},get color(){return page.colorOf(page.rows()[b.row])},
        doors:[{u:0,w:4.4,get label(){return b.channel+(b.ports.size>1?`  +${b.ports.size-1}`:'')},right:true,open:0,wanted:0}],
        blocks:!real?null:ports.map((port,k)=>({port,u:(k-(ports.length-1)/2)*1.6,bump:0,key:pathKey(b)+port})),
        ramp:real?layRamp(i*PITCH+FLAT,i===page.bundles().length-1?'none':['bugs','spring','bugs','spin'][i%4]):null,pad:null
      }
    })
    layWay()
    if(real) stops.forEach((stop,i)=>fill(stop,i,stop.ramp.kind))
    stale = true
  }
  function closest(){
    const next = stops[upcoming()].link
    if(next!==page.active()) page.show(next.row,next.channel,true)
    const gate = stops[gateNear(player.s)], at = gate.link
    if(Math.abs(player.s-gate.at)<3&&!seen.has(pathKey(at))){
      seen.add(pathKey(at))
      showPath(next)
    }
  }
  // How much music fits the moment
  function score(){
    if(!real||mission?.paused||mission?.phase==='over') return 0
    if(player.fly) return stops[currentGate()]?.kind==='core'?3:2
    return mission?1:0
  }
  const game = {
    keys,angle:0,horizon:.44,current:null,lift:null,visited:b=>seen.has(pathKey(b)),
    get mission(){return mission},
    get stops(){return stops},
    player,
    pace:pace_,dash,slam,
    startMission,play,choose,pause,leave,flight,
    get episode(){return episode},get choosing(){return chooser.open},
    trench,drawSound,toggleSound,
    get soundOn(){return sound.on},
    quiet(){ sound.engine(0) },
    stop(){ keys.clear(); last = 0 },
    // The rules or the filter have changed.
    prepareRoute(){
      classic.prepareRoute()
      chooser.hide()
      if(mission){
        mission = null
        document.body.classList.remove('mission')
        panel(null)
        $('gameStory').hidden = true
        trench.space(false)
        trench.zone('start',true)
        radio('')
      }
      player.fly = false
      flight.clear()
      flight.state.parked = null
      askButton()
      buildCourse()
      if(real) warmUp()
    },
    reset(){
      if(!stops.length) return
      zoom = 1
      // In flight there is no way back.
      if(mission&&player.fly) return
      const i = mission?Math.max(0,currentGate()):page.active()?.slot||0
      if(stops[i].kind==='foot') placeAt(stops[i].at-14)
      if(pad) flight.park(pad.s)
      askButton()
    },
    select(b,walking){
      if(mission||!b) return
      const moved = this.current!==b, before = b.level, old = b.channel
      this.current = b
      classic.assign(b)
      if(moved&&!walking) this.reset()
      if(b.level!==before||b.channel!==old){
        // A different port lies at a different height, so the ramps on both sides change too.
        for(const i of [b.slot-1,b.slot]){
          const chunk = chunks.get(i)
          if(chunk){ discard(chunk.ramp.group); chunk.ramp = buildRamp(i) }
        }
        refresh(b.slot)
        if(player.grounded) player.y = height(player.s)
      }
      showPath(b)
      canvasLabel()
      stale = true
    },
    zoom(f){ zoom = clamp(zoom*f,.65,2); stale = true },
    // The guard and the sign above the gate answer a click.
    pick(x,y){
      if(!real) return null
      if(mission?.phase==='story') return {text:t('Überspringen','Skip'),run:endStory}
      if(player.fly) return {text:t('Schießen','Shoot'),run(){ sound.wake(); flight.trigger() }}
      const w = main.clientWidth, h = main.clientHeight
      const near = (u,up,s,r) => {
        where.set(u,up,-s).project(lens)
        if(where.z>1) return false
        const size = r*h/2/Math.tan(lens.fov*Math.PI/360)/lens.position.distanceTo(new T.Vector3(u,up,-s))
        return Math.hypot((where.x+1)/2*w-x,(1-where.y)/2*h-y)<Math.max(size,18)
      }
      for(const i of chunks.keys()){
        const stop = stops[i], s = stop.at
        if(stop.kind!=='foot'||Math.abs(s-player.s)>PITCH) continue
        if(near(stop.x+GUARD_U,stop.level+1,s-GUARD_S,1.1)||!mission&&near(stop.x,stop.level+4.08,s,1.3)){
          if(mission&&i!==currentGate()) continue
          return {text:mission?t('Tipp holen','Get a hint'):t('Erklären lassen','Explain this'),run(){ sound.talk(); talking===i?hush():speak(i) }}
        }
      }
      return null
    },
    key(e){
      if(!page.active()||e.ctrlKey||e.altKey||e.metaKey) return
      const k = page.direction(e)
      sound.wake()
      if(mission?.phase==='story'){
        if(!e.repeat&&k!=='shift') endStory()
        e.preventDefault()
        return
      }
      if(player.fly&&(k==='q'||k==='e')){
        if(!e.repeat) flight.roll(k==='q'?-1:1)
        e.preventDefault()
        return
      }
      if(k==='escape'||k==='p'){
        if(mission) pause(!mission.paused)
        else if(k==='escape'&&talking>=0) hush()
        else if(k==='escape') page.close()
      }else if(['w','a','s','d','q','e','shift'].includes(k)) keys.add(k)
      else if(k===' '){ if(!e.repeat){ keys.add(' '); player.fly?flight.trigger():jumpAsked = rules().early } }
      else if(k==='i'||k==='enter'){ if(!e.repeat) ask() }
      else if(k==='v'){ view.first = !view.first; stale = true }
      else if(k==='c'&&real){ if(!e.repeat) dash() }
      else if(k==='x'&&real){ if(!e.repeat) slam() }
      else if(k==='n') toggleSound()
      else if(k==='t'&&real){ if(!e.repeat) switchSpeed() }
      else if(k==='f') toggleFull()
      else if(k==='-'||k==='+'||k==='=') this.zoom(k==='-'?.8:1.25)
      else if(k==='0') this.reset()
      else if(mission) return
      else if(k==='g') switchReal()
      else if(k==='r'){ if(!e.repeat) takeOff() }
      else if(k==='pageup'||k==='pagedown') page.go(k==='pageup'?-1:1)
      else if(k==='m') page.openMap()
      else return
      e.preventDefault()
    },
    jump(){
      sound.wake()
      if(player.fly) flight.trigger()
      else jumpAsked = rules().early
    },
    move(){},
    /** Moves the world on by a number of seconds, in fixed steps. */
    advance(seconds,ambient=true){
      // Whole steps for every picture. A rest carried over to the next one would move the packet unevenly.
      const steps = Math.max(1,Math.round(seconds*120))
      if(seconds>0&&!mission?.paused) for(let i=0;i<steps;i++) step(seconds/steps)
      if(!mission) closest()
      listen()
      lay()
      animate(seconds,ambient&&!mission?.paused)
    },
    frame(at,ambient){
      const ms = last?at-last:16
      if(pace_.early(ms)) return
      const busy = keys.size||mission||player.fly||talking>=0||player.falling||player.vs**2+player.vu**2>.01||!player.grounded||page.dragging()||stale
      idle = busy?0:idle+ms
      // At rest a third of the pictures is enough. The first half second lets the camera settle.
      if(idle>500&&(!ambient||at-last<30)) return
      last = at
      stale = false
      if(idle===0) pace_.judge(ms)
      this.advance(Math.min(.05,ms/1000),ambient||Boolean(mission))
      sound.music(score())
      render()
    },
    draw(){ stale = true }
  }
  showWorld()
  function canvasLabel(){
    const guide = t('WASD oder Pfeile laufen, Leertaste springt, Umschalt sprintet','WASD or arrows run, space jumps, shift sprints')
    $('scene').setAttribute('aria-label',guide+' · '+$('scene').getAttribute('aria-label'))
  }

  /* Buttons of the page */

  const soundButton = $('sound'), fullButton = $('full'), viewButton = $('firstPerson')
  function drawSound(){
    soundButton.textContent = sound.on?t('Ton an','Sound on'):t('Ton aus','Sound off')
    soundButton.setAttribute('aria-pressed',String(sound.on))
  }
  function toggleSound(){ sound.toggle(); drawSound() }
  function toggleFull(){
    if(document.fullscreenElement) document.exitFullscreen()
    else document.documentElement.requestFullscreen?.().catch(()=>{ fullButton.hidden = true })
  }
  drawSound()
  soundButton.onclick = toggleSound
  soundButton.title = t('Ton (N)','Sound (N)')
  fullButton.textContent = t('Vollbild','Full screen')
  fullButton.title = t('Vollbild (F)','Full screen (F)')
  fullButton.hidden = !document.fullscreenEnabled
  fullButton.onclick = toggleFull
  viewButton.textContent = t('Ansicht','View')
  viewButton.title = t('Verfolgerkamera oder Ich-Ansicht (V)','Follow the player or see through its eyes (V)')
  viewButton.onclick = () => { view.first = !view.first; stale = true; $('scene').focus({preventScroll:true}) }
  document.addEventListener('fullscreenchange',()=>{
    document.body.classList.toggle('full',Boolean(document.fullscreenElement))
    if(!document.fullscreenElement) pause()
    stale = true
  })
  window.addEventListener('blur',()=>pause())
  document.addEventListener('visibilitychange',()=>{ if(document.hidden) pause() })
  $('gamePanel').onkeydown = e => { if(e.key==='Escape'&&mission?.paused){ e.preventDefault(); pause(false) } }
  document.fonts?.load(`600 64px ${mono}`).then(()=>{ badgeText = ''; if(stops.length&&!mission){ dropChunks(); page.active()&&showPath(page.active()) } })
  // A lost graphics context cannot be repaired in place. The canvas walkthrough takes over.
  surface.addEventListener('webglcontextlost',e=>{ e.preventDefault(); if(mission) leave(); page.lost() })
  return game
}
