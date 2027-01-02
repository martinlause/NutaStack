// Who walks through the dungeon of Dæmon: the knight, the cloaked services and everything with horns.
// A figure is one shape. Every corner knows the limb it belongs to, and the graphics chip swings the limbs, so a crowd costs little.
import * as T from './three.min.js'
import { join, cuboid } from './flow-city.js'
import { glow, LIGHT } from './flow-crypt-look.js'

const pi = Math.PI
// Limbs: 0 body, 1 and 2 legs, 3 left arm, 4 right arm with the weapon, 5 head, 6 cape or tail, 7 and 8 wings
function figure(limbs,pivots){
  const shapes = Object.entries(limbs).map(([bone,parts])=>{ const g = join(parts); g.setAttribute('bone',new T.BufferAttribute(new Float32Array(g.attributes.position.count).fill(Number(bone)),1)); return g })
  const out = new T.BufferGeometry()
  for(const [name,size] of [['position',3],['normal',3],['color',3],['bone',1]]){
    const all = new Float32Array(shapes.reduce((n,g)=>n+g.attributes[name].array.length,0))
    let at = 0
    for(const g of shapes){ all.set(g.attributes[name].array,at); at += g.attributes[name].array.length }
    out.setAttribute(name,new T.BufferAttribute(all,size))
  }
  out.pivots = Array.from({length:9},(_,i)=>new T.Vector3(...(pivots[i]||[0,0,0])))
  return out
}
const ball = (r,x=1,y=1,z=1,d=1) => new T.IcosahedronGeometry(r,d).scale(x,y,z)
const tube = (a,b,h,n=8) => new T.CylinderGeometry(a,b,h,n)
const spike = (r,h,n=6) => new T.ConeGeometry(r,h,n)
const lit = (color,power=2.4) => ({color,power})
// A horn of three pieces that bends
const horn = (s,x,y,z,size,paint='#c9b9a0') => [0,1,2].map(i=>[tube((.085-.028*(i+1))*size+.004,(.085-.028*i)*size,.24*size,6),paint,x+s*(.07+.13*i-.035*i*i)*size,y+(.07+.17*i+.02*i*i)*size,z,0,0,-s*(1.05-.42*i)])

const STEEL = '#939ba8', DARKSTEEL = '#484f5d', GOLD = '#c79a45', RED = '#9c231c', LEATHER = '#4a3325'
const SHAPES = {
  // The packet of the walkthrough has grown up and wears armour; its eyes are still the same.
  hero:()=>figure({
    0:[[tube(.33,.25,.52,8),STEEL,0,1.24],[tube(.26,.31,.22,8),DARKSTEEL,0,.92],[cuboid(.3,.34,.1),STEEL,-.13,1.3,.25,.12,-.2],[cuboid(.3,.34,.1),STEEL,.13,1.3,.25,.12,.2],[new T.TorusGeometry(.27,.045,6,14),LEATHER,0,.98,0,pi/2],[cuboid(.13,.1,.06),GOLD,0,.98,.28],
      [cuboid(.26,.52,.04),RED,0,.66,.24,-.06],[cuboid(.3,.03,.045),GOLD,0,.42,.258,-.06],[cuboid(.12,.15,.03),GOLD,0,1.33,.33],[tube(.2,.24,.12,8),DARKSTEEL,0,1.53],
      ...[-1,1].flatMap(s=>[[ball(.235,1,.82,1),STEEL,s*.41,1.47],[new T.TorusGeometry(.2,.03,5,12),GOLD,s*.43,1.41,0,pi/2],[spike(.06,.2),GOLD,s*.47,1.68,0,0,0,-s*.5],[cuboid(.16,.3,.3),DARKSTEEL,s*.19,.72,0,0,0,s*.12]])],
    1:[[tube(.115,.1,.4,7),DARKSTEEL,-.15,.62],[tube(.1,.13,.42,7),STEEL,-.16,.27],[ball(.1),GOLD,-.155,.47,.07],[cuboid(.2,.13,.36),DARKSTEEL,-.16,.07,.06]],
    2:[[tube(.115,.1,.4,7),DARKSTEEL,.15,.62],[tube(.1,.13,.42,7),STEEL,.16,.27],[ball(.1),GOLD,.155,.47,.07],[cuboid(.2,.13,.36),DARKSTEEL,.16,.07,.06]],
    // The shield shows a wall of bricks.
    3:[[tube(.09,.08,.36,7),DARKSTEEL,-.47,1.22],[tube(.08,.1,.32,7),STEEL,-.48,.95,.08,-.5],[tube(.36,.3,.05,6),DARKSTEEL,-.6,.98,.2,0,pi/2,pi/2],[cuboid(.05,.74,.5),DARKSTEEL,-.6,1,.2],[spike(.25,.3,4).rotateY(pi/4).scale(.14,1,1),DARKSTEEL,-.6,.5,.2,pi],
      ...[0,1,2,3].flatMap(r=>(r%2?[-.115,.115]:[-.17,0,.17]).map(c=>[cuboid(.03,.135,r%2?.2:.145),r<1?'#e0792c':r<2?'#c4512a':'#a83a26',-.645,.75+r*.16,.2+c])),[new T.TorusGeometry(.4,.022,4,4).rotateY(pi/2).scale(1,1,.66),GOLD,-.63,1,.2]],
    4:[[tube(.09,.08,.36,7),DARKSTEEL,.47,1.22],[tube(.08,.1,.32,7),STEEL,.48,.95,.08,-.5],[ball(.085),LEATHER,.48,.8,.19],[tube(.028,.028,.3,6),LEATHER,.48,.82,.25,pi/2-.25],[cuboid(.36,.05,.07),GOLD,.48,.86,.41,-.25],[ball(.05),GOLD,.48,.78,.09],
      [cuboid(.1,.028,1.12).translate(0,0,.58),STEEL,.48,.87,.42,-.25],[cuboid(.035,.045,1.02).translate(0,0,.58),'#ffffff',.48,.87,.42,-.25],[spike(.052,.2,4).rotateX(pi/2).scale(1,.4,1),STEEL,.48,1.16,1.62,-.25]],
    5:[[new T.RoundedBoxGeometry(.44,.42,.42,2,.1),'#e6eaee',0,1.78],[new T.RoundedBoxGeometry(.36,.22,.08,2,.04),'#0e1114',0,1.79,.19],[cuboid(.06,.095,.03),lit('#7ff5e2',3),-.085,1.8,.235],[cuboid(.06,.095,.03),lit('#7ff5e2',3),.085,1.8,.235],[cuboid(.07,.1,.46),GOLD,0,2.01,-.02],[cuboid(.05,.24,.34),RED,0,2.13,-.06,-.14],
      ...[-1,1].flatMap(s=>[[tube(.1,.1,.06,10).rotateZ(pi/2),GOLD,s*.235,1.79],[spike(.04,.24,5),GOLD,s*.27,1.95,-.02,0,0,-s*.35]])],
    6:[[cuboid(.56,.05,.1),GOLD,0,1.5,-.24],...[0,1,2,3,4].flatMap(i=>[-1.5,-.5,.5,1.5].map(c=>[cuboid(.155+i*.02,.27,.03),c%1?(i>3?'#6d1611':RED):RED,c*(.145+i*.021),1.36-i*.24,-.3-i*.035-Math.abs(c)*-.02,.13]))]
  },[[0,.9,0],[-.15,.82,0],[.15,.82,0],[-.44,1.42,0],[.44,1.42,0],[0,1.56,0],[0,1.5,-.22]]),
  // A service on its way: a hood, a lantern, and nothing in the face that would give it away
  pilgrim:()=>figure({
    0:[[tube(.24,.5,1.16,9),'#6f7890',0,.62],[tube(.3,.24,.26,9),'#7d87a0',0,1.3],[tube(.5,.54,.1,9),'#4d556a',0,.07],[new T.TorusGeometry(.29,.03,5,12),GOLD,0,.98,0,pi/2],[cuboid(.1,.5,.03),'#d6c7a2',0,.72,.38,-.2]],
    3:[[tube(.09,.15,.44,7),'#6f7890',-.34,1.12,.1,-.6]],
    4:[[tube(.09,.15,.44,7),'#6f7890',.34,1.12,.1,-.6],[tube(.018,.018,.34,5),DARKSTEEL,.36,.98,.34],[cuboid(.17,.2,.17),DARKSTEEL,.36,.72,.34],[cuboid(.11,.13,.19),'#ffffff',.36,.72,.34],[cuboid(.19,.13,.11),'#ffffff',.36,.72,.34]],
    5:[[ball(.27,1,1.1,1.05),'#7d87a0',0,1.55],[spike(.2,.42,7),'#7d87a0',0,1.84,-.12,-.5],[ball(.2,1,1.05,.6),'#0a0b10',0,1.52,.16],[cuboid(.045,.06,.03),lit('#dbe7ff',1.9),-.07,1.55,.275],[cuboid(.045,.06,.03),lit('#dbe7ff',1.9),.07,1.55,.275]]
  },[[0,0,0],0,0,[-.3,1.3,0],[.3,1.3,0],[0,1.36,0]].map(v=>v||[0,0,0])),
  // A zombie process: ended long ago, still in the list
  zombie:()=>figure({
    0:[[tube(.28,.22,.5,7),'#5d6b52',0,1.1,.06,.3],[tube(.22,.25,.2,7),'#4a3f35',0,.84],[cuboid(.34,.3,.06),'#3b3530',.06,1.16,.27,.3,.2],[cuboid(.06,.06,.5),'#20242a',-.14,1.28,-.14,.7],[cuboid(.05,.05,.44),lit('#a6ff5a',1.5),.12,1.3,-.14,.9],...[0,1,2].map(i=>[cuboid(.36,.03,.04),'#b9b59c',0,1+.11*i,.25+.03*i,.3])],
    1:[[tube(.1,.08,.42,6),'#4d4438',-.13,.6],[tube(.07,.08,.42,6),'#5d6b52',-.14,.24],[cuboid(.16,.1,.3),'#39332c',-.14,.05,.06]],
    2:[[tube(.1,.08,.42,6),'#4d4438',.13,.6],[tube(.07,.08,.42,6),'#5d6b52',.14,.24],[cuboid(.16,.1,.3),'#39332c',.14,.05,.06]],
    3:[[tube(.08,.06,.42,6),'#5d6b52',-.34,1.2,.18,-1.2],[tube(.06,.05,.4,6),'#6b7a5e',-.34,1.3,.56,-1.5],...[0,1,2].map(i=>[spike(.022,.16,4),'#d8d2b8',-.4+i*.06,1.31,.83,pi/2])],
    4:[[tube(.08,.06,.42,6),'#5d6b52',.34,1.2,.18,-1.2],[tube(.06,.05,.4,6),'#6b7a5e',.34,1.26,.56,-1.4],...[0,1,2].map(i=>[spike(.022,.16,4),'#d8d2b8',.28+i*.06,1.26,.83,pi/2])],
    5:[[ball(.2,.95,1.1,1),'#77866a',0,1.55,.2],[cuboid(.2,.07,.12),'#2a1f1b',0,1.44,.34,.3],[ball(.04),lit('#ff3a1c',3),-.075,1.58,.375],[ball(.04),lit('#ff3a1c',3),.075,1.58,.375]]
  },[[0,.8,0],[-.13,.78,0],[.13,.78,0],[-.3,1.3,.08],[.3,1.3,.08],[0,1.4,.14]]),
  bug:()=>figure({
    0:[[ball(.33,1,.62,1.25),'#2f2733',0,.36,-.16],[ball(.2,1.1,.7,.9),'#43303a',0,.32,.28],...[-1,1].map(s=>[ball(.27,.55,.5,1.15),'#5a2a3a',s*.14,.46,-.2,0,s*.12]),[cuboid(.03,.03,.5),lit('#ff3d6e',2.2),0,.575,-.2],[spike(.06,.3,5),'#1d181f',0,.42,-.62,-1.9]],
    1:[...[[-1,.25],[1,0],[-1,-.3]].flatMap(([s,z])=>[[tube(.03,.035,.42,5),'#1d181f',s*.42,.42,z,0,0,s*1.05],[tube(.012,.03,.46,5),'#1d181f',s*.68,.2,z*1.3,0,0,s*.35]])],
    2:[...[[1,.25],[-1,0],[1,-.3]].flatMap(([s,z])=>[[tube(.03,.035,.42,5),'#1d181f',s*.42,.42,z,0,0,s*1.05],[tube(.012,.03,.46,5),'#1d181f',s*.68,.2,z*1.3,0,0,s*.35]])],
    5:[[ball(.13,1.1,.8,1),'#241c26',0,.3,.5],...[-1,1].flatMap(s=>[[ball(.045),lit('#ffb02e',3),s*.07,.37,.59],[spike(.035,.24,5),'#c9b9a0',s*.09,.26,.68,pi/2,0,s*.35]])]
  },[[0,.3,0],[0,.36,0],[0,.36,0],0,0,[0,.3,.4]].map(v=>v||[0,0,0])),
  // A script kiddie: small, hooded, and it found the staff somewhere on the Internet
  imp:()=>figure({
    0:[[tube(.17,.32,.66,8),'#54235e',0,.5],[tube(.22,.18,.2,8),'#6b2f78',0,.9],[cuboid(.14,.3,.04),'#d9b24a',0,.56,.27,-.2]],
    1:[[tube(.05,.05,.26,5),'#a0453a',-.1,.14],[cuboid(.1,.06,.2),'#7c2f27',-.1,.03,.04]],2:[[tube(.05,.05,.26,5),'#a0453a',.1,.14],[cuboid(.1,.06,.2),'#7c2f27',.1,.03,.04]],
    3:[[tube(.045,.06,.34,6),'#a0453a',-.25,.76,.1,-.9]],
    4:[[tube(.045,.06,.34,6),'#a0453a',.25,.76,.1,-.9],[tube(.022,.03,1.3,6),LEATHER,.28,.72,.26],[ball(.11),'#ffffff',.28,1.44,.26],...[0,1,2].map(i=>[spike(.03,.22,4),'#c9b9a0',.28+Math.cos(i*2.1)*.1,1.36,.26+Math.sin(i*2.1)*.1])],
    5:[[ball(.23,1,1,1.05),'#6b2f78',0,1.14],[ball(.17,1,.95,.7),'#a0453a',0,1.1,.11],...[-1,1].flatMap(s=>[[ball(.035),lit('#ffe04a',3),s*.065,1.13,.225],...horn(s,s*.1,1.27,.04,.8),[spike(.05,.24,4),'#a0453a',s*.25,1.12,0,0,0,-s*1.5]])],
    6:[[tube(.02,.035,.5,5),'#a0453a',0,.28,-.36,1],[spike(.06,.16,4),'#a0453a',0,.17,-.6,-2]]
  },[[0,.4,0],[-.1,.28,0],[.1,.28,0],[-.2,.9,0],[.2,.9,0],[0,.96,0],[0,.36,-.18]]),
  // Ransomware: it locks everything and keeps the key
  brute:()=>figure({
    0:[[tube(.56,.38,.82,8),'#4d5a73',0,1.66,.02,.1],[tube(.38,.44,.34,8),'#2c3342',0,1.14],[ball(.42,1.5,.7,1),'#3b4559',0,2.02,-.06],[new T.TorusGeometry(.15,.045,6,12,pi),'#d9b24a',0,1.84,.52],[cuboid(.42,.34,.14),'#d9b24a',0,1.66,.5],[cuboid(.07,.13,.03),lit('#ff3a1c',2.4),0,1.65,.58],
      ...[-1,1].flatMap(s=>[[ball(.34,1,.8,1),'#6d7c99',s*.72,2.08],[spike(.08,.34),'#c9d2e0',s*.8,2.42,0,0,0,-s*.4],[spike(.07,.26),'#c9d2e0',s*1,2.24,0,0,0,-s*1],[cuboid(.07,.07,.9),'#8d96a6',s*.3,1.72,.02,0,0,0]])],
    1:[[tube(.2,.17,.5,7),'#2c3342',-.25,.86],[tube(.17,.22,.5,7),'#4d5a73',-.27,.36],[cuboid(.34,.16,.5),'#2c3342',-.27,.08,.08]],2:[[tube(.2,.17,.5,7),'#2c3342',.25,.86],[tube(.17,.22,.5,7),'#4d5a73',.27,.36],[cuboid(.34,.16,.5),'#2c3342',.27,.08,.08]],
    3:[[tube(.15,.13,.56,7),'#3b4559',-.82,1.7],[tube(.14,.19,.5,7),'#6d7c99',-.86,1.24,.1,-.4],[ball(.17),'#2c3342',-.86,.98,.22]],
    4:[[tube(.15,.13,.56,7),'#3b4559',.82,1.7],[tube(.14,.19,.5,7),'#6d7c99',.86,1.24,.1,-.4],[ball(.17),'#2c3342',.86,.98,.22],[tube(.05,.05,1.3,6),LEATHER,.86,1,.5,pi/2],[tube(.3,.3,.5,8).rotateZ(pi/2),'#59647a',.86,1,1.2],...[-1,1].map(s=>[spike(.13,.2,6),'#c9d2e0',.86+s*.34,1,1.2,0,0,-s*pi/2])],
    5:[[ball(.25,1,1.1,1),'#2c3342',0,2.3,.16],[cuboid(.3,.05,.1),lit('#57c4ff',3),0,2.32,.37],...[-1,1].flatMap(s=>horn(s,s*.17,2.42,.12,1.7)),[cuboid(.07,.3,.08),'#6d7c99',0,2.36,.4]]
  },[[0,1,0],[-.25,1.08,0],[.25,1.08,0],[-.76,2,0],[.76,2,0],[0,2.1,.1]]),
  // A fork bomb: whoever cuts it in two has two of them
  fork:()=>figure({
    0:[[ball(.5,1,.95,1,2),'#5c7a2c',0,.72],[ball(.43,1.05,.8,1.05,2),'#86a33a',0,.62,.06],...Array.from({length:7},(_,i)=>[ball(.1+.03*(i%3)),lit('#d7ff4a',1.25+.3*(i%2)),Math.cos(i*2.4)*.43,.72+Math.sin(i*1.7)*.28,Math.sin(i*2.4)*.43]),[cuboid(.5,.05,.06),'#222a14',0,.58,.48],...[0,1,2,3,4].map(i=>[spike(.045,.13,4),'#e6e0c4',-.2+i*.1,.55,.5,pi])],
    1:[[tube(.1,.13,.32,6),'#4b6426',-.24,.16],[cuboid(.2,.07,.3),'#3a4f1d',-.24,.035,.06]],2:[[tube(.1,.13,.32,6),'#4b6426',.24,.16],[cuboid(.2,.07,.3),'#3a4f1d',.24,.035,.06]],
    5:[...[-1,1].flatMap(s=>[[tube(.06,.09,.4,6),'#5c7a2c',s*.17,1.2,.04,0,0,-s*.35],[ball(.15),'#e6e0c4',s*.26,1.45,.06],[ball(.07),lit('#ff3a1c',3),s*.27,1.46,.18]])]
  },[[0,.5,0],[-.24,.3,0],[.24,.3,0],0,0,[0,1,0]].map(v=>v||[0,0,0])),
  // What was below the hood
  daemon:()=>figure({
    0:[[tube(.4,.26,.6,8),'#8c1f1a',0,1.5,.04,.2],[tube(.25,.3,.28,8),'#3a1512',0,1.1],[ball(.3,1.5,.7,1),'#a32a20',0,1.78],...[-1,1].map(s=>[ball(.17,1,.8,.6),'#a8342a',s*.15,1.66,.3]),[cuboid(.04,.5,.05),lit('#ff6a1c',1.8),0,1.44,.36,.2],...[-1,1].map(s=>[cuboid(.24,.04,.05),lit('#ff6a1c',1.5),s*.14,1.42,.35,.2,0,s*.5])],
    1:[[tube(.16,.11,.5,7),'#6f1813',-.19,.84,0,-.2],[tube(.09,.1,.5,7),'#8c1f1a',-.2,.36,-.04,.25],[cuboid(.17,.12,.32),'#1f0d0b',-.2,.06,.06]],2:[[tube(.16,.11,.5,7),'#6f1813',.19,.84,0,-.2],[tube(.09,.1,.5,7),'#8c1f1a',.2,.36,-.04,.25],[cuboid(.17,.12,.32),'#1f0d0b',.2,.06,.06]],
    3:[[tube(.12,.1,.48,7),'#8c1f1a',-.52,1.5],[tube(.1,.08,.46,7),'#a32a20',-.55,1.12,.14,-.6],...[0,1,2].map(i=>[spike(.03,.24,4),'#1f0d0b',-.62+i*.07,.88,.36,2.2])],
    4:[[tube(.12,.1,.48,7),'#8c1f1a',.52,1.5],[tube(.1,.08,.46,7),'#a32a20',.55,1.12,.14,-.6],[tube(.035,.035,1.5,6),'#1f0d0b',.56,.96,.34,pi/2-.3],...[-1,0,1].map(s=>[spike(.05,.46,5),'#d6c7a2',.56+s*.14,1.28+.02,1.2,pi/2-.3]),[cuboid(.36,.07,.07),'#1f0d0b',.56,1.2,1]],
    5:[[ball(.23,.95,1.1,1.05),'#a32a20',0,2.06,.1],[cuboid(.2,.1,.14),'#4a100c',0,1.93,.26],[ball(.05),lit('#ffd23a',3.4),-.09,2.1,.29],[ball(.05),lit('#ffd23a',3.4),.09,2.1,.29],...[-1,1].flatMap(s=>horn(s,s*.13,2.18,.06,1.9,'#2a1a16'))],
    6:[[tube(.03,.06,.7,5),'#6f1813',0,.8,-.45,1],[spike(.1,.24,4),'#1f0d0b',0,.56,-.8,-2]],
    ...Object.fromEntries([-1,1].map(s=>[s<0?7:8,[[tube(.03,.05,.9,5),'#3a1512',s*.55,2,-.32,0,0,-s*1.1],...[0,1,2,3].map(i=>[cuboid(.3,.9-.14*i,.02).translate(0,-.42+.07*i,0),i%2?'#5c1410':'#6f1813',s*(.3+.27*i),1.94+.13*i,-.32-.03*i,0,s*.15,s*.06*i])]]))
  },[[0,1,0],[-.19,1.06,0],[.19,1.06,0],[-.48,1.74,0],[.48,1.74,0],[0,1.84,.06],[0,1,-.2],[-.16,1.8,-.3],[.16,1.8,-.3]])
}

/** All figures of one kind. `put` is called for everybody in every picture. */
function crowd(scene,shape,most){
  const a = new Float32Array(most*4), b = new Float32Array(most*4), c = new Float32Array(most*4), place = new T.Object3D()
  const geometry = shape.clone()
  geometry.setAttribute('moves',new T.InstancedBufferAttribute(a,4)); geometry.setAttribute('state',new T.InstancedBufferAttribute(b,4)); geometry.setAttribute('glint',new T.InstancedBufferAttribute(c,4))
  const mesh = new T.InstancedMesh(geometry,new T.ShaderMaterial({uniforms:{...glow,pivots:{value:shape.pivots}},vertexColors:true,side:T.DoubleSide,
    vertexShader:`attribute float bone;attribute vec4 moves,state,glint;uniform vec3 pivots[9];uniform float time;varying vec3 vC,vN,vW,vP;varying vec4 vS,vG;
      vec3 turnX(vec3 p,float a){float s=sin(a),c=cos(a);return vec3(p.x,p.y*c-p.z*s,p.y*s+p.z*c);}
      vec3 turnY(vec3 p,float a){float s=sin(a),c=cos(a);return vec3(p.x*c+p.z*s,p.y,p.z*c-p.x*s);}
      vec3 turnZ(vec3 p,float a){float s=sin(a),c=cos(a);return vec3(p.x*c-p.y*s,p.x*s+p.y*c,p.z);}
      void main(){
        int k=int(bone+.5);vec3 o=k==0?pivots[0]:k==1?pivots[1]:k==2?pivots[2]:k==3?pivots[3]:k==4?pivots[4]:k==5?pivots[5]:k==6?pivots[6]:k==7?pivots[7]:pivots[8];
        float step_=sin(moves.x)*moves.y,hit=moves.z,x=0.,y=0.,z=0.,raise=state.z;
        // A blow: back first, then quickly to the front.
        float back=smoothstep(0.,.32,hit)*(1.-smoothstep(.32,.52,hit)),fore=smoothstep(.34,.56,hit)*(1.-smoothstep(.62,1.,hit));
        if(k==1)x=step_*.85;if(k==2)x=-step_*.85;
        if(k==3)x=-step_*.5-raise*1.5;if(k==4){x=step_*.4-back*2.3+fore*.75-raise*2.1;y=fore*-.55;}
        if(k==5){y=sin(time*1.1+moves.w)*.09*(1.-moves.y);x=sin(moves.x*2.)*.04*moves.y;}
        if(k==6)x=-.1-moves.y*.62-sin(moves.x*2.)*.1*moves.y-sin(time*1.7+moves.w+position.y*2.)*.05;
        if(k==7)y=-.25-.3*sin(time*3.+moves.w)-hit*.5;if(k==8)y=.25+.3*sin(time*3.+moves.w)+hit*.5;
        vec3 p=position-o,n=normal;
        p=turnZ(turnY(turnX(p,x),y),z)+o;n=turnZ(turnY(turnX(n,x),y),z);
        if(k!=1&&k!=2){
          // The upper body breathes, twists with a blow and leans into a run.
          float twist=back*.55-fore*.7,lean=moves.y*.13+fore*.22;
          vec3 w=p-pivots[0];w=turnX(turnY(w,twist),lean);p=w+pivots[0];n=turnX(turnY(n,twist),lean);
          p.y+=abs(cos(moves.x))*.055*moves.y+sin(time*2.1+moves.w)*.012;
        }
        // Whoever falls, falls backwards.
        float down=state.y;p=turnX(p,-down*1.45);n=turnX(n,-down*1.45);p.y+=down*.12;
        vC=color;vN=normalize(mat3(instanceMatrix)*n);vP=position;vS=state;vG=glint;
        vec4 w=instanceMatrix*vec4(p,1.);vW=w.xyz;gl_Position=projectionMatrix*viewMatrix*w;
      }`,
    fragmentShader:`${LIGHT} varying vec3 vC,vN,vW,vP;varying vec4 vS,vG;
      void main(){
        float burn=0.;
        if(vS.w>.001){float g=fbm(vP.xy*3.3+vP.z*2.);if(g<vS.w*1.1-.05)discard;burn=smoothstep(.16,.0,g-vS.w*1.1+.05);}
        vec3 n=normalize(vN);if(!gl_FrontFacing)n=-n;
        float top=max(vC.r,max(vC.g,vC.b));vec3 c;
        if(min(vC.r,min(vC.g,vC.b))>.99&&top<1.01)c=vG.rgb*vG.rgb*2.6;
        else if(top>1.05)c=vC;
        else{
          c=vC*(.9+.4*noise(vP.xz*9.+vP.y*7.));c=mix(c,c*vG.rgb*1.6,vG.a);
          c=lamps(vW,n,c,.55);
          // Whoever stands right in the light keeps the colours.
          c/=1.+max(0.,max(c.r,max(c.g,c.b))-.3)*1.15;
          vec3 eye=normalize(cameraPosition-vW);float rim=pow(1.-max(dot(n,eye),0.),2.6);
          c+=rim*(ambient*1.6+ground(vW.xz).rgb*.16)*(.4+.6*max(n.y,0.));
        }
        c=mix(c,vec3(1.,.72,.55)*.9,vS.x*.45);
        c+=burn*vec3(3.,.9,.2);
        gl_FragColor=vec4(c,1.);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`}),most)
  mesh.frustumCulled = false
  scene.add(mesh)
  let n = 0
  return {
    mesh,
    begin(){ n = 0 },
    /** Somebody of this kind. `e` carries where it stands, how it moves and what just happened to it. */
    put(e){
      if(n>=most) return
      place.position.set(e.x,e.y||0,e.z); place.rotation.set(0,e.h,0); place.scale.setScalar(e.size||1); place.updateMatrix()
      mesh.setMatrixAt(n,place.matrix)
      a.set([e.phase||0,e.stride||0,e.hit||0,e.seed||0],n*4); b.set([e.hurt||0,e.fall||0,e.cast||0,e.gone||0],n*4); c.set(e.glint||[1,1,1,0],n*4)
      n++
    },
    done(){ mesh.count = n; mesh.instanceMatrix.needsUpdate = true; for(const k of ['moves','state','glint']) geometry.attributes[k].needsUpdate = true }
  }
}

const MOST = {hero:1,pilgrim:16,zombie:34,bug:44,imp:20,brute:8,fork:26,daemon:12}
export function createBeings(scene){
  const kinds = Object.fromEntries(Object.entries(SHAPES).map(([name,make])=>[name,crowd(scene,make(),MOST[name])]))
  const shadows = new T.InstancedMesh(new T.PlaneGeometry(2,2).rotateX(-pi/2),new T.ShaderMaterial({transparent:true,depthWrite:false,
    vertexShader:'varying vec2 vP;void main(){vP=position.xz;gl_Position=projectionMatrix*viewMatrix*instanceMatrix*vec4(position,1.);}',
    fragmentShader:'varying vec2 vP;void main(){gl_FragColor=vec4(0.,0.,0.,.62*smoothstep(1.,.15,length(vP)));}'}),180)
  shadows.frustumCulled = false; shadows.renderOrder = 1
  scene.add(shadows)
  const place = new T.Object3D()
  let n = 0
  return {
    begin(){ n = 0; for(const k of Object.values(kinds)) k.begin() },
    put(kind,e,wide=.5){
      kinds[kind].put(e)
      if(n<180&&(e.gone||0)<.5){ place.position.set(e.x,.025,e.z); place.scale.setScalar(wide*(e.size||1)*1.25); place.updateMatrix(); shadows.setMatrixAt(n++,place.matrix) }
    },
    done(){ for(const k of Object.values(kinds)) k.done(); shadows.count = n; shadows.instanceMatrix.needsUpdate = true }
  }
}
