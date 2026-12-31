// What brings Firewall City to life: light below the lanterns, couriers in the air, boards of light, boost strips and shock waves.
// Every kind is one draw call, and the slower the computer the less of it appears.
import * as T from './three.min.js'
import { lights, seeded, join, cuboid, LIGHTS, END } from './flow-city.js'

const mono = '"Red Hat Mono",ui-monospace,Menlo,monospace'
const COURIERS = 84, STRIPS = 11, WAVES = 5
export const STRIP = 13   // length of a boost strip in metres

export function createShow({scene,city}){
  const map = city.map, rand = seeded(1337), place = new T.Object3D(), spot = {}
  const glowing = (vertexShader,fragmentShader,uniforms={}) => new T.ShaderMaterial({
    transparent:true,depthWrite:false,side:T.DoubleSide,blending:T.AdditiveBlending,uniforms:{...lights,...uniforms},vertexShader,fragmentShader
  })
  const add = mesh => { mesh.frustumCulled = false; scene.add(mesh); return mesh }

  /* Light that falls through the rain */

  const CONE = 6.7
  const beam = glowing(`varying vec2 vUv;varying vec3 vN,vV,vWorld;
    void main(){vUv=uv;vec4 w=modelMatrix*instanceMatrix*vec4(position,1.);vWorld=w.xyz;
      float d=distance(instanceMatrix[3].xyz,cameraPosition);
      vec4 v=viewMatrix*w;vN=normalize(mat3(viewMatrix)*mat3(instanceMatrix)*normal);vV=normalize(-v.xyz);
      gl_Position=d>150.?vec4(2.,2.,2.,1.):projectionMatrix*v;}`,
    `${LIGHTS} varying vec2 vUv;varying vec3 vN,vV,vWorld;
    void main(){float d=distance(vWorld,cameraPosition),edge=pow(abs(dot(vN,vV)),1.8);
      float rain=.65+.5*noise(vec2(vUv.x*26.,vUv.y*2.2+time*3.1));
      gl_FragColor=vec4(vec3(1.,.58,.25)*edge*pow(vUv.y,1.7)*rain*.17*shaft*min(1.5,live(vWorld,lampOn))*smoothstep(150.,70.,d)*smoothstep(2.,9.,d),1.);}`)
  const cones = add(new T.InstancedMesh(new T.ConeGeometry(3.1,CONE,14,1,true).translate(0,-CONE/2,0),beam,city.posts.length))
  function setCone(i,on=true){
    const [x,y,z,turn] = city.posts[i]
    place.position.set(x-Math.cos(turn)*2.5,y+6.95,z+Math.sin(turn)*2.5); place.rotation.set(0,0,0); place.scale.setScalar(on?1:0); place.updateMatrix()
    cones.setMatrixAt(i,place.matrix)
    cones.instanceMatrix.needsUpdate = true
  }
  city.posts.forEach((_,i)=>setCone(i))
  // The headlights of the player
  const FAR = 15
  const head = add(new T.InstancedMesh(new T.ConeGeometry(2.1,FAR,14,1,true).translate(0,-FAR/2,0).rotateX(Math.PI/2),glowing(
    `varying vec2 vUv;varying vec3 vN,vV;void main(){vUv=uv;vec4 v=viewMatrix*modelMatrix*instanceMatrix*vec4(position,1.);
      vN=normalize(mat3(viewMatrix)*mat3(modelMatrix)*mat3(instanceMatrix)*normal);vV=normalize(-v.xyz);gl_Position=projectionMatrix*v;}`,
    `uniform float beam;varying vec2 vUv;varying vec3 vN,vV;void main(){float edge=pow(abs(dot(vN,vV)),1.4);gl_FragColor=vec4(vec3(.95,.93,.86)*edge*pow(vUv.y,2.4)*.13*beam,1.);}`),2))

  /* Couriers fly above the streets. */

  const ways = map.strips.filter(s=>s.kind==='ground'&&s.long>120)
  const flyer = add(new T.InstancedMesh(join([
    [cuboid(1.5,.34,2.5),'#20262d'],[cuboid(3.1,.1,.5),'#14181d',0,.12,-.75],[cuboid(3.1,.1,.5),'#14181d',0,.12,.85],
    [cuboid(1,.1,.08),{color:'#fff2d8',power:4},0,0,-1.27],[cuboid(1.3,.12,.08),{color:'#ff2418',power:3},0,.05,1.27],
    ...[-1.45,1.45].flatMap(x=>[-.75,.85].map(z=>[new T.CylinderGeometry(.42,.42,.05,10),{color:'#39d8ff',power:1.5},x,-.02,z])),
    [cuboid(.95,.55,1),{color:'#ffb03a',power:.9},0,-.42,0]
  ]),new T.MeshBasicMaterial({vertexColors:true}),COURIERS))
  const couriers = Array.from({length:COURIERS},(_,i)=>({way:{strip:ways[i%ways.length]},at:rand()*900,v:13+rand()*15,k:i%2?1:-1,high:31+Math.floor(rand()*4)*6+rand()*1.5,side:3+rand()*3}))
  function fly(time,camera,count){
    let n = 0
    for(const c of couriers.slice(0,count)){
      const long = c.way.strip.long, s = ((c.at+time*c.v*c.k)%long+long)%long, p = map.pointAt(c.way,s,spot)
      const x = p.x-p.tz*c.side*c.k, z = p.z+p.tx*c.side*c.k
      if(Math.hypot(x-camera.position.x,z-camera.position.z)>330) continue
      // At the ends of a street they come and go.
      const near = Math.min(1,s/12,(long-s)/12)
      place.position.set(x,c.high+Math.sin(time*1.1+c.at)*.5,z); place.rotation.set(0,Math.atan2(-p.tx*c.k,-p.tz*c.k),0); place.scale.setScalar(1.25*near); place.updateMatrix()
      flyer.setMatrixAt(n++,place.matrix)
    }
    flyer.count = n
    flyer.instanceMatrix.needsUpdate = true
  }

  /* Boards of light on the houses */

  function posters(){
    const canvas = document.createElement('canvas'), g = canvas.getContext('2d')
    canvas.width = 2048; canvas.height = 1024
    const text = (words,x,y,size,color,most=440) => { g.fillStyle = color; g.font = `800 ${size}px ${mono}`; g.fillText(words,x,y,most) }
    const sheet = (i,tone,draw) => {
      g.save(); g.translate(i*512,0)
      const fade = g.createLinearGradient(0,0,0,1024)
      fade.addColorStop(0,tone+'55'); fade.addColorStop(1,tone+'0c')
      g.fillStyle = '#05070b'; g.fillRect(0,0,512,1024); g.fillStyle = fade; g.fillRect(0,0,512,1024)
      g.strokeStyle = tone; g.lineWidth = 10; g.strokeRect(16,16,480,992)
      g.textAlign = 'center'; g.textBaseline = 'middle'; g.lineJoin = g.lineCap = 'round'
      draw(tone); g.restore()
    }
    sheet(0,'#ffb03a',tone=>{
      g.lineWidth = 26; g.beginPath(); g.moveTo(256,150); g.quadraticCurveTo(330,205,412,205); g.quadraticCurveTo(418,440,256,540); g.quadraticCurveTo(94,440,100,205); g.quadraticCurveTo(182,205,256,150); g.stroke()
      g.lineWidth = 34; g.beginPath(); g.moveTo(180,335); g.lineTo(238,398); g.lineTo(338,270); g.stroke()
      text('ZERO',256,680,150,'#fff3dc'); text('TRUST',256,820,130,tone)
    })
    sheet(1,'#39d8ff',tone=>{
      g.fillStyle = tone; g.fillRect(216,170,80,330); g.fillRect(91,295,330,80)
      text('PATCH',256,640,130,'#e4fbff'); text('DICH',256,775,130,tone); text('JEDEN DIENSTAG',256,900,46,'#e4fbff')
    })
    sheet(2,'#ff4f9a',tone=>{
      ;['3','2','1'].forEach((n,i)=>text(n,106+i*150,290,250,i===1?'#fff':tone,140))
      text('BACKUP',256,560,112,'#ffe6f0'); g.lineWidth = 12
      for(let i=0;i<3;i++){ g.beginPath(); g.ellipse(256,690+i*62,130,30,0,0,7); g.stroke() }
      text('WIRKLICH?',256,930,54,tone)
    })
    sheet(3,'#6affc0',tone=>{
      text('DENY',256,250,160,'#e4fff4'); text('ALL',256,420,200,tone)
      for(let y=0;y<5;y++) for(let x=0;x<4;x++){ g.fillStyle = (x+y)%3?tone:'#e4fff4'; g.globalAlpha = .85; g.fillRect(76+x*96-(y%2)*24,570+y*58,86,48) }
      g.globalAlpha = 1; text('LETZTE REGEL',256,925,54,'#e4fff4')
    })
    const picture = new T.CanvasTexture(canvas)
    picture.colorSpace = T.SRGBColorSpace
    picture.anisotropy = 4
    return picture
  }
  const chosen = []
  for(const f of [...city.fronts].sort((a,b)=>b.h-a.h)){
    if(f.h<30||f.w<14||chosen.some(q=>Math.hypot(q.x-f.x,q.z-f.z)<105)) continue
    chosen.push(f)
    if(chosen.length===16) break
  }
  const sheets = new T.PlaneGeometry(1,1), which = new Float32Array(chosen.length*2)
  const boards = add(new T.InstancedMesh(sheets,glowing(
    `attribute vec2 which;varying vec2 vUv;varying float vSeed;varying vec3 vWorld;
     void main(){vUv=vec2((uv.x+which.x)/4.,uv.y);vSeed=which.y;vec4 w=modelMatrix*instanceMatrix*vec4(position,1.);vWorld=w.xyz;gl_Position=projectionMatrix*viewMatrix*w;}`,
    `${LIGHTS} uniform sampler2D sheet;varying vec2 vUv;varying float vSeed;varying vec3 vWorld;
     void main(){
       // Now and then the picture tears.
       float beat=step(.93,noise(vec2(time*1.7,vSeed*50.))),row=floor(vUv.y*46.);
       vec2 at=vUv+vec2((hash(vec2(row,floor(time*17.)))-.5)*.035*beat,0.);
       float cell=floor(vUv.x*4.);at.x=clamp(at.x,cell/4.+.002,(cell+1.)/4.-.002);
       vec3 c=vec3(texture2D(sheet,at+vec2(.0022,0.)).r,texture2D(sheet,at).g,texture2D(sheet,at-vec2(.0022,0.)).b);
       float scan=.72+.28*sin(vUv.y*900.),sweep=smoothstep(.05,0.,abs(fract(vUv.y*.5+time*.11+vSeed)-.5))*.5;
       float fade=smoothstep(420.,240.,distance(vWorld,cameraPosition));
       gl_FragColor=vec4((c*c*2.1+c*.22)*scan*(1.+sweep)*fade*min(1.4,live(vWorld,neonOn)),1.);${END}}`,{sheet:{value:posters()}}),chosen.length))
  chosen.forEach((f,i)=>{
    const nx = Math.sin(f.front), nz = Math.cos(f.front), wide = Math.min(9.5,f.w*.62), y = Math.min(f.h-wide-1,15+wide)
    place.position.set(f.x+nx*(f.d/2+2.2),y,f.z+nz*(f.d/2+2.2)); place.rotation.set(0,f.front,0); place.scale.set(wide,wide*2,1); place.updateMatrix()
    boards.setMatrixAt(i,place.matrix)
    which[i*2] = i%4; which[i*2+1] = rand()
  })
  sheets.setAttribute('which',new T.InstancedBufferAttribute(which,2))

  /* Boost strips on long streets, bridges and in the tunnel */

  const strips = []
  {
    const at = [], uv = [], out = {}
    const list = map.edges.filter(e=>!e.gate&&e.long>85).sort((a,b)=>(b.strip.kind==='high')-(a.strip.kind==='high')||b.long-a.long)
    for(const edge of list){
      const from = edge.long*(.42+rand()*.16), middle = map.pointAt(edge,from+STRIP/2,{})
      if(strips.length===STRIPS) break
      if(strips.some(s=>Math.hypot(s.x-middle.x,s.z-middle.z)<120)||map.jumps.some(j=>Math.hypot(j.x-middle.x,j.z-middle.z)<30)) continue
      const wide = 2.5, off = Math.min(middle.w-wide-.6,middle.w*.46)
      strips.push({x:middle.x,y:middle.y,z:middle.z,edge,from,wide,off:[off,-off],back:0})
      // One for each direction
      for(const side of [1,-1]) for(let i=0;i<STRIP;i++){
        const corner = (k,s) => { const p = map.pointAt(edge,from+s,out), o = side*off+k*wide; return [p.x-p.tz*o,p.y+.06,p.z+p.tx*o] }
        const [a,b,c,d] = [corner(-1,i),corner(1,i),corner(1,i+1),corner(-1,i+1)], v = s => (side>0?s:STRIP-s)/STRIP
        at.push(...a,...b,...c,...a,...c,...d); uv.push(0,v(i),1,v(i),1,v(i+1),0,v(i),1,v(i+1),0,v(i+1))
      }
    }
    const shape = new T.BufferGeometry()
    shape.setAttribute('position',new T.BufferAttribute(new Float32Array(at),3))
    shape.setAttribute('uv',new T.BufferAttribute(new Float32Array(uv),2))
    const mesh = add(new T.Mesh(shape,glowing('varying vec2 vUv;void main(){vUv=uv;gl_Position=projectionMatrix*viewMatrix*vec4(position,1.);}',
      `uniform float time;varying vec2 vUv;
       void main(){float x=abs(vUv.x-.5)*2.,v=fract(vUv.y*4.+x*.75-time*2.6);
         float arrow=smoothstep(.42,.5,v)*smoothstep(.98,.86,v),rim=smoothstep(.9,.96,x);
         gl_FragColor=vec4(mix(vec3(.1,.85,1.),vec3(.75,.35,1.),vUv.y)*(arrow*1.7+rim*1.4+.07)*smoothstep(0.,.08,vUv.y)*smoothstep(1.,.92,vUv.y),1.);}`)))
    mesh.renderOrder = 1
  }
  /** Is the car on a boost strip that has not just been used? */
  function boosted(car,dt){
    let hit = false
    for(const s of strips){
      s.back = Math.max(0,s.back-dt)
      if(s.back||Math.abs(car.x-s.x)>16||Math.abs(car.z-s.z)>16||Math.abs(car.y-s.y)>2.2) continue
      const at = map.locate(car.x,car.z,car.y)
      if(at.edge!==s.edge||at.s<s.from||at.s>s.from+STRIP) continue
      const p = map.pointAt(at.edge,at.s,spot), off = (car.x-p.x)*-p.tz+(car.z-p.z)*p.tx
      if(s.off.some(o=>Math.abs(off-o)<s.wide+.5)){ s.back = 3; hit = true }
    }
    return hit
  }

  /* Waves of light along the ground */

  const waves = Array.from({length:WAVES},()=>{
    const tone = {value:new T.Color()}, age = {value:1}, wide = {value:.16}
    const mesh = add(new T.Mesh(new T.PlaneGeometry(2,2).rotateX(-Math.PI/2),glowing('varying vec2 vAt;void main(){vAt=position.xz;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
      `uniform vec3 tone;uniform float age,wide;varying vec2 vAt;
       // Close to the camera it fades, so that it never floods the picture.
       void main(){float r=length(vAt);if(r>1.) discard;float front=smoothstep(age-wide,age,r)*smoothstep(age+.02,age,r);
         gl_FragColor=vec4(tone*(front*1.9+.035*step(r,age))*(1.-age)*smoothstep(3.,16.,1./gl_FragCoord.w),1.);}`,{tone,age,wide})))
    mesh.visible = false
    mesh.renderOrder = 2
    return {mesh,tone,age,wide,life:0,all:1}
  })
  /** A ring that runs over the ground: place, reach in metres, seconds. */
  function wave(x,y,z,color,reach=26,seconds=.9){
    const w = waves.reduce((a,b)=>a.life<b.life?a:b)
    w.life = w.all = seconds
    w.tone.value.set(color)
    w.mesh.position.set(x,y+.14,z)
    w.wide.value = Math.min(.16,3/reach)
    w.mesh.scale.setScalar(reach)
  }

  return {
    strips,wave,boosted,lampOff:i=>setCone(i,false),lampOn:i=>setCone(i,true),
    /** What the mirror in the street does not need */
    hidden:[cones,head,...waves.map(w=>w.mesh)],
    animate(dt,camera,car,pitch,level,near){
      const time = lights.time.value
      cones.visible = level<3
      head.visible = level<3&&!car.total&&!near
      if(head.visible) for(const [i,side] of [-.66,.66].entries()){
        const s = Math.sin(car.h), c = Math.cos(car.h)
        place.position.set(car.x+s*2.3+c*side,car.y+.62,car.z-c*2.3+s*side); place.rotation.set(pitch-.045,-car.h,0,'YXZ'); place.scale.set(1,.7,1); place.updateMatrix()
        head.setMatrixAt(i,place.matrix)
        head.instanceMatrix.needsUpdate = true
      }
      place.rotation.set(0,0,0,'XYZ')
      fly(time,camera,[COURIERS,60,40,24,0][level]??0)
      for(const w of waves){
        w.life = Math.max(0,w.life-dt)
        w.mesh.visible = w.life>0
        w.age.value = 1-w.life/w.all
      }
    }
  }
}
