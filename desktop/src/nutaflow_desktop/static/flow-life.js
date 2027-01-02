// The life in the streets of Firewall City: people with umbrellas, trees with small lights, awnings, parked cars and
// everything that flies when a bumper meets it. Only what is close to the car costs time.
import * as T from './three.min.js'
import { seeded, join, cuboid, stuffMaterial } from './flow-city.js'

const PEOPLE = 46, NEAR = 105, PARKED = 14
const pi = Math.PI

export function createLife({scene,city,garage}){
  const map = city.map, rand = seeded(8080), place = new T.Object3D(), spot = {}, tint = new T.Color()
  const pick = list => list[Math.floor(rand()*list.length)]
  const streets = map.edges.filter(e=>e.strip.kind==='ground'&&!e.gate&&e.long>34)
  const add = mesh => { mesh.frustumCulled = false; scene.add(mesh); return mesh }
  const plain = stuffMaterial()
  /** A place beside the street: metres along it, side, metres behind the kerb. Says no where there is no pavement. */
  function beside(edge,s,side,off,room=.5){
    const p = map.pointAt(edge,s,spot), x = p.x-p.tz*side*(p.w+off), z = p.z+p.tx*side*(p.w+off)
    if(map.read(map.fields.road,x,z)>-.35||map.read(map.fields.hole,x,z)>-1||map.depth(x,z)<1.4||city.built(x,z,room)) return null
    return {x,z,h:Math.atan2(p.tx,-p.tz),nx:-p.tz*side,nz:p.tx*side,s,side}
  }
  const covered = (x,z) => map.around(x,z).some(q=>{ if(q.strip.kind!=='high'&&q.strip.kind!=='rail') return false; const m = map.measure(q,x,z); return m&&m.y>1&&m.d<m.w+3 })

  /* Trees and awnings stand still */

  const trees = [], awnings = [[],[],[]]
  for(const edge of streets) for(let s=14;s<edge.long-12;s+=28) for(const side of [-1,1]){
    // Lanterns stand every 28 metres, the trees in the gaps between them.
    const at = s+(side>0?0:14), p = at<edge.long-10&&beside(edge,at,side,1.45,1.6)
    if(!p||city.quarter(p.x,p.z).name==='docks'||city.posts.some(q=>Math.hypot(q[0]-p.x,q[2]-p.z)<5)||covered(p.x,p.z)||rand()<.25) continue
    trees.push([p.x,0,p.z,rand()*6,.82+rand()*.4])
    city.solid(p.x,p.z,.5,.5,0,6)
  }
  // A crown of many small leaves around a few branches; the light of the lanterns shines through the blossoms.
  {
    const tree = (tones,wide,full) => {
      const parts = [[new T.CylinderGeometry(.1,.2,2.7,7),'#2b211c',0,1.35],[new T.CylinderGeometry(.7,.7,.1,14),'#20242a',0,.05],[new T.TorusGeometry(.72,.05,5,18),'#3a4048',0,.1,0,pi/2]], puffs = []
      for(let i=0;i<7;i++){ const a = i/7*pi*2+rand(), l = .8+rand()*.9, up = .5+rand()*.5; parts.push([new T.CylinderGeometry(.03,.075,l*1.7,5).translate(0,l*.85,0),'#2b211c',0,2.45,0,Math.sin(a)*(1.25-up),0,Math.cos(a)*(1.25-up)]) }
      for(let i=0;i<11;i++){ const a = i*2.4, r = i?(.55+.85*((i*.37)%1))*wide:0; puffs.push([Math.cos(a)*r,3.75+(i%4)*.42+rand()*.35+(i?0:.7),Math.sin(a)*r,.72+rand()*.38]) }
      const leaf = new T.PlaneGeometry(1,1,1,1), list = []
      for(let i=0;i<full;i++){
        const [x,y,z,r] = puffs[i%11], a = rand()*pi*2, up = rand()*1.9-.85, c = Math.sqrt(Math.max(0,1-up*up)), k = r*(.72+rand()*.42), nx = Math.cos(a)*c, ny = up, nz = Math.sin(a)*c
        const size = .2+rand()*.2, high = Math.min(1,Math.max(0,(y+up*r-3)/2.6)), tone = new T.Color(tones[Math.floor(rand()*tones.length)]).multiplyScalar(.62+.55*high)
        const g = leaf.toNonIndexed(), m = new T.Object3D()
        m.position.set(x+nx*k,y+ny*k*.82,z+nz*k); m.rotation.set(rand()*6,rand()*6,rand()*6); m.scale.set(size,size*(.6+rand()*.4),1); m.updateMatrix(); g.applyMatrix4(m.matrix)
        // All leaves are lit as if they were the skin of the crown.
        const n = new T.Vector3(x*.35+nx,(y-3.9)*.35+ny,z*.35+nz).normalize()
        for(let v=0;v<g.attributes.normal.count;v++) g.attributes.normal.setXYZ(v,n.x,n.y,n.z)
        list.push([g,tone])
      }
      const dark = new T.Color(tones[0]).multiplyScalar(.34)
      return join([...parts,...puffs.map(([x,y,z,r])=>[new T.IcosahedronGeometry(r*.74,1),dark,x,y,z]),...list])
    }
    const leafy = stuffMaterial({both:true,leaves:true})
    const kinds = [tree(['#e58aa6','#f2a9bf','#d86f93','#f7c6d4'],1.25,430),tree(['#3f7a4a','#56935a','#2f6340','#79ad62'],1.15,400)], split = [[],[]]
    trees.forEach(p=>split[rand()<.5?0:1].push(p))
    split.forEach((list,i)=>{ if(list.length) city.spread(kinds[i],leafy,list) })
  }
  {
    // Over some of the shop windows on the ground floor
    const stripes = tone => join([
      ...Array.from({length:8},(_,i)=>[cuboid(.45,.05,1.5),i%2?'#d8cdb8':tone,(i-3.5)*.45,0,.68,.42]),
      ...Array.from({length:8},(_,i)=>[cuboid(.45,.26,.03),i%2?'#c9bea9':tone,(i-3.5)*.45,-.42,1.37]),
      [cuboid(3.5,.07,.07),'#22262b',0,.33,.03],[cuboid(.03,.03,1.45),'#22262b',-1.75,-.12,.66,.1],[cuboid(.03,.03,1.45),'#22262b',1.75,-.12,.66,.1]
    ])
    for(const f of city.fronts){
      if(f.area.name==='docks') continue
      const bays = Math.max(1,Math.floor(f.span/5.4)), nx = Math.sin(f.front), nz = Math.cos(f.front), kind = Math.floor(rand()*3)
      for(let i=0;i<bays;i++){
        if(rand()<.52) continue
        const along = ((i+.5)/bays-.5)*f.span, x = f.x+nx*f.face+nz*along, z = f.z+nz*f.face-nx*along
        awnings[kind].push([x,3.55,z,f.front])
      }
    }
    awnings.forEach((list,i)=>{ if(list.length) city.spread(stripes(['#8f2f2a','#2c6a5c','#a56a22'][i]),plain,list) })
  }

  /* Parked cars. All of them stand in the way, the closest ones are drawn. */

  const lots = [], fleet = garage.fleet('sedan',PARKED,null,true), TONES = ['#1f2a36','#4a4d52','#5b2420','#23382f','#6d6a60','#141518']
  for(const edge of streets) for(const side of [-1,1]) for(let s=20+rand()*20;s<edge.long-20;s+=15+rand()*46){
    const p = beside(edge,s,side,1.35,1.2)
    if(!p||trees.some(t=>Math.hypot(t[0]-p.x,t[2]-p.z)<3.4)||city.posts.some(q=>Math.hypot(q[0]-p.x,q[2]-p.z)<3.6)||!beside(edge,s-3,side,1.35,1)||!beside(edge,s+3,side,1.35,1)) continue
    lots.push({...p,h:p.h+(side<0?pi:0),tone:pick(TONES)})
    city.solid(p.x,p.z,1.75,4.5,-p.h,1.5)
  }

  /* What a car may knock over */

  const KINDS = [
    {name:'cone',r:.24,h:.7,shape:join([[cuboid(.5,.05,.5),'#d9541c',0,.025],[new T.ConeGeometry(.19,.68,10),'#ef5b1e',0,.37],[new T.CylinderGeometry(.095,.125,.12,10),'#e9e4da',0,.4]])},
    {name:'bin',r:.32,h:.95,shape:join([[new T.CylinderGeometry(.3,.25,.86,10),'#ffffff',0,.43],[new T.CylinderGeometry(.33,.33,.07,10),'#2a2f35',0,.88],[new T.CylinderGeometry(.31,.31,.04,10),'#2a2f35',0,.6]]),tones:['#3f4a44','#4a4f57','#51433a']},
    {name:'papers',r:.36,h:1.15,shape:join([[cuboid(.5,.78,.42),'#ffffff',0,.76],[cuboid(.36,.34,.02),{color:'#ffe3b0',power:1.4},0,.88,-.215],[cuboid(.09,.4,.09),'#1b1e22',0,.2],[cuboid(.42,.05,.36),'#1b1e22',0,.03]]),tones:['#a8332a','#2b6f8f','#c08a2a']},
    {name:'crate',r:.38,h:.6,shape:join([[cuboid(.62,.56,.62),'#6d4f33',0,.3],...[-.2,0,.2].flatMap(y=>[[cuboid(.66,.1,.66),'#8a6844',0,.3+y]])])},
    {name:'table',r:.42,h:.8,shape:join([[new T.CylinderGeometry(.4,.4,.04,14),'#cfc4b0',0,.76],[new T.CylinderGeometry(.03,.03,.74,6),'#1c1f24',0,.38],[new T.CylinderGeometry(.24,.24,.03,10),'#1c1f24',0,.02],[new T.CylinderGeometry(.035,.03,.1,6),{color:'#ffb45a',power:3},.1,.83,.05]])}
  ]
  const things = []
  const put = (k,p,scale=1) => { if(p) things.push({k,x:p.x,y:0,z:p.z,home:[p.x,p.z],turn:rand()*6,scale,tone:KINDS[k].tones?pick(KINDS[k].tones):null,vx:0,vy:0,vz:0,ax:1,az:0,tip:0,spin:0,loose:0}) }
  for(const edge of streets) for(const side of [-1,1]) for(let s=12;s<edge.long-12;s+=5+rand()*9){
    const name = city.quarter(map.pointAt(edge,s,spot).x,spot.z).name, dice = rand()
    if(name==='docks'||dice<.12){
      // A small pile
      for(let i=0;i<3;i++) put(3,beside(edge,s+i*.75,side,2.6+rand()*.9,.4),.8+rand()*.4)
    }else if(dice<.3) put(1,beside(edge,s,side,.75,.4))
    else if(dice<.42) for(let i=0;i<2;i++) put(2,beside(edge,s+i*.62,side,.8,.4))
    else if(dice<.54) for(let i=0;i<4;i++) put(0,beside(edge,s+i*1.3,side,.5,.3))
    else if(dice<.78) for(let i=0;i<3;i++) put(4,beside(edge,s+i*1.7,side,3.3,.7))
  }
  const free = things.filter(o=>!lots.some(q=>Math.hypot(q.x-o.x,q.z-o.z)<2.6))
  KINDS.forEach((kind,k)=>{ kind.mesh = add(new T.InstancedMesh(kind.shape,plain,110)); kind.count = 0; if(kind.tones) for(let i=0;i<110;i++) kind.mesh.setColorAt(i,tint.set('#fff')) })
  let near = [], age = 9
  const turned = new T.Quaternion(), axis = new T.Vector3()
  /** Moves what lies loose and says how many things the car has hit in this step. */
  function knock(car,dt){
    let hits = 0
    const s = Math.sin(car.h), c = Math.cos(car.h)
    for(const o of near){
      const dx = o.x-car.x, dz = o.z-car.z, r = KINDS[o.k].r
      if(Math.abs(dx)<4&&Math.abs(dz)<4&&Math.abs(o.y-car.y)<1.5&&!car.air){
        const across = dx*c+dz*s, along = dx*s-dz*c
        if(Math.abs(across)<.98+r&&Math.abs(along)<2.35+r&&car.speed>1.2){
          if(!o.loose||o.loose>.4) hits += car.speed>5?1:0
          // Away from the car, higher the faster it is
          const push = across/(1+r), k = .85+Math.random()*.4
          o.vx = car.vx*k+c*push*car.speed*.3; o.vz = car.vz*k+s*push*car.speed*.3
          o.vy = Math.min(9,1.2+car.speed*.2)*(.6+Math.random()*.7)
          o.spin = (4+Math.random()*8)*Math.min(1,car.speed/14)
          const l = Math.hypot(o.vx,o.vz)||1
          o.ax = -o.vz/l; o.az = o.vx/l
          o.loose = o.loose||.001
          o.x += (across<0?-c:c)*.1; o.z += (across<0?-s:s)*.1
          if(Math.abs(across)>.6){ o.x = car.x+s*along+c*Math.sign(across)*(1+r); o.z = car.z-c*along+s*Math.sign(across)*(1+r) }
        }
      }
      if(!o.loose) continue
      o.loose += dt
      if(o.loose>4&&!o.vy&&Math.hypot(o.vx,o.vz)<.1) continue
      o.vy -= 17*dt
      o.x += o.vx*dt; o.y += o.vy*dt; o.z += o.vz*dt; o.tip += o.spin*dt
      const lies = Math.abs(Math.sin(o.tip))
      const floor = map.heightAt(o.x,o.z,o.y+.5)+lies*r*.9
      if(o.y<floor){
        o.y = floor
        o.vy = o.vy<-2?-o.vy*.38:0
        const calm = Math.exp(-(o.vy?2.4:4.6)*dt)
        o.vx *= calm; o.vz *= calm; o.spin *= Math.exp(-6*dt)
        // In the end it lies on its side or stands again.
        if(!o.vy) o.tip += (Math.round(o.tip/(pi/2))*(pi/2)-o.tip)*Math.min(1,dt*9)
      }
    }
    return hits
  }
  function drawThings(){
    for(const kind of KINDS) kind.count = 0
    for(const o of near){
      const kind = KINDS[o.k], i = kind.count
      if(i>=110) continue
      kind.count++
      place.position.set(o.x,o.y,o.z)
      place.quaternion.setFromAxisAngle(axis.set(0,1,0),o.turn)
      if(o.tip) place.quaternion.premultiply(turned.setFromAxisAngle(axis.set(o.ax,0,o.az),o.tip))
      place.scale.setScalar(o.scale); place.updateMatrix()
      kind.mesh.setMatrixAt(i,place.matrix)
      if(kind.tones) kind.mesh.setColorAt(i,tint.set(o.tone))
    }
    place.rotation.set(0,0,0)
    for(const {mesh,count,tones} of KINDS){ mesh.count = count; mesh.visible = count>0; mesh.instanceMatrix.needsUpdate = true; if(tones) mesh.instanceColor.needsUpdate = true }
  }

  /* People. Whoever is too far away turns up again somewhere closer, so a few of them fill the city. */

  const COATS = ['#3b3f4a','#5a2f2b','#2d4a4f','#6b5637','#443453','#7a2c3e','#2b3d2c','#8b8270','#b0702b'], UMBRELLAS = ['#1c1f26','#a3302b','#26606e','#c08a2a','#2c2f38','#3a5a34','#7a3a68']
  const figure = join([
    [cuboid(.14,.78,.16),'#1c1e24',-.1,.41],[cuboid(.14,.78,.16),'#1c1e24',.1,.41],[cuboid(.15,.08,.28),'#0f1012',-.1,.04,-.05],[cuboid(.15,.08,.28),'#0f1012',.1,.04,-.05],
    [new T.CylinderGeometry(.17,.29,.86,9),'#ffffff',0,1.1],[new T.SphereGeometry(.19,9,6).scale(1.15,.6,.85),'#ffffff',0,1.5],
    [cuboid(.1,.62,.13),'#ffffff',-.28,1.18],[cuboid(.1,.62,.13),'#ffffff',.28,1.18],[new T.TorusGeometry(.12,.05,5,10),'#a8483a',0,1.57,0,pi/2],
    [new T.SphereGeometry(.135,10,8),'#d9a984',0,1.74],[new T.CylinderGeometry(.21,.21,.025,12),'#16181d',0,1.82],[new T.CylinderGeometry(.12,.135,.14,10),'#16181d',0,1.9],
    [cuboid(.06,.11,.02),{color:'#9fd4ff',power:2.6},.28,.88,-.08]
  ])
  const gait = new T.InstancedBufferAttribute(new Float32Array(PEOPLE*2),2)
  gait.setUsage(35048)   // written in every picture
  figure.setAttribute('gait',gait)
  const crowd = add(new T.InstancedMesh(figure,stuffMaterial({walks:true}),PEOPLE))
  const roof = add(new T.InstancedMesh(join([[new T.ConeGeometry(.66,.27,8,1,true),'#ffffff',0,2.2,-.06],[cuboid(.025,1,.025),'#14161a',.16,1.75,-.06,0,0,.1]]),stuffMaterial({both:true}),PEOPLE))
  const people = Array.from({length:PEOPLE},(_,i)=>({i,on:false,edge:null,s:0,side:1,way:1,off:3,v:1.3,x:0,z:0,ox:0,oz:0,hop:0,phase:rand()*6,wet:rand()<.8,size:.94+rand()*.14,turn:0,seen:0}))
  people.forEach((p,i)=>{ crowd.setColorAt(i,tint.set(pick(COATS))); roof.setColorAt(i,tint.set(pick(UMBRELLAS))) })
  function appear(p,car,first){
    for(let tries=0;tries<7;tries++){
      const edge = streets[Math.floor(Math.random()*streets.length)], s = 13+Math.random()*(edge.long-26), side = Math.random()<.5?-1:1, q = beside(edge,s,side,2.7,.6)
      if(!q) continue
      const far = Math.hypot(q.x-car.x,q.z-car.z)
      if(far>NEAR-8||far<(first?12:58)) continue
      Object.assign(p,{on:true,edge,s,side,off:2.3+Math.random()*1.1,way:Math.random()<.5?-1:1,v:1+Math.random()*.7,ox:0,oz:0,hop:0,seen:0})
      return
    }
  }
  function walk(dt,car,count,umbrellas){
    let n = 0
    const fast = car.speed>4
    for(const p of people){
      if(p.i>=count){ p.on = false; continue }
      if(!p.on||Math.hypot(p.x-car.x,p.z-car.z)>NEAR&&p.seen){ p.on = false; appear(p,car,age>5); if(!p.on) continue }
      const scared = Math.abs(p.ox)+Math.abs(p.oz)>.3, v = p.v*(scared?2.4:1)
      p.s += v*p.way*dt
      const q = (p.s>11&&p.s<p.edge.long-11)&&beside(p.edge,p.s,p.side,p.off,.35)
      if(!q){ p.s -= v*p.way*dt*2; p.way *= -1; if(!p.seen){ p.on = false; continue } }
      if(q){ p.bx = q.x; p.bz = q.z; p.h = q.h+(p.way<0?pi:0) }
      p.seen += dt
      // Nobody gets hurt here: everybody jumps out of the way in time.
      const x = p.bx+p.ox, z = p.bz+p.oz, dx = x-car.x, dz = z-car.z, far = Math.hypot(dx,dz)
      if(far<9&&Math.abs(car.y)<1.5&&(fast||far<2.6)){
        const s = Math.sin(car.h), c = Math.cos(car.h), along = dx*s-dz*c, across = dx*c+dz*s
        if(far<3||along*Math.sign(car.vx*s-car.vz*c)>-1&&Math.abs(across)<2.9){
          const to = Math.sign(across)||1, go = (3.1-Math.abs(across))*Math.min(1,dt*9)
          if(go>0){ p.ox += c*to*go; p.oz += s*to*go; if(!p.hop) p.hop = .001 }
        }
      }
      const back = Math.exp(-dt*.55)
      p.ox *= back; p.oz *= back
      if(p.hop){ p.hop += dt*2.3; if(p.hop>1) p.hop = far<6?.001:0 }
      p.x = p.bx+p.ox; p.z = p.bz+p.oz
      p.phase += v*dt*3.9
      let d = p.h-p.turn; d = Math.atan2(Math.sin(d),Math.cos(d)); p.turn += d*Math.min(1,dt*6)
      place.position.set(p.x,Math.sin(Math.min(1,p.hop)*pi)*.7,p.z); place.rotation.set(0,-p.turn,0); place.scale.setScalar(p.size*Math.min(1,p.seen*2)); place.updateMatrix()
      crowd.setMatrixAt(p.i,place.matrix)
      gait.array[p.i*2] = p.phase; gait.array[p.i*2+1] = .5+(p.hop?.5:0)
      n++
      if(!umbrellas||!p.wet) place.scale.setScalar(0),place.updateMatrix()
      roof.setMatrixAt(p.i,place.matrix)
    }
    place.rotation.set(0,0,0); place.scale.setScalar(0); place.updateMatrix()
    for(const p of people) if(!p.on){ crowd.setMatrixAt(p.i,place.matrix); roof.setMatrixAt(p.i,place.matrix) }
    crowd.visible = n>0
    roof.visible = n>0&&umbrellas
    crowd.instanceMatrix.needsUpdate = roof.instanceMatrix.needsUpdate = gait.needsUpdate = true
  }

  return {
    things,people,lots,trees,
    /** Small things that the mirror in the street does not need */
    hidden:[...KINDS.map(k=>k.mesh),roof],
    /** Everything stands where it belongs again. */
    tidy(){ for(const o of things){ Object.assign(o,{x:o.home[0],y:0,z:o.home[1],vx:0,vy:0,vz:0,tip:0,spin:0,loose:0}) } for(const p of people) p.on = false; age = 9 },
    /** One step for whoever drives. Returns how many things flew. */
    knock,
    animate(dt,car,level,falling){
      if((age += dt)>.4){
        age = age>5?age:0
        const reach = [NEAR,NEAR,80,60,45][level]
        near = free.filter(o=>Math.abs(o.x-car.x)<reach&&Math.abs(o.z-car.z)<reach)
        const close = lots.map(q=>[Math.hypot(q.x-car.x,q.z-car.z),q]).filter(([d])=>d<150).sort((a,b)=>a[0]-b[0])
        for(let i=0;i<PARKED;i++){
          const q = close[i]?.[1]
          q?fleet.put(i,q.x,0,q.z,q.h):fleet.put(i,0,-99,0,0)
          if(q) fleet.color(i,q.tone)
        }
        fleet.done()
      }
      drawThings()
      walk(dt,car,[PEOPLE,36,24,14,0][level],falling)
      if(age>5) age = 0
    }
  }
}
