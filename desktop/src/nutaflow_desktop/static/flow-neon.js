// What makes Firewall City look like a city of tomorrow: signposts above the street, machines in front of the shops,
// lanterns on wires between the houses, and the Daemon, a dragon that runs in the background and above the roofs.
import * as T from './three.min.js'
import { lights, seeded, join, cuboid, stuffMaterial, LIGHTS, END } from './flow-city.js'
import { wayBoards, WAYS } from './flow-signs.js'

const pi = Math.PI, smooth = v => { v = Math.max(0,Math.min(1,v)); return v*v*(3-2*v) }

export function createNeon({scene,city}){
  const map = city.map, rand = seeded(2077), place = new T.Object3D(), spot = {}
  const plain = stuffMaterial()
  const add = mesh => { mesh.frustumCulled = false; scene.add(mesh); return mesh }
  const covered = (x,z) => map.around(x,z).some(q=>{ if(q.strip.kind!=='high'&&q.strip.kind!=='rail') return false; const m = map.measure(q,x,z); return m&&m.y>1&&m.d<m.w+4 })

  /* Signposts: a mast on the right, an arm above the lanes, a blue board with three ways */

  const posts = []
  for(const edge of map.edges){
    if(edge.strip.kind!=='ground'||edge.gate||edge.long<100) continue
    for(const k of [1,-1]){
      const s = k>0?edge.long-38:38, p = map.pointAt(edge,s,spot)
      if(p.w<8.5||posts.some(q=>Math.hypot(q.x-p.x,q.z-p.z)<62)) continue
      const rx = -p.tz*k, rz = p.tx*k, x = p.x+rx*(p.w+1.1), z = p.z+rz*(p.w+1.1)
      if(covered(p.x,p.z)||covered(x,z)||city.built(x,z,.5)||map.read(map.fields.road,x,z)>-.4||map.depth(x,z)<1||map.read(map.fields.hole,p.x,p.z)>-4) continue
      if(map.gates.some(g=>Math.hypot(g.x-p.x,g.z-p.z)<60)) continue
      posts.push({x,z,turn:Math.atan2(-p.tx*k,-p.tz*k),reach:p.w*.56+1.1,name:Math.floor(rand()*WAYS.length)})
      city.solid(x,z,.5,.5,0,9)
    }
  }
  const BOARD = [7.4,2.9]
  if(posts.length){
    // The arm points to the left of whoever reads the board.
    city.spread(join([
      [new T.CylinderGeometry(.13,.19,8.9,10),'#3a404a',0,4.45],[new T.CylinderGeometry(.34,.4,.5,10),'#2a2f37',0,.25],
      [cuboid(9.4,.16,.16),'#3a404a',-4.6,8.55],[cuboid(9.4,.1,.1),'#3a404a',-4.6,5.55],
      ...[-1.2,-3.4,-5.6,-7.8].map(x=>[cuboid(.07,3,.07),'#3a404a',x,7.05,-.02]),
      [cuboid(BOARD[0]+.24,BOARD[1]+.24,.16),'#1c2128',-5.1,7.05,.02],
      ...[-7.4,-5.1,-2.8].flatMap(x=>[[cuboid(.9,.09,.24),'#2a2f37',x,8.95,.72],[cuboid(.8,.03,.18),{color:'#eaf4ff',power:3},x,8.89,.72],[cuboid(.05,.05,.8),'#2a2f37',x,8.8,.36]]),
      [cuboid(.05,4.6,.05),{color:'#22e6d2',power:2.2},0,2.9,.2]
    ]),plain,posts.map(p=>[p.x,0,p.z,p.turn]))
    const shape = new T.PlaneGeometry(1,1), cell = new T.InstancedBufferAttribute(new Float32Array(posts.map(p=>p.name)),1)
    shape.setAttribute('cell',cell)
    const boards = add(new T.InstancedMesh(shape,new T.ShaderMaterial({
      uniforms:{...lights,map:{value:wayBoards()}},
      vertexShader:`attribute float cell;varying vec2 vUv;varying vec3 vWorld;
        void main(){vUv=vec2((uv.x*.996+.002+mod(cell,2.))/2.,1.-(floor(cell/2.)+.002+(1.-uv.y)*.996)/3.);vec4 w=modelMatrix*instanceMatrix*vec4(position,1.);vWorld=w.xyz;gl_Position=projectionMatrix*viewMatrix*w;}`,
      fragmentShader:`${LIGHTS} uniform sampler2D map;varying vec2 vUv;varying vec3 vWorld;
        void main(){vec3 c=texture2D(map,vUv).rgb;gl_FragColor=vec4(haze(c*(.12+1.05*min(1.4,live(vWorld,lampOn))),vWorld),1.);${END}}`
    }),posts.length))
    posts.forEach((p,i)=>{
      const c = Math.cos(p.turn), s = Math.sin(p.turn)
      place.position.set(p.x-5.1*c+.12*s,7.05,p.z+5.1*s+.12*c); place.rotation.set(0,p.turn,0); place.scale.set(BOARD[0],BOARD[1],1); place.updateMatrix()
      boards.setMatrixAt(i,place.matrix)
    })
  }

  /* Machines full of drinks, and menus in front of the shops */

  const machines = [[],[],[]], stands = []
  for(const f of city.fronts){
    if(!f.modern) continue
    const nx = Math.sin(f.front), nz = Math.cos(f.front)
    for(let i=0;i<2;i++){
      const along = (rand()-.5)*(f.w-3), x = f.x+nx*(f.d/2+.55)+nz*along, z = f.z+nz*(f.d/2+.55)-nx*along, dice = rand()
      if(city.built(x+nx*.8,z+nz*.8,.2)) continue
      if(dice<.42){ machines[Math.floor(rand()*3)].push([x,0,z,f.front]); if(rand()<.5) machines[Math.floor(rand()*3)].push([x+nz*1.12,0,z-nx*1.12,f.front]) }
      else if(dice<.62) stands.push([x+nx*.5,0,z+nz*.5,f.front+(rand()-.5)*.5])
    }
  }
  const goods = (tone,front) => join([
    [cuboid(1.02,1.95,.72),tone,0,.98],[cuboid(.9,1.04,.03),{color:front,power:1.25},0,1.32,.365],
    ...Array.from({length:12},(_,i)=>[cuboid(.11,.2,.04),{color:['#ff4a3a','#39d8ff','#ffd23a','#5dffa6'][(i*7)%4],power:1.15},-.34+i%4*.226,1.62-Math.floor(i/4)*.32,.39]),
    [cuboid(.5,.16,.03),'#0a0c10',0,.42,.365],[cuboid(.1,.3,.03),{color:'#bff6ff',power:1.6},.4,.66,.37],[cuboid(1.03,.14,.05),{color:front,power:1.7},0,1.9,.36]
  ])
  ;[['#b0181c','#fff3e0'],['#e9eef2','#d8f2ff'],['#14408c','#dff4ff']].forEach(([tone,front],i)=>{ if(machines[i].length) city.spread(goods(tone,front),plain,machines[i]) })
  if(stands.length) city.spread(join([[cuboid(.66,1.05,.05),'#16181d',0,.56,.1,-.16],[cuboid(.56,.86,.02),{color:'#ffdf9a',power:1.15},0,.6,.135,-.16],[cuboid(.44,.05,.02),'#a8231c',0,.84,.1,-.16],[cuboid(.44,.03,.02),'#3a2a1a',0,.7,.13,-.16],[cuboid(.44,.03,.02),'#3a2a1a',0,.58,.15,-.16]]),plain,stands)

  /* Wires with lanterns from house to house, above the smaller streets */

  const wires = [], LAMPS = 9
  for(const edge of map.edges){
    if(edge.strip.kind!=='ground'||edge.gate) continue
    for(let s=22;s<edge.long-22;s+=26){
      const p = map.pointAt(edge,s,spot), area = city.quarter(p.x,p.z).name
      if(p.w>10.5||area==='docks'||covered(p.x,p.z)||rand()<(area==='neon'||area==='centre'?.35:.75)) continue
      const far = side => { for(let o=p.w+4;o<p.w+9;o+=.4) if(city.built(p.x-p.tz*side*o,p.z+p.tx*side*o)) return o; return 0 }, a = far(-1), b = far(1)
      if(!a||!b) continue
      wires.push([p.x-p.tz*(b-a)/2,8.6+rand()*1.6,p.z+p.tx*(b-a)/2,Math.atan2(-p.tx,-p.tz),a+b])
    }
  }
  if(wires.length){
    const parts = [], tones = ['#ff5a3c','#ffb03a','#ff4f9a']
    for(let i=0;i<LAMPS;i++){
      const q = (i+.5)/LAMPS-.5, y = -1.5*(1-4*q*q)
      parts.push([new T.SphereGeometry(.011,8,6).scale(1,24,24),{color:tones[i%3],power:1.8},q,y-.42])
    }
    for(let i=0;i<16;i++){ const q = i/16-.5, r = (i+1)/16-.5, y = -1.5*(1-4*q*q), y2 = -1.5*(1-4*r*r); parts.push([cuboid(1/15,.03,.03),'#0c0e12',(q+r)/2,(y+y2)/2]) }
    const mesh = add(new T.InstancedMesh(join(parts),plain,wires.length))
    wires.forEach(([x,y,z,turn,long],i)=>{ place.position.set(x,y,z); place.rotation.set(0,turn,0); place.scale.set(long,1,1); place.updateMatrix(); mesh.setMatrixAt(i,place.matrix) })
  }

  /* The Daemon: plates of steel and light along a way that follows the streets */

  const LINKS = 84, GAP = 1.16, STEP = 3
  const plate = join([
    // A ring of plates around the back, a fin on top, light between them
    [new T.ConeGeometry(.62,1.9,4).rotateX(pi/2).scale(1,.42,1),'#c9c0ae',0,1.02,.25,-.22],
    ...[-1,1].flatMap(s=>[[new T.ConeGeometry(.66,1.95,4).rotateX(pi/2).scale(1,.4,1),'#a89f90',s*.74,.66,.25,-.18,s*.12,-s*.75],[new T.ConeGeometry(.6,1.8,4).rotateX(pi/2).scale(1,.4,1),'#8e1c16',s*1,-.02,.2,0,s*.18,-s*1.5]]),
    [new T.ConeGeometry(.5,1.6,4).rotateX(pi/2).scale(1.3,.4,1),'#4a4038',0,-.72,.2],
    [cuboid(.09,.95,.62),'#c8301f',0,1.55,.35,-.5],[cuboid(.05,.7,.1),{color:'#ff7a2a',power:2.6},0,1.6,.02,-.5],
    ...[-1,1].map(s=>[cuboid(.07,.12,.8),{color:'#ff8a2e',power:3.4},s*1.02,.36,0]),...[-1,1].map(s=>[cuboid(.05,.05,.86),{color:'#ff5a1c',power:3},s*.5,-.72,0]),
    [new T.SphereGeometry(.84,8,6),'#1a1513']
  ])
  const glowing = new T.ShaderMaterial({
    uniforms:lights,vertexColors:true,
    vertexShader:'varying vec3 vC,vN,vWorld;void main(){vC=color;vN=normalize(mat3(modelMatrix)*mat3(instanceMatrix)*normal);vec4 w=modelMatrix*instanceMatrix*vec4(position,1.);vWorld=w.xyz;gl_Position=projectionMatrix*viewMatrix*w;}',
    fragmentShader:`${LIGHTS} varying vec3 vC,vN,vWorld;
      void main(){vec3 n=normalize(vN),eye=normalize(cameraPosition-vWorld),c=vC;
        if(max(c.r,c.g)>1.05) c*=.75+.35*sin(time*3.+vWorld.x*.16+vWorld.z*.16);
        else c=c*(skyAmb*(1.2+.5*n.y)+sunCol*max(dot(n,moon),0.)*1.3+mix(kerbCol,vec3(1.,.45,.55),.6)*(.35+.9*max(-n.y,0.))+flash)+(skyLow*1.2+vec3(.5,.16,.06))*pow(1.-max(dot(n,eye),0.),2.5);
        gl_FragColor=vec4(haze(c,vWorld),1.);${END}}`
  })
  const body = add(new T.InstancedMesh(plate,glowing,LINKS))
  const horn = (s,x,y,z,long,thick,rx,rz,tone='#efe6d2') => [new T.ConeGeometry(thick,long,6),tone,s*x,y,z,rx,0,s*rz]
  const skull = add(new T.InstancedMesh(join([
    // Skull, a long snout, an open jaw with a fire behind the teeth
    [new T.SphereGeometry(1.05,12,9).scale(1,.8,1.35),'#b9b0a0',0,.16,.25],[new T.CylinderGeometry(.36,.86,2.9,8).rotateX(-pi/2).scale(1,.58,1),'#c9c0ae',0,.16,-1.9],
    [new T.CylinderGeometry(.16,.34,2.6,5).rotateX(-pi/2).scale(1,.5,1),'#8e1c16',0,.62,-1.5,.1],[new T.SphereGeometry(.42,9,7).scale(1,.62,.8),'#c9c0ae',0,.2,-3.25],
    [new T.CylinderGeometry(.22,.6,2.5,7).rotateX(-pi/2).scale(1,.42,1),'#8e1c16',0,-.78,-1.45,-.2],[new T.SphereGeometry(.4,8,6).scale(1,.6,2.6),{color:'#ff5a14',power:2.6},0,-.3,-1.1],
    ...[-1,1].flatMap(s=>[
      [new T.SphereGeometry(.17,8,6).scale(.7,.8,1.3),{color:'#ffe08a',power:6},s*.68,.5,-.72],[new T.ConeGeometry(.3,1.5,4).rotateX(-pi/2).scale(1,.5,1),'#8e1c16',s*.66,.82,-.72,.1,s*.35],
      [new T.SphereGeometry(.09,6,5),{color:'#ff7a2a',power:3},s*.2,.34,-3.5],
      horn(s,.5,1.5,1.35,3,.19,1.12,-.22),horn(s,.52,2.35,2.6,1.5,.1,.5,-.3),
      // A mane of blades
      ...[0,1,2,3,4,5,6].map(i=>[new T.ConeGeometry(.24,1.9+(i%2)*.7,4).rotateX(pi/2).scale(1,.3,1),i%2?'#8e1c16':'#c9c0ae',s*(.5+Math.sin(i*.5)*.55),.95-i*.33,1.5,.32-i*.11,s*(.3+i*.04),0]),
      ...[0,1,2,3].map(i=>[new T.ConeGeometry(.07,.42-i*.03,4),'#fff4dc',s*(.55-i*.07),-.2,-1.35-i*.5,pi]),...[0,1,2].map(i=>[new T.ConeGeometry(.055,.3,4),'#fff4dc',s*(.4-i*.07),-.5,-1.4-i*.48]),
      ...Array.from({length:14},(_,i)=>[cuboid(.05,.05,.56),{color:'#ffb45a',power:2.2},s*(.4+Math.sin(i*.36)*1.15),.05+Math.sin(i*.62)*.4,-3.1+i*.5,0,s*.5*Math.cos(i*.36)])
    ])
  ]),glowing,1))
  const nodes = map.nodes, flying = {on:false,pts:[],at:0,gone:0,edge:null,node:null,seen:false}
  /** Adds the next street to its way, rather one that leads to the player. */
  function further(car,first){
    const {edge,node} = flying, ends = e => e.a===node?[0,e.long]:[e.long,0]
    const ways = (nodes?nodes[node].edges:map.edges.filter(e=>e.a===node||e.b===node)).filter(e=>e!==edge&&e.strip.kind==='ground')
    const next = first||ways.map(e=>{ const q = map.pointAt(e,ends(e)[1],{}); return [Math.hypot(q.x-car.x-Math.sin(car.h)*80,q.z-car.z+Math.cos(car.h)*80)*(.6+Math.random()*.8),e] }).sort((a,b)=>a[0]-b[0])[0]?.[1]||edge
    const [from,to] = ends(next), k = Math.sign(to-from)
    for(let s=from+k*STEP;(to-s)*k>0;s+=k*STEP){ const p = map.pointAt(next,s,{}); flying.pts.push([p.x,p.z]) }
    flying.edge = next; flying.node = next.a===node?next.b:next.a
  }
  const wayAt = [0,0,0]
  /** The place `far` metres along its way. Corners are rounded. */
  function along(far,time){
    let x = 0, z = 0, n = 0
    for(let k=-5;k<=5;k++){ const i = Math.max(0,Math.min(flying.pts.length-1,Math.floor(far/STEP)+k)), j = Math.min(flying.pts.length-1,i+1), q = far/STEP-Math.floor(far/STEP), w = 6-Math.abs(k); x += (flying.pts[i][0]*(1-q)+flying.pts[j][0]*q)*w; z += (flying.pts[i][1]*(1-q)+flying.pts[j][1]*q)*w; n += w }
    far += flying.gone
    wayAt[0] = x/n+Math.sin(far*.075)*2.6; wayAt[1] = 27+Math.sin(far*.052)*4.6+Math.sin(far*.019)*4; wayAt[2] = z/n+Math.cos(far*.075)*2.6
    return wayAt
  }
  const here = new T.Vector3(), ahead = new T.Vector3()
  function dragon(dt,car,time){
    const on = flying.on
    body.visible = skull.visible = on
    if(!on) return
    if(flying.pts.length<80){
      const near = map.locate(car.x,car.z).edge
      const first = near.strip.kind==='ground'?near:map.edges.find(e=>e.strip.kind==='ground'), a = map.pointAt(first,first.long/2,{})
      // It sets out along the street and in the direction of the player, and comes from behind.
      flying.node = a.tx*Math.sin(car.h)-a.tz*Math.cos(car.h)>0?first.a:first.b
      flying.pts.length = 0; flying.at = LINKS*GAP+20
      further(car,first)
    }
    while(flying.pts.length*STEP<flying.at+60) further(car)
    if(flying.at>600){ flying.pts.splice(0,100); flying.at -= 300; flying.gone += 300 }
    flying.at += dt*21
    for(let i=0;i<=LINKS;i++){
      const far = flying.at-i*GAP*1.05-(i?1.3:0)
      here.fromArray(along(far,time)); ahead.fromArray(along(far+1.4,time))
      place.position.copy(here); place.rotation.set(0,0,0); place.lookAt(ahead.x,ahead.y,ahead.z); place.rotateY(pi)
      place.rotateZ(Math.sin(far*.07)*.35)
      const thick = i?1.95*Math.min(1,.72+i*.03)*(1-.9*smooth((i-LINKS*.35)/(LINKS*.65))):2.05
      place.scale.setScalar(thick); place.updateMatrix()
      i?body.setMatrixAt(i-1,place.matrix):skull.setMatrixAt(0,place.matrix)
    }
    body.instanceMatrix.needsUpdate = skull.instanceMatrix.needsUpdate = true
    flying.x = here.x; flying.z = here.z
  }
  return {
    posts,wires,flying,
    /** Lets the Daemon out, or calls it back. */
    release(on){ flying.on = on; flying.pts.length = 0 },
    get head(){ return flying.on&&flying.pts.length?along(flying.at,0):null },
    animate(dt,car){ dragon(dt,car,lights.time.value) }
  }
}
