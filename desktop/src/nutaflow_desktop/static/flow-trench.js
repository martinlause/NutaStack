// Setting of the Real Game Mode: a deep trench in the surface of the Monolith, with a battle in the sky above it.
// The trench follows the path of the game. Only the part around the player exists, in slices that are used again.
import * as T from './three.min.js'
import { WORLDS } from './flow-worlds.js'
import { shopBoards, bladeBoards, posterBoards } from './flow-signs.js'

const SLICE = 10, BEHIND = 6, AHEAD = 56, COUNT = BEHIND+AHEAD
const PARTS = 2             // pieces of a slice, so bends look round
const SUN = new T.Vector3(.60,.37,.42).normalize()
// Cross-section of a wall: how far a point lies outside the clear width, and its share of the depth
const PROFILE = [[0,0],[0,.28],[1.4,.3],[1.4,.52],[-.7,.54],[-.7,.64],[2.2,.67],[2.2,.97],[1.2,1],[60,1]]
const ON_WALL = 10, ON_FLOOR = 5, ON_RIM = 2
const BOXES = ON_WALL*2+ON_FLOOR+ON_RIM*2+1
const random = n => { const v = Math.sin(n*127.1)*43758.5453; return v-Math.floor(v) }
const smooth = v => { v = Math.max(0,Math.min(v,1)); return v*v*(3-2*v) }

export const NOISE = `
  float hash(vec2 p){p=fract(p*vec2(123.34,456.21));p+=dot(p,p+45.32);return fract(p.x*p.y);}
  float hash3(vec3 p){p=fract(p*.3183099+.1);p*=17.;return fract(p.x*p.y*p.z*(p.x+p.y+p.z));}
  float noise(vec3 x){
    vec3 i=floor(x),f=fract(x);f=f*f*(3.-2.*f);
    return mix(mix(mix(hash3(i),hash3(i+vec3(1,0,0)),f.x),mix(hash3(i+vec3(0,1,0)),hash3(i+vec3(1,1,0)),f.x),f.y),
      mix(mix(hash3(i+vec3(0,0,1)),hash3(i+vec3(1,0,1)),f.x),mix(hash3(i+vec3(0,1,1)),hash3(i+vec3(1,1,1)),f.x),f.y),f.z);
  }
  float clouds(vec3 p){return noise(p)*.55+noise(p*2.1)*.28+noise(p*4.3)*.17;}`

export function createTrench(kit){
  const {scene,lens,time,fog,track,metal,lamp,box,reduce,glow} = kit
  const {centre,bed,rim,wide,inside} = track
  const root = new T.Group()
  root.visible = false
  scene.add(root)
  const place = new T.Object3D(), spot = new T.Vector3()

  /* Panels, vents and windows on everything that belongs to the Monolith, drawn in the shader */

  const look = {
    ...fog,time,sunDir:{value:SUN},
    accent:{value:new T.Color('#3fe0cf')},second:{value:new T.Color('#ff9a3d')},alarm:{value:0},
    // What the world is made of: plates, rock with something lying on it, houses, or a frame that is still open
    albedo:{value:new T.Color()},albedo2:{value:new T.Color()},capCol:{value:new T.Color()},cap:{value:0},
    rock:{value:0},city:{value:0},works:{value:0},gloss:{value:1},craft:{value:new T.Vector4(0,-99,0,0)},craftCol:{value:new T.Color('#6ff0e0')},wires:{value:1},sunCol:{value:new T.Color()},ambient:{value:new T.Color()}
  }
  // Ships, the core and scaffolds are made of plates in every world.
  const hull = {...look,rock:{value:0},city:{value:0},works:{value:0},cap:{value:0},albedo:{value:new T.Color(.150,.166,.182)},albedo2:{value:new T.Color(.150,.166,.182)}}
  function panelMaterial(kind,uniforms=look){
    return new T.ShaderMaterial({
      uniforms,defines:{[kind]:1},
      vertexShader:`
        #if !defined(PLAIN)&&!defined(HAZARD)
        attribute vec4 rel;
        #endif
        #ifdef STRIP
        attribute float band; varying float vBand;
        #endif
        varying vec2 vP; varying vec3 vN,vW; varying vec4 vRel; varying float vDepth; varying float vSeed; varying float vS;
        void main(){
          #ifdef STRIP
            vec4 world=modelMatrix*vec4(position,1.);
            vP=uv; vN=normal; vRel=rel; vBand=band; vSeed=0.;
          #else
            mat4 m=modelMatrix;
            #ifdef USE_INSTANCING
              m=m*instanceMatrix;
            #endif
            vec4 world=m*vec4(position,1.);
            vec3 size=vec3(length(m[0].xyz),length(m[1].xyz),length(m[2].xyz));
            vec3 local=position*size, a=abs(normal);
            vP=a.x>.5?local.zy:a.y>.5?local.zx:local.xy;
            vN=normalize(mat3(m)*normal);
            vSeed=floor(fract(dot(m[3].xz,vec2(.137,.071)))*61.)+1.;
            #ifndef HAZARD
              vP+=vSeed*3.7;
            #endif
            #if defined(PLAIN)||defined(HAZARD)
              vRel=vec4(30.,8.,.6,0.);
            #else
              vRel=rel+vec4(-local.x,-local.y,0.,0.);
            #endif
          #endif
          vS=-world.z; vW=world.xyz;
          vec4 view=viewMatrix*world; vDepth=-view.z;
          gl_Position=projectionMatrix*view;
        }`,
      fragmentShader:`
        uniform float time, fogNear, fogFar, alarm; uniform vec3 fogColor, sunDir, accent, second, albedo, albedo2, capCol, sunCol, ambient; uniform float rock, city, works, wires, cap, gloss; uniform vec4 craft; uniform vec3 craftCol;
        varying vec2 vP; varying vec3 vN,vW; varying vec4 vRel; varying float vDepth; varying float vSeed; varying float vS;
        #ifdef STRIP
        varying float vBand;
        #endif
        ${NOISE}
        // What the wet floor sees: the wall on the other side with its conduit, its windows and boards, and the sky above
        vec3 mirrored(vec3 from,float u,float w,float h,float s,float soft){
          float way=from.x>0.?1.:-1., far=(w-way*u)/max(abs(from.x),.001), y=from.y*far/h, at=s-from.z*far;
          float blur=.02+soft*min(far*from.y/h,1.)*.10;
          vec3 c=mix(albedo*ambient*.55,ambient*.10,smoothstep(0.,1.,y));
          float run=fract((at-time*70.)/46.), pulse=smoothstep(.55,1.,run)+.16;
          c+=mix(accent,vec3(1.),.2)*pulse*2.*wires*step(.5,wires)*smoothstep(.075+blur,.02,abs(y-.59))*(.05/(.05+blur)+.2);
          // Windows melt into short columns of light.
          vec2 cell=vec2(floor(at/2.6),floor(y*9.)), f=fract(vec2(at/2.6,y*9.))-.5;
          float on=step(.80-city*.34,hash(cell+way*7.))*smoothstep(.5,.14,abs(f.x))*smoothstep(.5,.2,abs(f.y));
          vec3 tint=mix(vec3(1.,.8,.52),hash(cell+3.)>.5?accent:second,step(.45,hash(cell+9.)));
          c+=tint*on*(.55+.5*city)*step(y,.96);
          // Boards of the city planet: broad streaks in all colours of neon
          float slot=floor(at/10.), board=hash(vec2(slot,way*3.+5.));
          vec3 neon=board<.45?accent:board<.65?second:board<.8?vec3(1.,.55,.14):board<.9?vec3(.9,.9,1.):vec3(.25,1.,.55);
          c+=neon*city*step(.25,board)*smoothstep(.42,.1,abs(fract(at/10.)-.5))*smoothstep(.05,.14,y)*smoothstep(.62,.3,y)*1.5;
          c=mix(c,fogColor*1.25+accent*.05,smoothstep(.93,1.1+blur,y));
          return mix(c,fogColor,smoothstep(fogNear,fogFar,vDepth+far*.7));
        }
        void main(){
          // Interpolation leaves tiny errors that would turn into noise.
          vec2 p=vP; float seed=floor(vSeed+.5);
          float px=max(fwidth(p.x),fwidth(p.y));
          // Large plates, some of them cut into smaller ones
          vec2 g=vec2(7.,3.6), c=floor(p/g);
          float k=hash(c+seed);
          vec2 cut=k<.3?vec2(1.):k<.5?vec2(2.,1.):k<.7?vec2(1.,3.):k<.88?vec2(3.,2.):vec2(6.,1.);
          vec2 q=fract(p/g)*cut, id=c*7.+floor(q)+seed, e=fract(q);
          vec2 d=min(e,1.-e)*g/cut;
          float edge=min(d.x,d.y), away=smoothstep(.2,.9,px);
          vec3 n=vN;float raw=0.;
          #if defined(STRIP)
          if(works>.5&&vRel.w<.5){
            // Plates that nobody has mounted yet. Their frame and a brace are there already.
            float open_=.12+.62*smoothstep(.3,.7,noise(vec3(vS*.016,c.y*.21,3.)));
            if(hash(c*1.7+31.)<open_){
              vec2 f=fract(p/g);vec2 b=min(f,1.-f)*g;
              float brace=abs(f.x*g.x*.457-f.y*g.y*.889)/1.;
              float bar=min(min(b.x,b.y)-.22,min(brace,abs((1.-f.x)*g.x*.457-f.y*g.y*.889))-.13);
              if(bar>0.) discard;
              raw=1.;
            }
          }
          #endif
          float tone=mix(.42,1.3,hash(id+1.3));
          tone=mix(tone,.92,away*.6)*mix(mix(.28,1.,smoothstep(.015,.07+px,edge)),.88,away);
          tone*=1.+.18*(1.-away)*smoothstep(.16,.07,edge)*smoothstep(.05,.08,edge);
          vec3 glow=vec3(0.);
          float kind=hash(id+5.1);
          if(rock>.5){
            // Layers of stone or ice with cracks. The light finds every bump.
            float layer=noise(vW*vec3(.10,.46,.10)),fine=noise(vW*vec3(.7,1.5,.7)),grit=noise(vW*3.1)*(1.-away);
            tone=.38+.75*layer+.35*fine+.22*grit;
            tone*=.72+.28*smoothstep(0.,.05,abs(noise(vW*vec3(.16,.42,.16)+9.)-.5));
            vec3 w=vW*vec3(.62,1.3,.62),v=vW*2.7;
            n=normalize(vN+(vec3(noise(w),noise(w+7.),noise(w+13.))-.5)*.5+(vec3(noise(v),noise(v+7.),noise(v+13.))-.5)*.62*(1.-away));
          }else if(kind>.82&&city<.5){
            float s=abs(fract(p.y*2.4)-.5)*2.;
            tone*=mix(mix(.4,1.,smoothstep(.3,.6,s)),.7,smoothstep(.04,.16,px));
          }else if(city>.5&&abs(vN.y)<.5){
            // Floors with rooms behind the glass: back wall, side walls and a lamp under the ceiling
            vec2 size_=vec2(2.5,3.1), room=p/size_; vec2 cell=floor(room), f=fract(room); float who=hash(cell+seed*3.1);
            vec3 d3=normalize(vW-cameraPosition); float into=max(abs(dot(d3,vN)),.12);
            #ifdef STRIP
              float along=-d3.z;
            #else
              float along=abs(vN.x)>.5?d3.z:d3.x;
            #endif
            float pane=smoothstep(.07,.10,min(f.x,1.-f.x))*smoothstep(.16,.19,f.y)*smoothstep(.93,.90,f.y);
            vec2 deep=f+vec2(along,d3.y)/into*.62/size_*1.6;
            vec2 over=max(vec2(0.),abs(deep-.5)-.5); float wall_=step(.001,max(over.x,over.y));
            float shade=mix(1.,.45/(1.+max(over.x,over.y)*3.),wall_);
            vec2 h2=clamp(deep,0.,1.);
            float things=step(h2.y,.18+.34*hash(vec2(floor(h2.x*5.),who*40.)))*(1.-wall_);
            float lampe=smoothstep(.10,.03,abs(h2.y-.94))*(1.-wall_);
            float on=step(.70,who+.18*hash(vec2(cell.y,seed)))*(1.-raw);
            vec3 tint=who>.955?second:who>.91?accent:who>.74?vec3(1.,.66,.34):vec3(.95,.84,.66);
            vec3 inside_=tint*(shade*(.42+.3*h2.y)*(1.-.72*things)+lampe*1.1)*(.16+.62*hash(cell+17.));
            // From far away a window is one quiet patch of light.
            float far_=smoothstep(.12,.45,px);
            inside_=mix(inside_,tint*.17,far_);
            glow+=inside_*on*mix(pane,.6,far_);
            tone=mix(mix(.55,.95,step(f.y,.14)),.7,far_)*(1.-.6*pane);
            glow+=accent*smoothstep(.035+px,.01,abs(f.y-.03))*step(.8,hash(vec2(cell.y,4.)+seed))*(1.-far_)*.9;
          }else if(kind<.15&&city<.5){
            vec2 w=p*mix(vec2(1.5,1.9),vec2(1.1,1.25),city), f=abs(fract(w)-.5);
            float on=step(.5+city*(.2+.14*step(.6,vN.y)),hash(floor(w)+seed))*step(.2,edge);
            float shape=mix(smoothstep(.36,.3,f.x)*smoothstep(.26,.2,f.y),.26,smoothstep(.1,.36,px));
            on=mix(on,.5,smoothstep(.16,.45,px));
            vec3 tint=hash(id+9.)>.45?vec3(1.,.8,.52):city>.5&&hash(id+4.)>.5?second:accent;
            on*=1.-raw;
            glow+=tint*on*shape*(.75+.25*sin(time*2.+k*60.))*mix(1.,.8,city);
          }
          vec3 base=albedo*tone;
          // Bare steel wears red lead until the plates come.
          base=mix(base,vec3(.46,.155,.07)*(.6+.5*tone),raw);
          if(rock>.5){
            base=mix(albedo,albedo2,smoothstep(.35,.72,noise(vec3(vW.x*.02,vW.y*.33+noise(vW*.05)*3.,vW.z*.02))))*tone;
            base=mix(base,capCol*(.8+.3*noise(vW*1.4)),cap*smoothstep(.47,.57,vN.y+(n.y-vN.y)*.55+(noise(vW*.8)-.5)*.3));
          }
          #ifdef HAZARD
            float bar=smoothstep(.5-px,.5+px,abs(fract((p.x+p.y)*.42)-.5)*2.);
            base=vec3(.012); glow=mix(vec3(0.),vec3(1.,.42,.06)*1.25,bar);
          #endif
          float inner=clamp(vRel.w,0.,1.), high=clamp(vRel.z,0.,1.);
          #ifdef STRIP
            // Light conduits along the walls and the lane on the floor. Their pulses run ahead.
            float run=fract((vS-time*70.)/46.);
            float pulse=smoothstep(.55,1.,run)+.16;
            if(vBand>4.5&&vBand<5.5){
              float v=abs(vP.y-floor(vP.y/1000.)*1000.-500.);
              float line=smoothstep(.34+px,.2,v);
              glow+=mix(accent,vec3(1.),.25)*line*pulse*2.2*wires*step(.5,wires);
              base*=mix(1.,.55,step(.5,wires));
            }
            if(vBand<.5){
              float u=abs(vP.y);
              base*=mix(1.,mix(.35,1.,smoothstep(1.,1.3,u)),step(.5,wires));
              glow+=accent*smoothstep(.13+px,.04,abs(u-1.15))*(.35+pulse*.9)*wires;
              glow+=accent*smoothstep(.34+px,.2,u)*step(.62,fract(vS/9.))*pulse*1.4*max(wires,.45);
            }
            // Ring lights of the tunnel
            float ring=smoothstep(1.+px,.5,abs(fract(vS/18.)-.5)*18.);
            float wave=.35+.65*smoothstep(.6,1.,fract((vS-time*120.)/144.));
            glow+=mix(second,accent,step(.5,fract(vS/36.)))*ring*inner*wave*2.4;
            glow+=second*alarm*smoothstep(.2,.0,edge)*.5;
          #endif
          // The rim throws its shadow into the trench
          float jag=hash(vec2(floor(vS/3.),3.))*2.4+hash(vec2(floor(vS/13.),7.))*4.;
          float lit=smoothstep(-.3,.3,(sunDir.x>0.?vRel.x:30.-vRel.x)*sunDir.y/abs(sunDir.x)-jag-vRel.y)*(1.-inner);
          float sun=max(dot(n,sunDir),0.)*lit;
          vec3 light=sunCol*sun;
          light+=mix(ambient,accent,.06)*(.42+.58*max(n.y,0.)+.12*abs(n.z))*mix(.5,1.,high)*(1.-.45*inner);
          light+=accent*.09*(1.-high);
          // The jets of the glider shine on everything they pass.
          vec3 toCraft=craft.xyz-vW; float near2=dot(toCraft,toCraft);
          light+=craftCol*craft.w*(.25+.75*max(dot(n,toCraft)/sqrt(near2+.01),0.))*14./(near2+9.);
          vec3 color=base*light+glow*1.25;
          #ifdef STRIP
          if(vBand<.5&&gloss>0.){
            vec3 view=normalize(vW-cameraPosition), up=normalize(vec3(0.,1.,0.));
            // Plates lie a little askew and puddles are smooth, so the picture breaks at every joint.
            float puddle=smoothstep(.42,.62,noise(vec3(vW.x*.13,0.,vW.z*.09)));
            vec2 askew=(vec2(hash(id+2.),hash(id+6.))-.5)*.035*(1.-puddle*.8);
            if(city+rock>.5) askew+=(vec2(noise(vec3(vW.xz*1.9,time*1.4)),noise(vec3(vW.zx*1.9+9.,time*1.4)))-.5)*.016*(1.-away);
            vec3 back=reflect(view,normalize(vec3(askew.x,1.,askew.y))); back.y=abs(back.y)+.002;
            float facing=clamp(-view.y,0.,1.), fresnel=.07+.93*pow(1.-facing,4.);
            float clean=mix(.5,1.,puddle)*mix(.35,1.,smoothstep(.0,.09+px,edge))*(1.-rock*smoothstep(.3,.6,noise(vec3(vW.xz*.11,4.)+2.)));
            vec3 seen=mirrored(back,vP.y,vRel.x+vP.y,max(vRel.y,1.),vS,1.-puddle*.7)*(1.-inner);
            seen+=mix(second,accent,step(.5,fract(vS/36.)))*inner*.28*ring;
            color=color*(1.-fresnel*gloss*clean*.75)+seen*fresnel*gloss*clean*1.7;
            // The glider hangs upside down in the wet ground.
            vec3 low=vec3(craft.x,vW.y*2.-craft.y,craft.z), line=low-cameraPosition; float off=length(cross(view,line));
            color+=craftCol*craft.w*gloss*clean*exp(-off*off*.55)*.5*step(0.,dot(view,line));
          }
          #endif
          color=mix(color,fogColor,smoothstep(fogNear,fogFar,vDepth));
          gl_FragColor=vec4(color,1.);
          #include <tonemapping_fragment>
          #include <colorspace_fragment>
        }`
    })
  }
  const plain = panelMaterial('PLAIN'), hazard = panelMaterial('HAZARD'), steel = panelMaterial('PLAIN',hull), plates = panelMaterial('CRATE',hull)
  const armour = panelMaterial('PLAIN',{...hull,albedo:{value:new T.Color(.30,.33,.37)},albedo2:{value:new T.Color(.30,.33,.37)}})
  let world = WORLDS.monolith

  /* Walls, floor and roof */

  const QUADS = (PROFILE.length-1)*2+2, CORNERS = QUADS*PARTS*6
  const shell = new T.BufferGeometry()
  const data = {}
  for(const [name,size] of [['position',3],['normal',3],['uv',2],['band',1],['rel',4]]){
    data[name] = new T.BufferAttribute(new Float32Array(CORNERS*COUNT*size),size)
    shell.setAttribute(name,data[name])
  }
  const walls = new T.Mesh(shell,panelMaterial('STRIP'))
  walls.frustumCulled = false
  const unit = new T.BoxGeometry(1,1,1)
  const crate = unit.clone(), crateRel = new T.InstancedBufferAttribute(new Float32Array(BOXES*COUNT*4),4)
  crate.setAttribute('rel',crateRel)
  const crates = new T.InstancedMesh(crate,panelMaterial('CRATE'),BOXES*COUNT)
  crates.frustumCulled = false
  // The same boxes as rough blocks of stone or ice
  const boulder = new T.IcosahedronGeometry(.66,1)
  {
    const p = boulder.attributes.position.array, seen = new Map()
    for(let i=0;i<p.length;i+=3){
      const key = [p[i],p[i+1],p[i+2]].map(v=>Math.round(v*60)).join()
      if(!seen.has(key)) seen.set(key,.76+random(seen.size+.4)*.42)
      for(let k=0;k<3;k++) p[i+k] *= seen.get(key)
    }
    boulder.computeVertexNormals()
  }
  boulder.setAttribute('rel',crateRel)
  const pipes = new T.InstancedMesh(new T.CylinderGeometry(1,1,1,10,1,true).rotateX(Math.PI/2),metal('#59646a',.45,.6),COUNT*4)
  pipes.frustumCulled = false
  root.add(walls,crates,pipes)

  const a = new T.Vector3(), b = new T.Vector3(), normal = new T.Vector3()
  let corner = 0
  function vertex(p,n,s,v,band,r){
    data.position.setXYZ(corner,p[0],p[1],p[2])
    data.normal.setXYZ(corner,n.x,n.y,n.z)
    data.uv.setXY(corner,s,v)
    data.band.setX(corner,band)
    data.rel.setXYZW(corner++,...r)
  }
  // Four corners [point, s, v, rel], counter-clockwise seen from inside the trench
  function quad(band,p,q,r,o){
    a.set(q[0][0]-p[0][0],q[0][1]-p[0][1],q[0][2]-p[0][2])
    b.set(o[0][0]-p[0][0],o[0][1]-p[0][1],o[0][2]-p[0][2])
    if(a.lengthSq()<1e-6||b.lengthSq()<1e-6) b.set(r[0][0]-p[0][0]+1e-5,r[0][1]-p[0][1],r[0][2]-p[0][2])
    normal.crossVectors(a,b).normalize()
    for(const c of [p,q,r,p,r,o]) vertex(c[0],normal,c[1],c[2],band,c[3])
  }
  const cut = s => ({s,x:centre(s),y:bed(s),w:wide(s),h:rim(s)-bed(s),in:inside(s)})
  // Rock is not straight. It only ever steps back, so the clear width stays the same.
  const rough = (c,side,up) => !world.rock||up<.02||up>.9&&up<.99?0:
    Math.abs(Math.sin(c.s*.071+up*9+side*2)*.6+Math.sin(c.s*.187+up*17-side)*.4)*(1.5+up*7)*(1-c.in)
  function layShell(slice,slot){
    corner = slot*CORNERS
    let from = cut(slice*SLICE)
    for(let part=1;part<=PARTS;part++){
      const to = cut((slice+part/PARTS)*SLICE)
      const at = (c,side,out,up,v) => [
        [c.x+side*(c.w+out+rough(c,side,up)),c.y+up*c.h,-c.s],c.s,v,
        [c.w-side*(c.w+out),c.h*(1-up),up,c.in]
      ]
      // Floor, with the distance from the middle as second coordinate
      quad(0,at(from,-1,0,0,-from.w),at(from,1,0,0,from.w),at(to,1,0,0,to.w),at(to,-1,0,0,-to.w))
      for(const side of [-1,1]){
        let v = 0
        for(let n=0;n<PROFILE.length-1;n++){
          const [o0,u0] = PROFILE[n], [o1,u1] = PROFILE[n+1]
          const length = Math.hypot(o1-o0,(u1-u0)*24)
          // The conduit band counts from its middle.
          const v0 = n===4?500-length/2:v, v1 = v0+length
          const p = at(from,side,o0,u0,v0), q = at(to,side,o0,u0,v0), r = at(to,side,o1,u1,v1), o = at(from,side,o1,u1,v1)
          if(side<0) quad(n+1,p,q,r,o)
          else quad(n+1,p,o,r,q)
          v += length
        }
      }
      // The roof has no width outside the tunnel.
      const lid = c => c.in>.02?1:0, l0 = lid(from), l1 = lid(to)
      const top = (c,side,l) => at(c,side*l,1.2,.985,side*c.w)
      quad(10,top(from,1,l0),top(from,-1,l0),top(to,-1,l1),top(to,1,l1))
      from = to
    }
  }
  // Depth of the wall surface at a share of its height
  function face(up){
    const n = Math.max(1,PROFILE.findIndex(p=>p[1]>=up)), [o0,u0] = PROFILE[n-1], [o1,u1] = PROFILE[n]
    return o0+(o1-o0)*(up-u0)/Math.max(.001,u1-u0)
  }
  function layBoxes(slice,slot){
    let n = slot*BOXES
    const put = (s,u,y,w,h,l,yaw=null) => {
      const c = cut(s), turn = -Math.atan((centre(s+1)-centre(s-1))/2)
      place.position.set(c.x+u,c.y+y,-s)
      place.rotation.set(0,yaw??turn,0)
      place.scale.set(Math.max(w,.001),Math.max(h,.001),Math.max(l,.001))
      place.updateMatrix()
      crates.setMatrixAt(n,place.matrix)
      crateRel.setXYZW(n++,c.w-u,c.h-y,Math.max(0,Math.min(y/c.h,1)),c.in)
    }
    const s0 = slice*SLICE, stone = world.rock>0, none = () => put(s0+5,0,-40,.01,.01,.01)
    for(const side of [-1,1]) for(let i=0;i<ON_WALL;i++){
      const seed = slice*31+i*7+(side>0?3.7:0), r = k => random(seed+k)
      const s = s0+r(.1)*SLICE, w = wide(s), depth = rim(s)-bed(s)
      if(i===0){
        // Pillars give the walls a rhythm that shows the speed.
        const big = slice%3===0
        if(stone) big||r(.9)>.6?put(s0+5,side*(w+3.4+r(.2)*3),depth*(.2+r(.3)*.4),7,depth*(.7+r(.4)*.7),7+r(.5)*5,r(.6)*6):none()
        else put(s0+5,side*(w+.3),depth*.46,big?3.2:.01,depth*.92,big?2.4:.01)
      }else if(stone){
        // Blocks that lie at the foot of the wall or stick out of it
        const up = i<5?0:.1+r(.2)*.85, big = 1.6+r(.4)**2*5
        i>7?none():put(s,side*(w+(i<5?1.2:face(up)+2)+r(.3)*2),depth*up+(i<5?.4:0),big*1.3,big*(i<5?.8:1.1),big*(1+r(.5)),r(.6)*6)
      }else if(i<3){
        // Conduits run through from slice to slice.
        const up = i===1?.17:.86
        put(s0+5,side*(w+face(up)),depth*up,i===1?1.5:1.1,i===1?1:.7,SLICE+.6)
      }else{
        const up = .04+r(.2)*.9, d = .5+r(.3)*2, h = .5+r(.4)**2*4.4
        put(s,side*(w+face(up)+.6-d/2),depth*up,d+1.2,h,.9+r(.5)**2*6.5)
      }
    }
    for(let i=0;i<ON_FLOOR;i++){
      const r = k => random(slice*17+i*5+k), s = s0+r(.1)*SLICE, w = wide(s), h = .3+r(.6)**2*1.1
      const u = (i%2?1:-1)*(2.6+r(.2)*(w-4))
      if(!stone&&i>(world.city?0:2)){ none(); continue }
      stone?put(s,u*1.1,h*.2,1+r(.3)*3,h*1.1,1+r(.4)*3,r(.5)*6):put(s,u,h/2-.05,.8+r(.3)*3.4,h,1+r(.4)*5)
    }
    for(const side of [-1,1]) for(let i=0;i<ON_RIM;i++){
      const r = k => random(slice*13+i*3+(side>0?.7:0)+k), s = s0+r(.1)*SLICE, h = 1.5+r(.2)**3*15
      if(world.city){
        // Towers on both sides, up into the haze
        const tall = 26+r(.2)**2*120
        put(s,side*(wide(s)+(i?26+r(.3)*30:12+r(.3)*6)),rim(s)-bed(s)+tall/2-4,9+r(.4)*9,tall,8+r(.5)*8)
      }else if(stone){
        const tall = 5+r(.2)**2*34
        put(s,side*(wide(s)+12+r(.3)*34),rim(s)-bed(s)+tall*.2,9+r(.4)*12,tall,9+r(.5)*14,r(.6)*6)
      }else put(s,side*(wide(s)+4+r(.3)*22),rim(s)-bed(s)+h/2,2+r(.4)*4,h,2+r(.5)*5)
    }
    // Now and then a bridge crosses the trench above the rim.
    const bridge = slice%13===6&&inside(s0+5)<.02&&track.bridges(s0+5)
    put(s0+5,0,rim(s0+5)-bed(s0+5)+(bridge?stone?3.4:1.6:0),bridge?wide(s0+5)*2+(stone?22:9):.01,bridge?stone?8:1.9:.01,bridge?stone?11:4.6:.01)
    for(const [i,[up,r]] of [[.03,.55],[.09,.32]].entries()) for(const side of [-1,1]){
      const s = s0+5, k = slot*4+i*2+(side>0?1:0)
      const dx = centre(s0+SLICE)-centre(s0), dy = bed(s0+SLICE)-bed(s0)
      place.position.set((centre(s0)+centre(s0+SLICE))/2+side*(wide(s)-.9-i*.9),bed(s)+24*up,-s)
      place.rotation.set(Math.atan2(dy,SLICE),-Math.atan2(dx,SLICE),0)
      place.scale.set(r,r,Math.hypot(SLICE,dx,dy)+.1)
      place.updateMatrix()
      pipes.setMatrixAt(k,place.matrix)
    }
    place.rotation.set(0,0,0)
    place.scale.set(1,1,1)
  }
  const held = new Array(COUNT).fill(null)
  function lay(s){
    const first = Math.floor(s/SLICE)-BEHIND
    let changed = false
    for(let slice=first;slice<first+COUNT;slice++){
      const slot = ((slice%COUNT)+COUNT)%COUNT
      if(held[slot]===slice) continue
      held[slot] = slice
      layShell(slice,slot)
      layBoxes(slice,slot)
      changed = true
    }
    if(!changed) return
    hang(s)
    for(const name in data) data[name].needsUpdate = true
    crates.instanceMatrix.needsUpdate = crateRel.needsUpdate = pipes.instanceMatrix.needsUpdate = true
  }

  /* Sky: stars, a planet with a ring, a moon and thin clouds of gas */

  const heaven = new T.Mesh(new T.SphereGeometry(900,40,24),new T.ShaderMaterial({
    side:T.BackSide,depthWrite:false,
    uniforms:{time,sunDir:look.sunDir,accent:look.accent,fogColor:fog.fogColor,haze:{value:1},
      day:{value:0},dayTop:{value:new T.Color()},dayLow:{value:new T.Color()},planetA:{value:new T.Color()},planetB:{value:new T.Color()},
      planetAt:{value:new T.Vector3()},planetR:{value:.2},ringed:{value:1},suns:{value:0},skyline:{value:0},sunCol:look.sunCol},
    // At the greatest depth and drawn last, so only the open sky costs anything
    vertexShader:`varying vec3 vDir;void main(){vDir=position;gl_Position=(projectionMatrix*modelViewMatrix*vec4(position,1.)).xyww;}`,
    fragmentShader:`uniform float time, haze, day, planetR, ringed, suns, skyline; uniform vec3 sunDir, accent, fogColor, dayTop, dayLow, planetA, planetB, planetAt, sunCol; varying vec3 vDir;
      ${NOISE}
      vec3 stars(vec3 d,float scale,float limit){
        vec3 a=abs(d); vec2 uv; float side;
        if(a.z>=a.x&&a.z>=a.y){uv=d.xy/a.z;side=d.z>0.?1.:2.;}
        else if(a.x>=a.y){uv=d.zy/a.x;side=d.x>0.?3.:4.;}
        else{uv=d.xz/a.y;side=d.y>0.?5.:6.;}
        vec2 g=uv*scale, c=floor(g)+side*37.;
        float bright=hash(c);
        if(bright<limit) return vec3(0.);
        vec2 at=vec2(hash(c+1.7),hash(c+4.1))*.7+.15;
        float r=length(fract(g)-at), px=length(fwidth(g))*.7;
        // Where two faces of the cube meet, the size of a pixel is unknown.
        if(px>.6) return vec3(0.);
        float power=(bright-limit)/(1.-limit);
        float size=max(.03+.05*power*power,px*.8);
        return mix(vec3(.72,.84,1.),vec3(1.,.86,.68),hash(c+8.))*smoothstep(size,0.,r)*(.35+1.6*power*power)
          *(.8+.2*sin(time*(1.+hash(c+3.)*3.)+bright*90.));
      }
      void main(){
        vec3 d=normalize(vDir);
        float gas=clouds(d*2.6+3.), veil=clouds(d*4.6+gas*2.2)*.72+clouds(d*17.+gas*4.)*.28;
        float band=smoothstep(.75,0.,abs(dot(d,normalize(vec3(.35,.8,.25)))-.12));
        vec3 c=vec3(.006,.010,.016);
        c+=mix(vec3(.02,.10,.13),vec3(.17,.07,.035),smoothstep(.35,.7,gas))*band*pow(smoothstep(.36,.78,veil),1.5)*1.35;
        c+=stars(d,46.,.80)+stars(d,105.,.86)*.6;
        // Planet
        vec3 at=normalize(planetAt); float R=planetR;
        float b=dot(d,at), disc=b*b-(1.-R*R);
        vec3 tilt=normalize(vec3(.32,.88,.38));
        float hit=9.;
        if(b>0.&&disc>0.){
          hit=b-sqrt(disc);
          vec3 n=(d*hit-at)/R;
          float lat=dot(n,tilt), light=max(dot(n,sunDir)*1.1+.06,0.);
          float swirl=clouds(vec3(lat*9.,n.x*2.+time*.004,n.z*2.))*1.1+.25*sin(lat*26.);
          vec3 tone=mix(planetA,planetB,smoothstep(.25,.95,swirl));
          if(ringed<.5){
            // Land, sea of trees and white clouds
            float land=clouds(n*3.4+2.)*.6+clouds(n*9.)*.4;tone=mix(planetA*.7,planetB,smoothstep(.38,.7,land));
            tone=mix(tone,vec3(.82,.9,.92),smoothstep(.52,.72,clouds(vec3(n.x*4.,n.y*7.,n.z*4.)+swirl*.4+time*.004)));
          }
          float rim=pow(1.-clamp(dot(n,-d),0.,1.),2.6);
          c=tone*light*1.25+vec3(.25,.75,.85)*rim*(light*1.6+.05);
        }else c+=vec3(.2,.62,.72)*.16*exp(-max(0.,acos(clamp(b,-1.,1.))-asin(R))*26.);
        float slope=dot(d,tilt), far=dot(at,tilt)/slope;
        if(ringed>.5&&far>0.&&far<hit){
          vec3 q=d*far-at; float r=length(q)/R;
          if(r>1.32&&r<2.15){
            float lane=.35+.65*noise(vec3(r*26.,0.,0.));
            lane*=smoothstep(1.32,1.4,r)*smoothstep(2.15,2.02,r)*(1.-.8*smoothstep(.03,.0,abs(r-1.78)));
            float shade=1.-.85*step(dot(q,sunDir),0.)*step(length(q-sunDir*dot(q,sunDir)),R);
            c=mix(c,vec3(.72,.66,.55)*.62*shade,lane*.72);
          }
        }
        if(day>0.){
          // Under an atmosphere the stars fade, and planets are pale discs in the blue.
          float up=max(d.y,0.);
          vec3 blue=mix(dayLow,dayTop,pow(smoothstep(0.,.62,up),.62));
          float puff=clouds(vec3(d.xz/(up+.18)*1.5,time*.01));
          blue=mix(blue,mix(dayLow,vec3(1.),.35)*(.65+.35*day),smoothstep(.52,.85,puff)*.55*smoothstep(.02,.2,up)*(1.-skyline*.6));
          c=mix(c*(1.-day)*3.+blue*(b>0.&&disc>0.?1.:1.),blue+(b>0.&&disc>0.?c*.22:vec3(0.)),day);
          for(int i=0;i<2;i++){
            if(float(i)>=suns) break;
            vec3 to=normalize(i==0?vec3(.34,.30,-1.):vec3(.50,.235,-1.));float m=dot(d,to),size=i==0?.9990:.99955;
            c+=sunCol*(smoothstep(size-.0002,size+.0002,m)*3.+.34*pow(max(m,0.),i==0?90.:220.)+.10*pow(max(m,0.),9.));
          }
          if(skyline>.5){
            // A city without an end: rows of towers, one behind the other, with lights in them
            for(int k=0;k<3;k++){
              float az=atan(d.x,-d.z)*(26.+float(k)*17.)+float(k)*7.,id=floor(az),tall=.02+.21*pow(hash(vec2(id,float(k)+2.)),1.8)*(1.1-.28*float(k))+.03*float(2-k);
              if(d.y<tall&&abs(fract(az)-.5)<.36+.13*hash(vec2(id,9.))){
                vec2 q=vec2(fract(az)*9.,d.y*170.);
                float on=step(.7,hash(floor(q)+id))*smoothstep(.9,.4,abs(fract(q.y)-.5)*2.)*step(abs(fract(q.x)-.5),.32);
                c=mix(dayLow*(.62-.17*float(k)),dayTop,.35)+mix(vec3(1.,.72,.4),accent,step(.6,hash(vec2(id,4.))))*on*(.30+.24*float(k));
              }
            }
          }
        }
        // Moon
        vec3 low=normalize(vec3(.52,.40,-1.)); float M=day>.5?0.001:.045;
        float mb=dot(d,low), md=mb*mb-(1.-M*M);
        if(mb>0.&&md>0.){
          vec3 n=(d*(mb-sqrt(md))-low)/M;
          c=vec3(.62,.56,.5)*(.6+.5*noise(n*4.))*max(dot(n,sunDir),0.)*1.3+.004;
        }
        c=mix(c,fogColor,haze*smoothstep(mix(.13,.16,day),mix(-.05,-.02,day),d.y));
        gl_FragColor=vec4(c,1.);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`
  }))
  heaven.renderOrder = 10
  heaven.frustumCulled = false
  root.add(heaven)

  /* Traffic on the walls, searchlights, lightning and steam */

  const life = new T.Group()
  root.add(life)
  const PODS = 26
  const pods = new T.InstancedMesh(unit,metal('#8b979d',.4,.5),PODS), podLights = new T.InstancedMesh(unit,lamp('#ffd9a0',1.6),PODS)
  pods.frustumCulled = podLights.frustumCulled = false
  life.add(pods,podLights)
  function rail(s){
    for(let i=0;i<PODS;i++){
      const side = i%2?1:-1, span = 420, way = i%4<2?1:-1
      const at = s-40+(((random(i)*span+way*time.value*(20+random(i+.5)*30)-s)%span)+span)%span
      const w = wide(at), up = .6
      place.position.set(centre(at)+side*(w-1.5),bed(at)+(rim(at)-bed(at))*up,-at)
      place.rotation.set(0,-Math.atan((centre(at+1)-centre(at-1))/2),0)
      place.scale.set(1.3,1.25,4.4)
      place.updateMatrix()
      pods.setMatrixAt(i,place.matrix)
      place.position.x -= side*.62
      place.scale.set(.2,.3,3.4)
      place.updateMatrix()
      podLights.setMatrixAt(i,place.matrix)
    }
    place.rotation.set(0,0,0)
    pods.instanceMatrix.needsUpdate = podLights.instanceMatrix.needsUpdate = true
  }
  // At the edge of a triangle seen from the side, the values between its corners can run far beyond them.
  const beam = new T.CylinderGeometry(9,.7,150,20,1,true).translate(0,75,0)
  const beamMaterial = new T.ShaderMaterial({
    transparent:true,depthWrite:false,blending:T.AdditiveBlending,side:T.DoubleSide,
    vertexShader:`varying float vUp;varying vec3 vN;varying vec3 vView;void main(){vUp=uv.y;vec4 v=modelViewMatrix*vec4(position,1.);vView=normalize(v.xyz);vN=normalize(normalMatrix*normal);gl_Position=projectionMatrix*v;}`,
    fragmentShader:`varying float vUp;varying vec3 vN;varying vec3 vView;void main(){vec2 c=clamp(vec2(1.-vUp,abs(dot(vN,vView))),0.,1.);float a=pow(c.x,1.6)*pow(c.y,1.5)*.17;gl_FragColor=vec4(vec3(.62,.86,1.)*a,a);}`
  })
  const lights_ = new T.Group()
  life.add(lights_)
  const beams = Array.from({length:6},()=>{
    const mesh = new T.Mesh(beam,beamMaterial)
    lights_.add(mesh)
    return mesh
  })
  const ARC = 16
  const arcs = Array.from({length:4},(_,i)=>{
    const group = new T.Group(), shape = new T.BufferGeometry()
    shape.setAttribute('position',new T.BufferAttribute(new Float32Array(ARC*6),3))
    const line = new T.LineSegments(shape,new T.LineBasicMaterial({color:new T.Color('#9fe8ff').multiplyScalar(2.6)}))
    line.frustumCulled = false
    const posts = [-1,1].map(()=>{
      const post = new T.Group()
      box(post,steel,0,5,0,1.2,10,1.2)
      box(post,lamp('#9fe8ff',1.6),0,10.4,0,.7,.8,.7)
      group.add(post)
      return post
    })
    group.add(line)
    life.add(group)
    return {group,line,posts,shift:i*.9}
  })
  const steam = Array.from({length:18},(_,i)=>{
    const puff = new T.Sprite(new T.SpriteMaterial({map:glow,color:'#a9bcc4',transparent:true,depthWrite:false,opacity:0}))
    life.add(puff)
    return {puff,phase:random(i+.3),side:i%2?1:-1}
  })
  const cell = (s,every,k,shift=0) => (Math.floor((s-30-shift)/every)+k)*every+shift
  function bustle(s){
    beams.forEach((mesh,i)=>{
      const at = cell(s,95,i+1), side = Math.round(at/95)%2?1:-1
      mesh.position.set(centre(at)+side*(wide(at)+9),rim(at),-at)
      mesh.rotation.z = side*-.25+Math.sin(time.value*.5+at)*.38
      mesh.rotation.x = -.25+Math.cos(time.value*.37+at*2)*.3
      mesh.visible = inside(at)<.02
    })
    arcs.forEach(({group,line,posts,shift},i)=>{
      const at = cell(s,130,i,65), w = wide(at)+3, y = rim(at)
      group.visible = inside(at)<.02&&!world.rock
      posts[0].position.set(centre(at)-w,y,-at)
      posts[1].position.set(centre(at)+w,y,-at)
      const beat = (time.value*.55+shift+random(at))%1
      line.visible = beat<.24&&!reduce.matches
      if(!line.visible) return
      const points = line.geometry.attributes.position, tick = Math.floor(time.value*18)
      const at3 = k => {
        const q = k/ARC, r = n => (random(tick*3.1+k*1.7+n+i)-.5)*Math.sin(q*Math.PI)
        return [centre(at)-w+q*2*w,y+10.4+r(.2)*6+Math.sin(q*Math.PI)*2,-at+r(.6)*4]
      }
      for(let k=0;k<ARC;k++){
        points.setXYZ(k*2,...at3(k))
        points.setXYZ(k*2+1,...at3(k+1))
      }
      points.needsUpdate = true
    })
    steam.forEach(({puff,phase,side},i)=>{
      const at = cell(s,34,Math.floor(i/3)+1), age = (time.value*.42+phase)%1
      puff.position.set(centre(at)+side*(wide(at)-2-age*3),bed(at)+1+age*15,-at)
      puff.scale.setScalar(3+age*11)
      puff.material.opacity = .13*Math.sin(age*Math.PI)
    })
  }

  /* Boards: the walls of the city planet are full of them, elsewhere the Monolith advertises for itself */

  const boardSet = (map,across,down,most,mode) => {
    const shape = new T.PlaneGeometry(1,1), cell = new T.InstancedBufferAttribute(new Float32Array(most),1)
    shape.setAttribute('cell',cell)
    const mesh = new T.InstancedMesh(shape,new T.ShaderMaterial({
      side:T.DoubleSide,transparent:mode==='air',depthWrite:mode!=='air',...mode==='air'&&{blending:T.AdditiveBlending},
      uniforms:{...fog,time,map:{value:map}},
      vertexShader:`attribute float cell;varying vec2 vUv,vIn;varying float vDepth,vCell;
        void main(){vIn=uv;vCell=cell;vUv=vec2((uv.x*.992+.004+mod(cell,${across}.))/${across}.,1.-(floor(cell/${across}.)+.004+(1.-uv.y)*.992)/${down}.);
          vec4 v=viewMatrix*modelMatrix*instanceMatrix*vec4(position,1.);vDepth=-v.z;gl_Position=projectionMatrix*v;}`,
      fragmentShader:`uniform sampler2D map;uniform float time,fogNear,fogFar;uniform vec3 fogColor;varying vec2 vUv,vIn;varying float vDepth,vCell;
        void main(){vec2 at=vUv;if(!gl_FrontFacing) at.x=(floor(vUv.x*${across}.)*2.+1.)/${across}.-vUv.x;
          vec3 c=texture2D(map,at).rgb;c*=c*.45+.5;c*=1.-.40*smoothstep(.5,.95,dot(c,vec3(.3,.59,.11)));float far=smoothstep(fogNear,fogFar,vDepth);
          ${mode==='air'?`float lines=.55+.45*sin(vIn.y*420.-time*9.);float rim=smoothstep(0.,.06,min(min(vIn.x,1.-vIn.x),min(vIn.y,1.-vIn.y)));
          gl_FragColor=vec4(c*lines*rim*.62*(1.-far)*smoothstep(6.,26.,vDepth)*(.86+.14*sin(time*23.+vCell*9.)*step(.97,sin(time*.9+vCell*2.))),1.);`
          :`gl_FragColor=vec4(mix(c*1.45*(1.-.5*step(.985,sin(time*3.+vCell*17.))),fogColor,far*.85),1.);`}
          #include <tonemapping_fragment>
          #include <colorspace_fragment>
        }`
    }),most)
    mesh.frustumCulled = false
    root.add(mesh)
    return {mesh,cell,n:0}
  }
  const hung = {shops:boardSet(shopBoards(),2,8,70,'lit'),blades:boardSet(bladeBoards(),12,1,90,'lit'),posters:boardSet(posterBoards(),4,2,40,'lit'),ghosts:boardSet(posterBoards(),4,2,6,'air')}
  const CASES = 260, casing = new T.InstancedMesh(unit,metal('#171b21',.5,.5),CASES)
  casing.frustumCulled = false
  root.add(casing)
  function hang(s){
    const first = Math.floor(s/SLICE)-BEHIND
    let n = 0
    const put = (set,kind,s_,u,y,w,h,turn,deep) => {
      if(set.n>=set.cell.count) return
      const yaw = -Math.atan((centre(s_+1)-centre(s_-1))/2)
      place.position.set(centre(s_)+u,bed(s_)+y,-s_); place.rotation.set(0,yaw+turn,0); place.scale.set(w,h,1); place.updateMatrix()
      set.mesh.setMatrixAt(set.n,place.matrix); set.cell.array[set.n++] = kind
      if(n>=CASES) return
      // The box behind the glass
      place.translateZ(deep===1?-.66:-.16); place.scale.set(w+.18,h+.18,deep===1?1.26:.26); place.updateMatrix(); casing.setMatrixAt(n++,place.matrix)
    }
    for(const set of Object.values(hung)) set.n = 0
    const dense = world.city>0
    if(!world.rock) for(let slice=first;slice<first+COUNT-12;slice++) for(const side of [-1,1]){
      const r = k => random(slice*23.7+(side>0?5.1:0)+k), s_ = slice*SLICE+2+r(.1)*6, w = wide(s_), h = rim(s_)-bed(s_), into = side*-Math.PI/2
      if(inside(s_)>.02||!dense&&r(.9)>.2) continue
      const wall = up => side*(w+face(up)-2)
      if(dense){
        put(hung.shops,Math.floor(r(.2)*16),s_,wall(.2),h*.2,7.2,1.35,into,1)
        if(r(.3)>.25) put(hung.blades,Math.floor(r(.4)*12),s_+3.4,side*(w-1.3),h*(.3+r(.5)*.16),1.25,7.5,0)
        if(r(.6)>.55) put(hung.posters,Math.floor(r(.7)*8),s_+1,wall(.8),h*.8,6.4,6.4,into,1)
        if(r(.35)>.5) put(hung.shops,Math.floor(r(.25)*16),s_+4.5,wall(.44),h*.44,5.2,.98,into,1)
      }else put(hung.posters,[3,4,5,7][Math.floor(r(.7)*4)],s_,wall(.8),h*.8,5.4,5.4,into,1)
    }
    if(dense) for(let k=0;k<4;k++){ const at = cell(s,170,k+1,80); if(inside(at)<.02) put(hung.ghosts,Math.floor(random(at)*8),at,(random(at+.3)-.5)*18,rim(at)-bed(at)+13,20,20,0) }
    for(const set of Object.values(hung)){ set.mesh.count = set.n; set.mesh.instanceMatrix.needsUpdate = set.cell.needsUpdate = true }
    casing.count = n; casing.instanceMatrix.needsUpdate = true
    place.scale.set(1,1,1); place.rotation.set(0,0,0)
  }

  /* Battle above the trench */

  const war = new T.Group()
  root.add(war)
  // Flat fighters from a few triangles: paper planes against bugs
  function wedge(points){
    const shape = new T.BufferGeometry()
    shape.setAttribute('position',new T.BufferAttribute(new Float32Array(points.flat()),3))
    shape.computeVertexNormals()
    return shape
  }
  const nose = [0,0,-2.6], tail = [0,.9,1.5], keel = [0,-.35,1.3], left = [-2.1,0,1.7], right = [2.1,0,1.7]
  const dart = wedge([nose,left,tail,nose,tail,right,nose,keel,left,nose,right,keel,left,keel,tail,right,tail,keel])
  const PAIRS = 13
  const friends = new T.InstancedMesh(dart,metal('#dfe6e8',.5,.2),PAIRS)
  const foes = new T.InstancedMesh(new T.IcosahedronGeometry(1.5,0).scale(1.25,.7,1.1),metal('#b04bc0',.5,.2),PAIRS)
  const jets = new T.InstancedMesh(unit,lamp('#7ff5e2',2),PAIRS), eyes = new T.InstancedMesh(unit,lamp('#ff5a48',2),PAIRS)
  const SHOTS = 46
  const shots = new T.InstancedMesh(unit,new T.MeshBasicMaterial(),SHOTS)
  const green = new T.Color('#4ee08a').multiplyScalar(2.2), red = new T.Color('#ff4d3d').multiplyScalar(2.2)
  for(let i=0;i<SHOTS;i++) shots.setColorAt(i,i%3?green:red)
  for(const mesh of [friends,foes,jets,eyes,shots]){ mesh.frustumCulled = false; war.add(mesh) }
  const flashes = Array.from({length:6},()=>{
    const flash = new T.Sprite(new T.SpriteMaterial({map:glow,color:new T.Color('#ffc27a').multiplyScalar(2),transparent:true,depthWrite:false,blending:T.AdditiveBlending}))
    war.add(flash)
    return flash
  })
  const course = (i,q,s,out) => {
    const r = k => random(i*3.3+k), way = r(.1)>.5?1:-1
    const far = 90+r(.2)*250+Math.sin(q*6.3+r(.4)*6)*46
    return out.set(centre(s+far*.8)+way*(q-.5)*(190+r(.3)*170)+Math.sin(q*9)*14,
      rim(s+60)+16+r(.5)*70+Math.sin(q*6.3*(1+r(.6)))*17,-(s+far))
  }
  const ahead = new T.Vector3()
  function battle(s){
    for(let i=0;i<PAIRS;i++){
      const turn = 6+random(i+.8)*6, q = (time.value/turn+random(i+.9))%1
      for(const [mesh,light,delay] of i%2?[[friends,jets,0],[foes,eyes,.055]]:[[foes,eyes,0],[friends,jets,.055]]){
        const k = Math.max(0,q-delay)
        course(i,k,s,place.position)
        course(i,k+.012,s,ahead)
        place.scale.setScalar(1.5)
        place.up.set(Math.sin(k*9)*.6,1,0)
        place.lookAt(place.position.x*2-ahead.x,place.position.y*2-ahead.y,place.position.z*2-ahead.z)
        place.updateMatrix()
        mesh.setMatrixAt(i,place.matrix)
        place.scale.set(1.1,.5,.9)
        place.translateZ(mesh===friends?2.6:-1.9)
        place.updateMatrix()
        light.setMatrixAt(i,place.matrix)
      }
    }
    place.up.set(0,1,0)
    for(let i=0;i<SHOTS;i++){
      // Heavy guns beside the trench fire into the sky, both sides at each other.
      const beat = 1.1+random(i+.2)*1.7, n = Math.floor(time.value/beat+random(i)), q = (time.value/beat+random(i))%1
      const r = k => random(i*1.9+n*7.7+k), side = i%2?1:-1
      const far = 60+r(.1)*330, x = centre(s+far)+side*(40+r(.2)*90), y = rim(s+far)
      spot.set(-side*(.5+r(.3)*1.3),.45+r(.4)*.7,(r(.5)-.5)*1.2).normalize()
      place.position.set(x,y,-(s+far)).addScaledVector(spot,q*260)
      ahead.copy(place.position).add(spot)
      place.lookAt(ahead)
      place.scale.set(.34,.34,9)
      place.updateMatrix()
      shots.setMatrixAt(i,place.matrix)
    }
    flashes.forEach((flash,i)=>{
      const beat = 2.3+i*.63, n = Math.floor(time.value/beat), q = time.value/beat%1
      const far = 110+random(n+i*5)*240
      flash.position.set(centre(s+far)+(random(n*3+i)-.5)*240,rim(s+far)+22+random(n*5+i)*70,-(s+far))
      flash.scale.setScalar(q<.2?6+q*110:0)
      flash.material.opacity = Math.max(0,1-q*5)
    })
    place.rotation.set(0,0,0)
    for(const mesh of [friends,foes,jets,eyes,shots]) mesh.instanceMatrix.needsUpdate = true
  }

  // A freighter as long as a train station passes slowly over the trench.
  const freighter = new T.Group()
  {
    const parts = []
    const add = (x,y,z,w,h,l) => parts.push([x,y,z,w,h,l])
    add(0,0,0,40,9,210); add(0,-6,10,26,5,170); add(0,8,40,22,8,70); add(0,14,64,30,5,16); add(0,-1,-116,26,7,24); add(0,-1,-133,14,5,14)
    for(let i=0;i<46;i++){
      const r = k => random(i*2.3+k+400)
      // Containers on both flanks and below
      add((i%2?1:-1)*(12+r(.1)*9),i%3?6+r(.2)*3:-6-r(.2)*2,-90+r(.3)*180,4+r(.4)*8,3+r(.5)*4,6+r(.6)*20)
    }
    const shape = unit.clone(), rel = new Float32Array(parts.length*4)
    for(let i=0;i<parts.length;i++) rel.set([60,0,.7,0],i*4)
    shape.setAttribute('rel',new T.InstancedBufferAttribute(rel,4))
    const hull = new T.InstancedMesh(shape,plates,parts.length)
    parts.forEach(([x,y,z,w,h,l],i)=>{
      place.position.set(x,y,z)
      place.scale.set(w,h,l)
      place.updateMatrix()
      hull.setMatrixAt(i,place.matrix)
    })
    place.scale.set(1,1,1)
    hull.frustumCulled = false
    freighter.add(hull)
    for(const x of [-13,0,13]) box(freighter,lamp('#7fd8ff',2.4),x,0,105.6,8,5,.6)
    for(const x of [-9,9]) for(let z=-90;z<90;z+=20) box(freighter,lamp('#ffd9a0',1.7),x,-8.7,z,1,.3,5)
    freighter.scale.setScalar(.8)
    war.add(freighter)
  }
  let voyage = 13
  function sail(dt,s){
    voyage = (voyage+dt)%44
    const far = -150+voyage*24
    freighter.visible = voyage<30&&inside(s)<.5
    freighter.position.set(centre(s+Math.max(0,far*.5))+Math.sin(voyage*.12)*16-8,rim(s+Math.max(0,far))+27,-(s+far))
    freighter.rotation.set(0,.07,.03)
  }

  /* Colours change from one part of the level to the next */

  const mood = {name:'',accent:new T.Color(),second:new T.Color(),fog:new T.Color(),near:0,far:0}
  function zone(name,now){
    if(mood.name!==name||now){
      const [accent,second,haze,near,far] = world.zones[name]||world.zones.start
      mood.name = name
      mood.accent.set(accent); mood.second.set(second); mood.fog.set(haze)
      Object.assign(mood,{near,far})
    }
    if(now) blend(1)
  }
  function blend(q){
    look.accent.value.lerp(mood.accent,q)
    look.second.value.lerp(mood.second,q)
    fog.fogColor.value.lerp(mood.fog,q)
    fog.fogNear.value += (mood.near-fog.fogNear.value)*q
    fog.fogFar.value += (mood.far-fog.fogFar.value)*q
  }

  /* The Monolith from outside: one solid block that turns into a cluster of many nodes */

  const EDGE = 8, NODES = EDGE**3, NODE = 10
  const monolith = new T.Group()
  monolith.visible = false
  const nodes = (()=>{
    const shape = unit.clone(), rel = new Float32Array(NODES*4)
    for(let i=0;i<NODES;i++) rel.set([60,0,.8,0],i*4)
    shape.setAttribute('rel',new T.InstancedBufferAttribute(rel,4))
    return new T.InstancedMesh(shape,crates.material,NODES)
  })()
  const leds = new T.InstancedMesh(unit,lamp('#4ee08a',2.2),NODES)
  nodes.frustumCulled = leds.frustumCulled = false
  const groove = new T.Group()
  box(groove,lamp('#3fe0cf',2),0,4,NODE*EDGE/2+.05,NODE*EDGE+.2,.9,.4)
  box(groove,lamp('#3fe0cf',2),NODE*EDGE/2+.05,4,0,.4,.9,NODE*EDGE+.2)
  box(groove,lamp('#ff9a3d',2.4),12,4,NODE*EDGE/2+.3,3,3,.4)
  const blastRing = new T.Mesh(new T.RingGeometry(.86,1,90),new T.MeshBasicMaterial({color:new T.Color('#bff8ff').multiplyScalar(2),transparent:true,side:T.DoubleSide,depthWrite:false,blending:T.AdditiveBlending}))
  const blastLight = new T.Sprite(new T.SpriteMaterial({map:glow,color:new T.Color('#fff2d8').multiplyScalar(3),transparent:true,depthWrite:false,blending:T.AdditiveBlending}))
  blastRing.rotation.x = -1.2
  monolith.add(nodes,leds,groove,blastRing,blastLight)
  scene.add(monolith)
  /* What the parts become in the end: a cluster, a stack of disks, a key, a globe or a prism */

  const mix = (a,b,q) => a+(b-a)*q
  const shapeOf = (form,i,x,y,z) => {
    const q = (i+.5)/NODES, turn = i*2.39996
    if(form==='discs'){
      // Three disks above each other, each of them rings of nodes
      const k = i%3, n = Math.floor(i/3), all = Math.floor(NODES/3), r = 16+46*Math.sqrt((n+.5)/all)
      return spot.set(Math.cos(turn)*r,(k-1)*34+(n%2)*6.5,Math.sin(turn)*r)
    }
    if(form==='globe'){
      const up = 1-2*q, r = Math.sqrt(1-up*up)
      return spot.set(Math.cos(turn)*r*62,up*62,Math.sin(turn)*r*62)
    }
    if(form==='key'){
      if(i<250){ const a = i/250*Math.PI*2*5, ring = i%5; return spot.set(-56+Math.cos(a)*(20+ring*3.6),Math.sin(a)*(20+ring*3.6),(i%2-.5)*9) }
      if(i<430){ const n = i-250; return spot.set(-18+Math.floor(n/12)*7.2,(n%3-1)*6.6,(Math.floor(n/3)%4-1.5)*6.6) }
      const n = i-430
      return spot.set(56+(n%2?26:0)+(Math.floor(n/2)%2)*6.6,-13-Math.floor(n/16)*6.4,(Math.floor(n/4)%4-1.5)*6.6)
    }
    if(form==='prism'){
      // Four corners, the parts lie on the edges between them
      const top = [0,62,0], foot = [0,1,2].map(k=>[Math.cos(k*2.0944+.5)*66,-42,Math.sin(k*2.0944+.5)*66])
      const edges = [[top,foot[0]],[top,foot[1]],[top,foot[2]],[foot[0],foot[1]],[foot[1],foot[2]],[foot[2],foot[0]]]
      const [a,b] = edges[i%6], at = Math.floor(i/6)/Math.floor(NODES/6), wide_ = 4.6, r = k => (i*(k+3)%5-2)*wide_*.62
      return spot.set(mix(a[0],b[0],at)+r(1),mix(a[1],b[1],at)+r(2),mix(a[2],b[2],at)+r(4))
    }
    return spot.set(x*NODE*1.5,y*NODE*1.5,z*NODE*1.5)
  }
  /** t < 0: still in one piece. From 0 on it bursts and its parts line up as a cluster. */
  function burstMonolith(t){
    const fly = t<=0?0:1-Math.exp(-t*2.1), sort = smooth((t-1.5)/2.1)
    for(let i=0;i<NODES;i++){
      const x = i%EDGE-3.5, y = Math.floor(i/EDGE)%EDGE-3.5, z = Math.floor(i/EDGE/EDGE)-3.5, r = k => random(i*1.7+k)-.5
      const reach = 1+fly*(1.5+r(.1)*1.6)
      place.position.set((x*reach+r(.2)*fly*5)*NODE,(y*reach+r(.3)*fly*5)*NODE,(z*reach+r(.4)*fly*5)*NODE)
      place.position.lerp(shapeOf(world.form,i,x,y,z),sort)
      const wild = Math.max(0,t)*(1-sort)
      place.rotation.set(r(.5)*wild*3,r(.6)*wild*3,r(.7)*wild*3)
      // The second station is not finished. Its missing parts only turn up for the cluster.
      const there = !world.works||x+y*.8+z*.5+r(.9)*3<2.2?1:sort
      place.scale.setScalar(NODE*there*mix(1-.24*Math.min(1,fly*1.4),world.form==='cluster'?.76:.52,sort))
      place.updateMatrix()
      nodes.setMatrixAt(i,place.matrix)
      // The nodes report ready one after the other.
      const ready = t>3.1+(x+y*.6+7)*.09?1:0
      const big = place.scale.x
      place.translateZ(big*.515)
      place.scale.set(big*.66*ready,big*.1*ready,.3*ready)
      place.updateMatrix()
      leds.setMatrixAt(i,place.matrix)
    }
    place.rotation.set(0,0,0)
    place.scale.set(1,1,1)
    nodes.instanceMatrix.needsUpdate = leds.instanceMatrix.needsUpdate = true
    groove.visible = t<.12
    blastRing.visible = blastLight.visible = t>0&&t<1.7
    blastRing.scale.setScalar(20+Math.max(0,t)*190)
    blastRing.material.opacity = Math.max(0,1-t/1.6)
    blastLight.scale.setScalar(t>0?120+t*260:0)
    blastLight.material.opacity = Math.max(0,1-t/.9)
    monolith.rotation.y = -.55+Math.max(t,-8)*.05
    monolith.rotation.x = .16
  }

  /* What only some worlds have: weather, ribs of the unfinished station with sparks, machines on four legs */

  const FLAKES = 900
  const air = new T.Points(new T.BufferGeometry(),new T.ShaderMaterial({
    transparent:true,depthWrite:false,
    uniforms:{time,high:{value:800},tint:{value:new T.Color()},size:{value:.1},fall:{value:3},drift:{value:4},alpha:{value:1},thin:{value:0},glows:{value:0}},
    vertexShader:`uniform float time,high,size,fall,drift,thin,glows;varying float vA;
      void main(){
        vec3 p=position*vec3(60.,44.,90.);float own=fract(position.x*71.3);
        p+=vec3(drift*(.6+own),-fall*(.6+.8*own),0.)*time+vec3(sin(time*1.4+own*40.),cos(time*1.1+own*30.),0.)*(1.-thin)*.7;
        vec3 box=vec3(60.,44.,90.);p=mod(p-cameraPosition,box)-box*.5+cameraPosition;
        vec4 v=viewMatrix*vec4(p,1.);float d=max(-v.z,.5);
        vA=smoothstep(1.2,5.,d)*smoothstep(44.,30.,d)*mix(1.,.35+.65*step(.5,fract(own*9.+time*2.)),glows);
        gl_Position=projectionMatrix*v;gl_PointSize=clamp(size*(.6+own)*high/d,1.3,mix(18.,70.,thin));}`,
    fragmentShader:`uniform vec3 tint;uniform float alpha,thin;varying float vA;
      void main(){vec2 q=abs(gl_PointCoord-.5)*2.;float a=mix(smoothstep(1.,.2,length(q)),smoothstep(.09,.02,q.x)*(1.-q.y),thin);gl_FragColor=vec4(tint,a*vA*alpha);
        #include <colorspace_fragment>
      }`
  }))
  air.geometry.setAttribute('position',new T.BufferAttribute(new Float32Array(Array.from({length:FLAKES*3},(_,i)=>random(i+.17))),3))
  air.frustumCulled = false
  root.add(air)

  const yard = new T.Group(), RIBS = 9
  root.add(yard)
  const ribs = new T.InstancedMesh(new T.TorusGeometry(1,.022,5,26,Math.PI),steel,RIBS*2), props = new T.InstancedMesh(unit,steel,RIBS*6)
  ribs.frustumCulled = props.frustumCulled = false
  yard.add(ribs,props)
  const sparks = Array.from({length:7},()=>{
    const spark = new T.Sprite(new T.SpriteMaterial({map:glow,color:new T.Color('#a8dcff').multiplyScalar(2.6),transparent:true,depthWrite:false,blending:T.AdditiveBlending}))
    yard.add(spark)
    return spark
  })
  function build(s){
    for(let i=0;i<RIBS;i++){
      const at = cell(s,44,i+1), r = wide(at)+13, open_ = inside(at)<.02?1:0, y = rim(at)
      for(const k of [0,1]){
        place.position.set(centre(at),y-3,-at-k*7); place.scale.set(r*open_,r*.92*open_,r*open_); place.updateMatrix()
        ribs.setMatrixAt(i*2+k,place.matrix)
      }
      // Struts between the two arches
      for(let k=0;k<6;k++){
        const a = (k+.5)/6*Math.PI
        place.position.set(centre(at)+Math.cos(a)*r,y-3+Math.sin(a)*r*.92,-at-3.5); place.scale.set(.5*open_,.5*open_,7*open_); place.updateMatrix()
        props.setMatrixAt(i*6+k,place.matrix)
      }
    }
    place.scale.set(1,1,1)
    ribs.instanceMatrix.needsUpdate = props.instanceMatrix.needsUpdate = true
    sparks.forEach((spark,i)=>{
      const at = cell(s,44,i+1), a = .4+random(at+i)*2.3, r = wide(at)+12.6, beat = Math.sin(time.value*(31+i*3))*Math.sin(time.value*(7.3+i))
      spark.position.set(centre(at)+Math.cos(a)*r,rim(at)-3+Math.sin(a)*r*.92,-at+.8)
      spark.scale.setScalar(inside(at)<.02&&!reduce.matches&&Math.sin(time.value*.9+i*2)>-.2?3+Math.max(0,beat)*9:0)
    })
  }

  /** A carrier of backups on four legs, `tall` metres to its back. Returns the group and its legs. */
  function makeWalker(tall){
    const node = new T.Group(), k = tall/24, coat = armour, dark = metal('#3a434b',.6,.4), legs = []
    const add = (into,material,...at) => box(into,material,...at.map(v=>v*k))
    const body = new T.Group()
    node.add(body)
    add(body,coat,0,25,0,7.4,6.6,15); add(body,coat,0,28.6,.6,5.4,1.6,12); add(body,dark,0,21.4,0,6,1,13)
    for(const x of [-1,1]) for(let i=0;i<4;i++) add(body,dark,x*3.75,25.4,-5+i*3.4,.3,3.6,2.2)
    add(body,dark,0,24.6,9.4,2.4,2.4,4.4)
    const head = new T.Group()
    head.position.set(0,24.4*k,13.4*k)
    add(head,coat,0,0,0,4.6,4,5.4); add(head,dark,0,-.4,2.9,4,.9,.5); add(head,lamp('#ff4636',2.6),0,.5,2.76,3.4,.5,.2)
    for(const x of [-1,1]){ add(head,dark,x*1.2,-2.1,2.6,.5,.5,4.4); add(head,dark,x*2.6,-.4,.8,.7,1.5,3) }
    body.add(head)
    for(const z of [-5.2,5.2]) for(const x of [-1,1]){
      const leg = new T.Group(), shin = new T.Group()
      leg.position.set(x*4.3*k,22.5*k,z*k)
      add(leg,coat,0,-5,0,1.7,11,2.4); add(leg,dark,0,-10.8,0,2.3,2.3,2.8)
      shin.position.y = -10.8*k
      add(shin,coat,0,-5.2,0,1.5,9.6,2); add(shin,dark,0,-10.6,.2,3,1.5,3.6)
      leg.add(shin)
      node.add(leg)
      legs.push({leg,shin,phase:(z>0?0:Math.PI)+(x>0?0:Math.PI)})
    }
    return {node,body,head,legs,
      /** One picture of the walk at this phase */
      stride(phase){
        for(const {leg,shin,phase:own} of legs){ const a = Math.sin(phase+own); leg.rotation.x = a*.2; shin.rotation.x = -.12-Math.max(0,Math.cos(phase+own))*.32 }
        body.position.y = Math.abs(Math.cos(phase))*.5*k
        body.rotation.z = Math.sin(phase)*.018
        head.rotation.set(Math.sin(phase*.5)*.05,Math.sin(phase*.31)*.24,0)
      }}
  }
  const herd = Array.from({length:3},(_,i)=>{ const beast = makeWalker(30); root.add(beast.node); beast.node.visible = false; return {...beast,i} })
  function march(s){
    for(const beast of herd){
      // They walk towards the player beside the canyon.
      const every = 520, at = s+90+(((beast.i*173-time.value*5-s)%every)+every)%every, side = beast.i%2?1:-1
      beast.node.position.set(centre(at)+side*(wide(at)+30+beast.i*7),rim(at)-2,-at)
      beast.node.rotation.y = side*-.12
      beast.stride(time.value*1.5+beast.i)
    }
  }

  const day = heaven.material.uniforms, tuned = (target,[color,power]) => target.value.set(color).multiplyScalar(power)
  /** Changes what everything is made of. The path stays the same. */
  function settle(name){
    const next = WORLDS[name]
    if(next===world&&mood.name) return
    world = next
    tuned(look.albedo,world.albedo); tuned(look.albedo2,world.albedo2); tuned(look.sunCol,world.sun); tuned(look.ambient,world.ambient)
    look.capCol.value.set(world.cap[0]); look.cap.value = world.cap[1]
    for(const key of ['rock','city','works','wires']) look[key].value = world[key]
    look.gloss.value = world.gloss
    SUN.set(...world.from).normalize()
    const {sky} = world
    day.day.value = sky.day; day.dayTop.value.set(sky.top); day.dayLow.value.set(sky.low)
    day.planetA.value.set(sky.planet[0]); day.planetB.value.set(sky.planet[1]); day.planetAt.value.set(...sky.at); day.planetR.value = sky.size
    day.ringed.value = sky.ring; day.suns.value = sky.suns; day.skyline.value = sky.skyline
    crates.geometry = world.rock?boulder:crate
    if(world.air){
      const {kind,color,size,fall,drift,alpha} = world.air, u = air.material.uniforms
      u.tint.value.set(color).multiplyScalar(kind==='ember'?2.4:1); u.size.value = size; u.fall.value = fall; u.drift.value = drift; u.alpha.value = alpha
      u.thin.value = kind==='rain'?1:0; u.glows.value = kind==='ember'?1:0
    }
    mood.name = ''
    zone('start',true)
    held.fill(null)
    dress()
  }
  let outside = false
  function dress(){
    for(const part of [walls,crates,life]) part.visible = !outside
    pipes.visible = !outside&&!world.rock
    pods.visible = podLights.visible = world.traffic>0
    lights_.visible = !world.rock
    for(const {mesh} of Object.values(hung)) mesh.visible = !outside&&!world.rock
    casing.visible = !outside&&!world.rock
    war.visible = !outside&&(world.war>0||world.city>0)
    air.visible = !outside&&Boolean(world.air)
    yard.visible = !outside&&world.works>0
    for(const beast of herd) beast.node.visible = !outside&&world===WORLDS.ice
    monolith.visible = outside
    day.haze.value = outside?0:1
    // From space every sky is black.
    day.day.value = outside?0:world.sky.day
  }

  settle('monolith')

  return {
    plain,hazard,steel,burstMonolith,zone,SUN,settle,makeWalker,air,
    get world(){return world},
    /** Where the glider is and how bright its jets shine */
    shine(at,power){ look.craft.value.set(at.x,at.y,at.z,power) },
    // Whether the trench can be seen, and not the Monolith from outside
    get open(){return root.visible&&walls.visible},
    show(on){
      root.visible = on
      held.fill(null)
    },
    // The path has changed.
    relay(){ held.fill(null) },
    space(on){
      outside = on
      dress()
    },
    animate(dt,s){
      blend(1-Math.exp(-dt*1.6))
      heaven.position.copy(lens.position)
      if(!walls.visible) return
      lay(s)
      rail(s)
      bustle(s)
      battle(s)
      sail(dt,s)
      if(world.works) build(s)
      if(world===WORLDS.ice) march(s)
    },
    freighterNow(){ voyage = 4 }
  }
}
