// The dungeon below the data centre in Dæmon, the third game of NutaFlow 3D: where rooms, walls and lights are.
// One square is one metre. The same numbers serve the pictures, the shadows and everybody who walks here.
import { seeded } from './flow-city.js'

export const SIZE = 128, FINE = 2, TEX = SIZE*FINE   // squares per side, and how many points of the light lie along one
const clamp = (v,lo,hi) => Math.max(lo,Math.min(v,hi))

/**
 * Builds a floor of the dungeon: rooms in a row, joined by passages with a gate in each. `seed` makes the same one again.
 * A room is {x,z,w,d,in,out,altar,portal,...}; x and z are its middle.
 */
export function createDungeon({seed,rooms:count,boss=true}){
  const rand = seeded(seed), pick = list => list[Math.floor(rand()*list.length)], between = (a,b) => a+Math.floor(rand()*(b-a+1))
  const open = new Uint8Array(SIZE*SIZE), rooms = [], gates = [], passages = []
  const index = (x,z) => z*SIZE+x
  const carve = (x0,z0,x1,z1) => { for(let z=z0;z<=z1;z++) for(let x=x0;x<=x1;x++) open[index(x,z)] = 1 }
  const overlaps = (a,b,room) => a.x0-room<=b.x1&&a.x1+room>=b.x0&&a.z0-room<=b.z1&&a.z1+room>=b.z0
  // Rooms follow each other to the right or up, sometimes down, and never touch an older one.
  const WAYS = [[1,0],[0,-1],[0,1],[-1,0]]
  function grow(){
    rooms.length = gates.length = passages.length = 0
    let at = {x0:0,z0:0,x1:0,z1:0}, before = null
    for(let i=0;i<count;i++){
      const last = i===count-1&&boss, w = last?29:between(20,25), d = last?25:between(17,21)
      if(!i){ const x0 = 12+between(0,8), z0 = Math.floor(SIZE/2)+between(-8,8)-Math.floor(d/2); at = {x0,z0,x1:x0+w-1,z1:z0+d-1} }
      else{
        let found = null
        for(let tries=0;tries<30&&!found;tries++){
          const [dx,dz] = pick(WAYS), long = 8+between(0,2), old = rooms[i-1]
          if(before&&before[0]===-dx&&before[1]===-dz) continue
          const cx = Math.round((old.x0+old.x1)/2)+(dz?between(-3,3):0), cz = Math.round((old.z0+old.z1)/2)+(dx?between(-2,2):0)
          const x0 = dx>0?old.x1+long+1:dx<0?old.x0-long-w:cx-Math.floor(w/2), z0 = dz>0?old.z1+long+1:dz<0?old.z0-long-d:cz-Math.floor(d/2)
          const room = {x0,z0,x1:x0+w-1,z1:z0+d-1}
          if(x0<5||z0<8||room.x1>SIZE-6||room.z1>SIZE-6||rooms.some(r=>overlaps(room,r,4))) continue
          found = {room,dx,dz,cx,cz,old}
        }
        if(!found) return false
        const {room,dx,dz,cx,cz,old} = found, half = 2
        const p = dx?{x0:dx>0?old.x1+1:room.x1+1,x1:dx>0?room.x0-1:old.x0-1,z0:cz-half,z1:cz+half}:{x0:cx-half,x1:cx+half,z0:dz>0?old.z1+1:room.z1+1,z1:dz>0?room.z0-1:old.z0-1}
        passages.push(p)
        // A passage has an arch at both ends. The fire burns in the one next to the room that somebody is in.
        const [first,second] = dx+dz>0?[0,1]:[1,0], end = far => dx?{x:(far?p.x1:p.x0)+.5,z:cz+.5}:{x:cx+.5,z:(far?p.z1:p.z0)+.5}
        gates.push({...end(first),ends:[end(first),end(second)],dx,dz,wide:half*2+1,open:0,wanted:0})
        at = room; before = [dx,dz]
      }
      rooms.push({...at,i,last,w,d,x:(at.x0+at.x1+1)/2,z:(at.z0+at.z1+1)/2})
    }
    return true
  }
  while(!grow());
  for(const r of rooms) carve(r.x0,r.z0,r.x1,r.z1)
  for(const p of passages) carve(p.x0,p.z0,p.x1,p.z1)
  // Corners are cut off or stepped, so no room is a plain box.
  for(const r of rooms){
    const style = pick(['cut','step','plain','cut'])
    for(const [x,z,sx,sz] of [[r.x0,r.z0,1,1],[r.x1,r.z0,-1,1],[r.x0,r.z1,1,-1],[r.x1,r.z1,-1,-1]]) for(let a=0;a<4;a++) for(let b=0;b<4;b++)
      if(style==='cut'&&a+b<3||style==='step'&&a<2&&b<3) open[index(x+a*sx,z+b*sz)] = 0
  }

  /* Furniture. What is solid stands in the way of light and feet: [x, z, half width, half depth, round]. */

  const solids = [], pillars = [], coffins = [], fires = [], candles = [], piles = [], banners = [], chains = []
  const isOpen = (x,z) => x>=0&&z>=0&&x<SIZE&&z<SIZE&&open[index(Math.floor(x),Math.floor(z))]===1
  const nearGate = (x,z,room) => gates.some(g=>g.ends.some(e=>Math.hypot(e.x-x,e.z-z)<room))
  const doors = r => passages.flatMap(p=>[[clamp((p.x0+p.x1+1)/2,r.x0,r.x1+1),clamp((p.z0+p.z1+1)/2,r.z0,r.z1+1),p]]).filter(([,,p])=>p.x0-1<=r.x1+1&&p.x1+1>=r.x0-1&&p.z0-1<=r.z1+1&&p.z1+1>=r.z0-1)
  const free = (r,x,z,room) => isOpen(x,z)&&!doors(r).some(([a,b])=>Math.hypot(a-x,b-z)<4.4)&&!solids.some(s=>Math.hypot(s[0]-x,s[1]-z)<room+Math.max(s[2],s[3]))
  const wall = (r,side,at) => side==='n'?[r.x0+at*r.w,r.z0]:side==='w'?[r.x0,r.z0+at*r.d]:[r.x1+1,r.z0+at*r.d]
  for(const r of rooms){
    const first = !r.i
    // The altar: where the services want to go. The well: where they come from.
    const side = pick([-1,1])
    r.altar = {x:r.x+side*(r.w*.5-4.6),z:r.z-r.d*.5+4.8}
    r.well = {x:r.x-side*(r.w*.5-4.4),z:r.z+r.d*.5-4.4}
    if(doors(r).some(([a,b])=>Math.hypot(a-r.altar.x,b-r.altar.z)<5)) r.altar.x = r.x-side*(r.w*.5-4.6)
    if(Math.hypot(r.well.x-r.altar.x,r.well.z-r.altar.z)<11) r.well.x = 2*r.x-r.altar.x
    if(r.last){ r.altar = {x:r.x,z:r.z-r.d*.5+5}; r.well = null }
    solids.push([r.altar.x,r.altar.z,1.25,1.25,1])
    if(r.well) solids.push([r.well.x,r.well.z,.01,.01,1])
    // Pillars in two rows or around the middle
    const rows = r.last?[[-.3,-.24],[.3,-.24],[-.3,.24],[.3,.24],[-.38,0],[.38,0]]:pick([[[-.24,-.2],[.24,-.2],[-.24,.2],[.24,.2]],[[-.3,0],[.3,0]],[[-.26,-.16],[.26,.16]]])
    for(const [a,b] of rows){ const x = Math.round(r.x+a*r.w)+.5, z = Math.round(r.z+b*r.d)+.5; if(free(r,x,z,1.9)){ solids.push([x,z,.72,.72,0]); pillars.push([x,z]) } }
    // Racks like stone coffins along the walls
    for(let k=0;k<(r.last?7:9);k++){
      const s = pick(['n','n','w','e']), at = .1+rand()*.8, [wx,wz] = wall(r,s,at), x = s==='n'?Math.round(wx)+.5:wx+(s==='w'?.95:-.95), z = s==='n'?wz+.95:Math.round(wz)+.5
      if(!free(r,x,z,1.5)||!isOpen(x+(s==='w'?1.6:s==='e'?-1.6:0),z+(s==='n'?1.6:0))) continue
      if(s==='n'?isOpen(x,z-1.4):isOpen(x+(s==='w'?-1.4:1.4),z)) continue
      solids.push([x,z,s==='n'?.62:.72,s==='n'?.72:.62,0])
      coffins.push([x,z,s==='n'?0:s==='w'?Math.PI/2:-Math.PI/2,rand()])
    }
    // Bowls of fire give the light of a room.
    const places = r.last?[[-.4,-.38],[.4,-.38],[-.4,.38],[.4,.38],[-.16,-.4],[.16,-.4]]:[[-.38,-.36],[.38,-.36],[-.38,.36],[.38,.36],[0,-.4]]
    for(const [a,b] of places){
      if(fires.filter(f=>f[2]===r.i).length>=(first?4:r.last?6:4)) break
      const x = r.x+a*r.w, z = r.z+b*r.d
      if(free(r,x,z,1.5)){ solids.push([x,z,.42,.42,1]); fires.push([x,z,r.i]) }
    }
    for(let k=0;k<6;k++){ const x = r.x0+1+rand()*(r.w-2), z = r.z0+.8+rand()*2.2; if(free(r,x,z,.8)) candles.push([x,z,rand()]) }
    for(let k=0;k<5;k++){ const x = r.x0+1+rand()*(r.w-2), z = r.z0+1+rand()*(r.d-2); if(free(r,x,z,1)&&(Math.abs(x-r.x)>r.w*.3||Math.abs(z-r.z)>r.d*.3)) piles.push([x,z,rand()]) }
    for(let k=0;k<3;k++){ const x = Math.round(r.x0+(.2+.3*k)*r.w)+.5; if(isOpen(x,r.z0+.5)&&!isOpen(x,r.z0-.5)&&!doors(r).some(([a,b])=>Math.hypot(a-x,b-r.z0)<4)) banners.push([x,r.z0]) }
    for(let k=0;k<4;k++) chains.push([r.x0+2+rand()*(r.w-4),r.z0+2+rand()*(r.d*.5),2+rand()*2.4])
  }
  // Two fires in the middle of every passage
  for(const {ends:[a,b],dx} of gates) for(const s of [-1,1]) fires.push([(a.x+b.x)/2+(dx?0:s*1.95),(a.z+b.z)/2+(dx?s*1.95:0),-1])

  /* How far it is to the next wall, for shadows and for feet */

  const far = new Float32Array(TEX*TEX)
  {
    const R = 7*FINE
    const solid = (x,z) => !isOpen(x,z)
    const block = new Uint8Array(TEX*TEX)
    for(let j=0;j<TEX;j++) for(let i=0;i<TEX;i++) block[j*TEX+i] = solid((i+.5)/FINE,(j+.5)/FINE)?1:0
    // Two passes give the distance along rows, then the shortest way over the columns.
    const line = new Float32Array(TEX*TEX)
    for(let j=0;j<TEX;j++){
      let d = 99
      for(let i=0;i<TEX;i++){ d = block[j*TEX+i]?0:d+1; line[j*TEX+i] = d }
      d = 99
      for(let i=TEX-1;i>=0;i--){ d = block[j*TEX+i]?0:d+1; line[j*TEX+i] = Math.min(line[j*TEX+i],d) }
    }
    for(let j=0;j<TEX;j++) for(let i=0;i<TEX;i++){
      if(block[j*TEX+i]){ far[j*TEX+i] = -.25; continue }
      let best = R
      for(let k=-R;k<=R;k++){ const q = j+k; if(q<0||q>=TEX) continue; const d = Math.hypot(line[q*TEX+i],k); if(d<best) best = d }
      far[j*TEX+i] = (best-.5)/FINE
    }
    for(const [x,z,w,d,round] of solids){
      if(w<.1) continue
      for(let j=Math.max(0,Math.floor((z-7)*FINE));j<Math.min(TEX,(z+7)*FINE);j++) for(let i=Math.max(0,Math.floor((x-7)*FINE));i<Math.min(TEX,(x+7)*FINE);i++){
        const px = Math.abs((i+.5)/FINE-x), pz = Math.abs((j+.5)/FINE-z)
        const own = round?Math.hypot(px,pz)-w:Math.hypot(Math.max(px-w,0),Math.max(pz-d,0))+Math.min(Math.max(px-w,pz-d),0)
        far[j*TEX+i] = Math.min(far[j*TEX+i],own)
      }
    }
  }
  function distance(x,z){
    const u = clamp(x*FINE-.5,0,TEX-1.001), v = clamp(z*FINE-.5,0,TEX-1.001), i = Math.floor(u), j = Math.floor(v), a = u-i, b = v-j, n = j*TEX+i
    return (far[n]*(1-a)+far[n+1]*a)*(1-b)+(far[n+TEX]*(1-a)+far[n+TEX+1]*a)*b
  }
  /** Keeps a body of a radius out of walls and closed gates. Returns the free place. */
  const spot = {x:0,z:0,hit:false}
  function push(x,z,radius){
    spot.hit = false
    for(let k=0;k<3;k++){
      const d = distance(x,z)
      if(d>=radius) break
      const nx = distance(x+.3,z)-distance(x-.3,z), nz = distance(x,z+.3)-distance(x,z-.3), l = Math.hypot(nx,nz)
      if(l<1e-4) break
      x += nx/l*(radius-d); z += nz/l*(radius-d)
      spot.hit = true
    }
    for(const g of gates) if(g.open<.7){
      const a = (x-g.x)*g.dx+(z-g.z)*g.dz, c = (x-g.x)*g.dz+(z-g.z)*g.dx, room = .55+radius
      if(Math.abs(a)<room&&Math.abs(c)<g.wide/2+1){ const side = a<0?-1:1; x += g.dx*(side*room-a); z += g.dz*(side*room-a); spot.hit = true }
    }
    spot.x = x; spot.z = z
    return spot
  }
  /** Is the straight way between two places free? */
  function sees(ax,az,bx,bz,room=.15){
    const long = Math.hypot(bx-ax,bz-az)
    for(let s=0;s<long;){
      const x = ax+(bx-ax)*s/long, z = az+(bz-az)*s/long, d = distance(x,z)
      if(d<room) return false
      if(gates.some(g=>g.open<.7&&Math.abs((x-g.x)*g.dx+(z-g.z)*g.dz)<.4&&Math.abs((x-g.x)*g.dz+(z-g.z)*g.dx)<3)) return false
      s += Math.max(.2,d*.8)
    }
    return true
  }

  /* Finding a way: a wave over the squares from the goal, kept until the goal moves to another square. */

  const waves = new Map()
  function wave(x,z){
    const goal = index(Math.floor(x),Math.floor(z))
    let found = waves.get(goal)
    if(found) return found
    if(waves.size>12) waves.delete(waves.keys().next().value)
    const steps = new Uint16Array(SIZE*SIZE).fill(65535), list = new Uint32Array(SIZE*SIZE)
    let head = 0, tail = 0
    steps[goal] = 0; list[tail++] = goal
    while(head<tail){
      const n = list[head++], s = steps[n]+1, cx = n%SIZE, cz = Math.floor(n/SIZE)
      for(const [dx,dz] of WAYS){
        const ax = cx+dx, az = cz+dz, m = index(ax,az)
        if(ax<1||az<1||ax>=SIZE-1||az>=SIZE-1||!open[m]||steps[m]!==65535||distance(ax+.5,az+.5)<.34) continue
        steps[m] = s; list[tail++] = m
      }
    }
    found = steps
    waves.set(goal,found)
    return found
  }
  /** The direction from a place towards a goal around all corners. */
  const way = {x:0,z:0}
  function towards(x,z,gx,gz,radius=.4){
    const long = Math.hypot(gx-x,gz-z)||1
    way.x = (gx-x)/long; way.z = (gz-z)/long
    if(long<1.2||sees(x,z,gx,gz,radius)) return way
    const steps = wave(gx,gz), cx = Math.floor(x), cz = Math.floor(z)
    let best = steps[index(cx,cz)], bx = gx, bz = gz
    for(let a=-2;a<=2;a++) for(let b=-2;b<=2;b++){
      const ax = cx+a, az = cz+b, s = steps[index(ax,az)]
      if(s<best&&sees(x,z,ax+.5,az+.5,radius*.7)){ best = s; bx = ax+.5; bz = az+.5 }
    }
    const l = Math.hypot(bx-x,bz-z)||1
    way.x = (bx-x)/l; way.z = (bz-z)/l
    return way
  }

  /** The light of fires and candles as a picture of the ground, with the shadows of walls and pillars in it. */
  function bake(tones){
    const light = new Float32Array(TEX*TEX*4)
    const lamps = [...fires.map(([x,z])=>[x,z,tones.fire,12,1]),...candles.map(([x,z])=>[x,z,tones.candle,4.2,.34]),
      ...rooms.map(r=>[r.altar.x,r.altar.z+.2,tones.altar,8,.62]),...rooms.filter(r=>r.well).map(r=>[r.well.x,r.well.z,tones.well,7.5,.6])]
    for(const [lx,lz,tone,reach,power] of lamps){
      const i0 = Math.max(0,Math.floor((lx-reach)*FINE)), i1 = Math.min(TEX-1,(lx+reach)*FINE), j0 = Math.max(0,Math.floor((lz-reach)*FINE)), j1 = Math.min(TEX-1,(lz+reach)*FINE)
      for(let j=j0;j<=j1;j++) for(let i=i0;i<=i1;i++){
        const x = (i+.5)/FINE, z = (j+.5)/FINE, l = Math.hypot(x-lx,z-lz)
        if(l>reach) continue
        // A ray from the light to the place; it starts outside the bowl.
        let shade = 1
        for(let s=.75;s<l-.1;){
          const d = distance(lx+(x-lx)*s/l,lz+(z-lz)*s/l)
          shade = Math.min(shade,clamp(.5+d*7/Math.max(1,s*.7),0,1))
          if(shade<.02) break
          s += clamp(d,.18,1)
        }
        const q = 1-l/reach, v = power*shade*q*q/(1+l*l*.05), n = (j*TEX+i)*4
        light[n] += tone[0]*v; light[n+1] += tone[1]*v; light[n+2] += tone[2]*v
      }
    }
    for(let n=0;n<TEX*TEX;n++) light[n*4+3] = far[n]
    return light
  }
  return {rooms,gates,passages,open,isOpen,pillars,coffins,fires,candles,piles,banners,chains,solids,distance,push,sees,towards,bake,rand,
    /** The number of the room a place lies in, -1 between them. */
    roomAt:(x,z)=>rooms.findIndex(r=>x>=r.x0&&x<=r.x1+1&&z>=r.z0&&z<=r.z1+1)}
}
