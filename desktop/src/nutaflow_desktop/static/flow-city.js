// The city of the drive in NutaFlow 3D: an island at night with gothic towers, wet streets and a signal in the clouds.
// Everything is made in code. Streets lie on a regular grid, so lamps, lanes and collisions follow from a position alone.
import * as T from './three.min.js'

export const PITCH = 90          // distance between two streets
export const EDGE = 4*PITCH      // the outer streets
export const ROAD = 11           // half width of a street
export const WALL = PITCH/2-16   // half width of the built part of a block
export const SHORE = EDGE+15
export const DECK = 5.6, INNER = .8, RAMP = 32, CREST = 13   // the upper level of a firewall
export const RAIL = -PITCH       // the street below the elevated railway

const clamp = (v,lo,hi) => Math.max(lo,Math.min(v,hi))
const smooth = v => { v = clamp(v,0,1); return v*v*(3-2*v) }
const mono = '"Red Hat Mono",ui-monospace,Menlo,monospace'

/* Shaders. All of them share the lights of the city, which are computed from the position and need no light objects. */

export const lights = {
  time:{value:0},flash:{value:0},power:{value:0},wet:{value:1},
  carPos:{value:new T.Vector3()},carDir:{value:new T.Vector3(0,0,-1)},beam:{value:1},
  glow:{value:new T.Color()},siren:{value:new T.Vector4(0,-99,0,0)},sirenColor:{value:new T.Color()},
  moon:{value:new T.Vector3(-.5,.42,-.76).normalize()}
}
const NOISE = `
  float hash(vec2 p){p=fract(p*vec2(.1031,.1130));p+=dot(p,p.yx+33.33);return fract((p.x+p.y)*p.x*57.31);}
  float noise(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);
    return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),mix(hash(i+vec2(0,1)),hash(i+vec2(1,1)),f.x),f.y);}
  float fbm(vec2 p){float s=0.,a=.5;for(int i=0;i<4;i++){s+=a*noise(p);p=p*2.03+17.;a*=.5;}return s;}`
const LIGHTS = `${NOISE}
  uniform float time,flash,power,beam,wet; uniform vec3 carPos,carDir,glow,sirenColor,moon; uniform vec4 siren;
  const float PITCH=90.;
  vec2 street(vec3 w){return abs(mod(w.xz+45.,90.)-45.);}
  float island(vec3 w){return step(max(abs(w.x),abs(w.z)),376.);}
  float lantern(vec3 d,vec3 n){float r=dot(d,d);return (.35+.65*max(0.,(-d.y*n.y+abs(d.x)*(1.-abs(n.y)))/sqrt(r+.1)))/(1.+r*.028);}
  vec3 lamps(vec3 w,vec3 n){
    vec2 g=street(w),m=abs(mod(w.zx,45.)-22.5);
    float l=lantern(vec3(g.x-9.8,w.y-7.,m.x),n)+lantern(vec3(g.y-9.8,w.y-7.,m.y),n);
    return vec3(1.,.56,.23)*l*island(w);
  }
  vec3 carLights(vec3 w,vec3 n){
    vec3 d=w-carPos;float r=length(d);vec3 v=d/max(r,.01);
    float cone=smoothstep(.8,.985,dot(v,carDir));
    vec3 c=vec3(1.,.93,.8)*cone*beam*7./(1.+r*r*.012)*(.25+.75*max(0.,-dot(v,n)*4.));
    c+=glow*1.6/(1.+dot(d.xz,d.xz)*.35+d.y*d.y);
    vec3 s=w-siren.xyz;float q=dot(s,s);
    return c+sirenColor*siren.w*2.2/(1.+q*.009);
  }
  vec3 haze(vec3 c,vec3 w){
    float d=distance(w,cameraPosition),low=exp(-max(w.y,0.)/60.);
    float f=1.-exp(-pow(d*.0031,1.3)*(.3+.85*low));
    vec3 h=mix(vec3(.022,.036,.062),vec3(.092,.064,.048),low*.75)*(1.+flash*2.5);
    return mix(c,h,f);
  }`
const END = `
  #include <tonemapping_fragment>
  #include <colorspace_fragment>`

// Kinds of masonry: 0 plain stone, 1 gothic windows, 2 narrow bands of windows, 3 iron, 4 shops, 5 slate, 6 road of a deck
function facadeMaterial(){
  return new T.ShaderMaterial({
    uniforms:lights,
    vertexShader:`attribute vec2 style; varying vec3 vPos,vN,vNw,vWorld; flat varying vec3 vSize; flat varying vec2 vStyle;
      void main(){
        vec4 w=modelMatrix*instanceMatrix*vec4(position,1.);
        vSize=vec3(length(instanceMatrix[0].xyz),length(instanceMatrix[1].xyz),length(instanceMatrix[2].xyz));
        vPos=position*vSize;vN=normal;vNw=normalize(mat3(modelMatrix)*mat3(instanceMatrix)*(normal/(vSize*vSize)));
        vWorld=w.xyz;vStyle=style;gl_Position=projectionMatrix*viewMatrix*w;
      }`,
    fragmentShader:`${LIGHTS} varying vec3 vPos,vN,vNw,vWorld; flat varying vec3 vSize; flat varying vec2 vStyle;
      void main(){
        float kind=floor(vStyle.x+.5),seed=vStyle.y;
        vec3 n=normalize(vNw),face=floor(n+.5),light=vec3(0.);
        bool side=abs(vN.x)>.5;
        float span=side?vSize.z:vSize.x;
        vec2 p=vec2(side?vPos.z:vPos.x,vPos.y+vSize.y*.5);
        vec3 c=mix(vec3(.062,.068,.084),vec3(.105,.088,.074),hash(vec2(seed*91.,3.)))*(.6+.7*fbm(vWorld.xz*.35+vWorld.y*.4));
        float upright=step(abs(n.y),.5);
        if(kind==3.) c=vec3(.05,.055,.065);
        if(kind==5.) c=vec3(.045,.06,.075)*(.7+.6*step(.5,fract(p.y*1.4)));
        if(kind==6.){
          c=vec3(.05)*(.8+.4*noise(vWorld.xz*3.));
          if(upright>.5){float a=fract((side?vWorld.z+vWorld.x:vWorld.x)*.5+vWorld.y*.5);c=vec3(.07,.064,.062)*(.7+.3*step(.06,fract(vWorld.y*.8)));}
        }
        if(upright>.5&&kind!=3.&&kind<5.){
          // Courses of stone, and soot that the rain has washed down
          float close=smoothstep(60.,15.,distance(vWorld,cameraPosition)),row=floor(p.y/.9);
          vec2 q=vec2(p.x/2.1+.5*mod(row,2.),p.y/.9);
          c*=mix(1.,(.72+.5*hash(floor(q)+seed*50.))*(.6+.4*smoothstep(0.,.05,fract(q.y))*smoothstep(0.,.025,fract(q.x))),close);
          c*=.62+.5*noise(vec2(p.x*1.6+seed*40.,p.y*.12));
        }
        if(upright>.5&&(kind==1.||kind==2.||kind==4.)){
          bool shop=kind==4.&&p.y<5.;
          float wide=kind==2.?2.3:shop?5.4:3.4,high=kind==2.?3.6:shop?5.:7.4;
          float bays=max(1.,floor(span/wide)),u=(p.x/span+.5)*bays,v=kind==4.&&!shop?1.+(p.y-5.)/(vSize.y-5.):p.y/high;
          vec2 id=vec2(floor(u),floor(v))+floor(seed*997.)+(side?41.:0.)+dot(face,vec3(7.,0.,13.));
          float fx=abs(fract(u)-.5),fy=fract(v),blur=max(fwidth(u),fwidth(v));
          float open;
          if(kind==2.) open=smoothstep(.33,.31,fx)*smoothstep(.16,.2,fy)*smoothstep(.86,.82,fy);
          else{
            // A pointed arch
            float top=shop?.7:.58,tip=clamp((fy-top)/(shop?.2:.32),0.,1.);
            float half_=.3*(1.-pow(tip,1.7));
            open=smoothstep(half_+.015,half_-.015,fx)*smoothstep(.1,.12,fy)*step(fy,top+(shop?.2:.32));
            float frame=smoothstep(half_+.09,half_+.06,fx)*step(.06,fy)*step(fy,top+.37);
            c*=1.+.35*frame;
          }
          float bars=kind==2.?1.:smoothstep(.012,.03,fx)*smoothstep(.02,.035,abs(fy-.36))*smoothstep(.02,.035,abs(fy-.6));
          float chance=shop?.62:kind==2.?.24:.27;
          float who=hash(id),on=step(who,chance+power*.6)*step(.03,hash(id+floor(time*.12+who*9.)));
          float tone=hash(id+9.);
          vec3 lampC=tone<.7?vec3(1.,.55,.2):tone<.88?vec3(1.,.8,.52):vec3(.4,.8,.95);
          // A room behind the pane: a bright ceiling lamp, furniture in front of the light, now and then a curtain
          vec2 room=vec2(fract(u)*4.+hash(id)*30.,fy*5.);
          float things=smoothstep(.35,.6,noise(room*vec2(1.6,.9))+fy*.55-.12)*.75+.25;
          float curtain=mix(1.,.45+.3*step(.5,fract(fract(u)*17.)),step(.72,hash(id+2.))*smoothstep(.09,.13,fx));
          vec3 inside=lampC*(.3+.9*hash(id+5.))*(.3+1.1*exp(-4.*length(vec2(fx*1.4,fy-.62))))*things*curtain*(shop?1.9:1.45);
          vec3 glass=vec3(.012,.018,.03)+flash*.12;
          vec3 near=mix(c,mix(glass,vec3(0.),0.),open);
          c=mix(near,c*.6,smoothstep(.3,.8,blur));
          vec3 lit=inside*on*open*mix(.25,1.,bars);
          vec3 mean=lampC*.17*(chance+power*.6);
          light=mix(lit,mean*step(.35,hash(floor(id*.34))),smoothstep(.3,.8,blur));
        }
        vec3 sky=vec3(.16,.23,.38)*(.55+.45*n.y);
        vec3 l=sky+vec3(.42,.58,.95)*max(dot(n,moon),0.)*.9+flash*vec3(.75,.85,1.05)*(.4+.6*max(n.y,0.));
        l+=lamps(vWorld,n)*1.9;
        // The glow of the streets climbs the walls.
        l+=vec3(.55,.3,.15)*exp(-vWorld.y/16.)*.32*island(vWorld);
        l+=carLights(vWorld,n);
        c=c*l+light;
        gl_FragColor=vec4(haze(c,vWorld),1.);${END}
      }`
  })
}

function groundMaterial(mirror,matrix){
  return new T.ShaderMaterial({
    uniforms:{...lights,mirror:{value:mirror},mirrorMatrix:{value:matrix},mirrored:{value:1}},
    vertexShader:`uniform mat4 mirrorMatrix; varying vec3 vWorld; varying vec4 vMirror; varying vec3 vN;
      void main(){
        #ifdef USE_INSTANCING
          vec4 w=modelMatrix*instanceMatrix*vec4(position,1.);
        #else
          vec4 w=modelMatrix*vec4(position,1.);
        #endif
        vN=normal;vWorld=w.xyz;vMirror=mirrorMatrix*vec4(w.x,0.,w.z,1.);gl_Position=projectionMatrix*viewMatrix*w;
      }`,
    fragmentShader:`${LIGHTS} uniform sampler2D mirror; uniform float mirrored; varying vec3 vWorld,vN; varying vec4 vMirror;
      float band(float d,float w){float a=fwidth(d)+.01;return smoothstep(w+a,w-a,abs(d));}
      // Rings of rain drops
      vec2 drops(vec2 p){
        vec2 i=floor(p),f=fract(p)-.5;float t=fract(time*1.3+hash(i)*7.);
        f-=(vec2(hash(i+3.),hash(i+8.))-.5)*.5;float d=length(f);
        return f/max(d,.01)*sin((d-t*.45)*42.)*smoothstep(.07,0.,abs(d-t*.45))*(1.-t);
      }
      void main(){
        vec2 g=street(vWorld),w=vWorld.xz;
        float dist=distance(vWorld,cameraPosition);
        float land=step(max(abs(w.x),abs(w.y)),375.5);
        float road=step(min(g.x,g.y),11.)*land;
        float crossing=step(max(g.x,g.y),11.);
        float grain=noise(w*7.)*.5+noise(w*23.)*.5,patch_=fbm(w*.09);
        vec3 c=vec3(.034,.036,.041)*(.65+.7*grain)*(.8+.5*patch_);
        // Tyres have polished the lanes.
        if(road<.5){
          vec2 s=abs(fract(w/2.2)-.5);float seam=smoothstep(.485,.47,max(s.x,s.y));
          c=vec3(.085,.083,.085)*(.7+.35*hash(floor(w/2.2)))*mix(1.,.55+.45*seam,smoothstep(70.,20.,dist));
        }else if(crossing<.5){
          bool alongZ=g.x<11.;float off=alongZ?g.x:g.y,run=alongZ?w.y:w.x,far=alongZ?g.y:g.x;
          float worn=.55+.45*noise(w*2.3);
          float lines=band(off-.22,.075)*step(15.5,far);
          c=mix(c,vec3(.62,.36,.06),lines*worn*.8);
          float dash=band(off-5.6,.075)*step(.5,fract(run/9.))*step(16.,far);
          float zebra=step(11.8,far)*step(far,14.6)*step(.5,fract(off/1.25))*step(off,10.2);
          c=mix(c,vec3(.42),max(dash,max(zebra,band(off-10.6,.07)*step(15.,far)))*worn*.75);
        }
        // Manholes
        vec2 mh=abs(mod(w+vec2(11.,37.),90.)-45.);
        c=mix(c,vec3(.02),road*smoothstep(.56,.53,length(mh-vec2(8.,14.))));
        float pool=smoothstep(.5,.63,fbm(w*.13+4.)+.12*fbm(w*.9))*(road>.5?1.:.55);
        vec3 n=vec3(0.,1.,0.);
        vec2 wave=(vec2(noise(w*5.+3.),noise(w*5.+31.))-.5)*mix(.05,.008,pool);
        float close=smoothstep(45.,8.,dist);
        wave+=(drops(w*1.7)+drops(w*2.9+5.))*.035*close*(.35+pool);
        if(land<.5){
          c=vec3(.006,.012,.018);
          vec2 q=w*.09;wave=(vec2(fbm(q+time*.16),fbm(q*1.3-time*.13+9.))-.5)*.2+(vec2(noise(w*.7+time),noise(w*.8-time))-.5)*.05;pool=1.;
        }
        vec3 eye=normalize(cameraPosition-vWorld);
        float graze=pow(1.-max(eye.y,0.),4.);
        float shine=(mix(.13,.34,pool)+mix(.5,.62,pool)*graze)*wet;
        if(road<.5&&land>.5) shine*=.6;
        vec3 l=vec3(.16,.23,.38)+vec3(.42,.58,.95)*.35+flash*vec3(.6,.7,.9);
        l+=lamps(vWorld,n)*2.6+carLights(vWorld,n);
        c*=l*mix(1.,.45,pool);
        vec3 r=vec3(.02,.028,.045);
        if(mirrored>.5){
          vec2 uv=vMirror.xy/vMirror.w;
          float rough=mix(.05,.008,pool)*clamp(18./dist,.25,1.);
          r=vec3(0.);
          // Wet asphalt draws lights out towards the eye.
          for(int i=0;i<6;i++){
            float k=(float(i)-1.5+hash(gl_FragCoord.xy+float(i)))/5.;
            r+=min(texture2D(mirror,uv+wave*vec2(.6,1.)*clamp(14./dist,.12,1.)+vec2((hash(gl_FragCoord.yx+float(i)*3.)-.5)*rough*.35,k*rough*2.2)).rgb,vec3(6.));
          }
          r/=6.;
        }else r+=lamps(vWorld,n)*.35;
        // Highlights of the lanterns when there is no mirror, and a little on top of it otherwise
        c=mix(c,r,clamp(shine,0.,.95));
        gl_FragColor=vec4(haze(c,vWorld),1.);${END}
      }`
  })
}

function skyMaterial(){
  return new T.ShaderMaterial({
    side:T.BackSide,depthWrite:false,uniforms:lights,
    vertexShader:'varying vec3 vDir;void main(){vDir=position;vec4 p=projectionMatrix*viewMatrix*vec4(position+cameraPosition,1.);gl_Position=p.xyww;}',
    fragmentShader:`${LIGHTS} varying vec3 vDir;
      void main(){
        vec3 d=normalize(vDir);float up=max(d.y,0.);
        vec2 q=d.xz/(up+.16);
        float c=fbm(q*1.1+time*.012),c2=fbm(q*2.6-time*.02+c*1.6);
        float cloud=smoothstep(.28,.78,c*.65+c2*.5);
        vec3 night=mix(vec3(.075,.06,.055),vec3(.012,.02,.04),smoothstep(0.,.42,up));
        float m=dot(d,moon);
        vec3 col=night+vec3(.10,.085,.08)*cloud*(1.-smoothstep(0.,.7,up))+vec3(.03,.045,.075)*cloud;
        // The moon behind the clouds
        float disc=smoothstep(.9965,.9969,m);
        float craters=.72+.4*fbm(d.xy*60.);
        col+=vec3(.25,.33,.46)*pow(max(m,0.),90.)*(.4+1.1*cloud)+vec3(.12,.17,.26)*pow(max(m,0.),12.)*.55;
        col+=disc*vec3(1.05,1.08,1.)*craters*(1.-.75*cloud);
        float bolt=pow(fbm(q*2.+7.),2.)*3.;
        col+=flash*vec3(.45,.55,.85)*(.25+bolt*cloud);
        gl_FragColor=vec4(col,1.);${END}
      }`
  })
}

/* Building blocks */

export function seeded(seed){
  return () => { seed = seed+0x6D2B79F5|0; let t = Math.imul(seed^seed>>>15,1|seed); t = t+Math.imul(t^t>>>7,61|t)^t; return ((t^t>>>14)>>>0)/4294967296 }
}
/** Joins shapes to one, so many parts cost one draw call. Parts are [geometry, colour, x, y, z, turnX, turnY, turnZ]. */
export function join(parts){
  const position = [], normal = [], color = [], m = new T.Object3D(), tint = new T.Color()
  for(const [shape,paint,x=0,y=0,z=0,rx=0,ry=0,rz=0] of parts){
    const g = shape.index?shape.toNonIndexed():shape.clone()
    m.position.set(x,y,z); m.rotation.set(rx,ry,rz); m.updateMatrix()
    g.applyMatrix4(m.matrix)
    position.push(...g.attributes.position.array)
    normal.push(...g.attributes.normal.array)
    tint.set(paint?.color??paint??'#fff')
    const power = paint?.power??1
    for(let i=0;i<g.attributes.position.count;i++) color.push(tint.r*power,tint.g*power,tint.b*power)
    g.dispose()
  }
  const out = new T.BufferGeometry()
  out.setAttribute('position',new T.BufferAttribute(new Float32Array(position),3))
  out.setAttribute('normal',new T.BufferAttribute(new Float32Array(normal),3))
  out.setAttribute('color',new T.BufferAttribute(new Float32Array(color),3))
  return out
}
export const cuboid = (w,h,d) => new T.BoxGeometry(w,h,d)

export function createCity(scene){
  const rand = seeded(443)
  const pick = list => list[Math.floor(rand()*list.length)]
  const facade = facadeMaterial()
  const unit = new T.BoxGeometry(1,1,1)
  const pyramid = new T.ConeGeometry(Math.SQRT1_2,1,4,1).rotateY(Math.PI/4)
  const place = new T.Object3D()
  /** Masonry as one mesh. Each piece is [x, y of the foot, z, width, height, depth, kind, seed]. */
  function masonry(list,shape=unit){
    const geometry = shape.clone(), style = new Float32Array(list.length*2)
    const mesh = new T.InstancedMesh(geometry,facade,list.length)
    list.forEach(([x,y,z,w,h,d,kind=0,seed=.5],i)=>{
      place.position.set(x,y+h/2,z); place.rotation.set(0,0,0); place.scale.set(w,h,d); place.updateMatrix()
      mesh.setMatrixAt(i,place.matrix)
      style[i*2] = kind; style[i*2+1] = seed
    })
    geometry.setAttribute('style',new T.InstancedBufferAttribute(style,2))
    mesh.frustumCulled = false
    return mesh
  }
  function instances(shape,material,list){
    const mesh = new T.InstancedMesh(shape,material,list.length)
    list.forEach(([x,y,z,turn=0,scale=1],i)=>{
      place.position.set(x,y,z); place.rotation.set(0,turn,0); place.scale.setScalar(scale); place.updateMatrix()
      mesh.setMatrixAt(i,place.matrix)
    })
    mesh.frustumCulled = false
    return mesh
  }

  /* Towers */

  const boxes = [], roofs = [], beacons = [], beasts = [], solids = [], roofOf = new Map()
  function tower(x,z,w,d,h,open=true){
    const seed = rand(), style = rand()<.62?1:2, foot = 9+rand()*4
    boxes.push([x,0,z,w,foot,d,4,seed],[x,foot,z,w+1.3,.8,d+1.3,0,seed],[x,foot+.8,z,w+.5,.5,d+.5,0,seed])
    const tiers = h>95?[.52,.3,.18]:h>55?[.62,.38]:[1]
    let y = foot+1.3, tw = w-2.4, td = d-2.4
    tiers.forEach((share,k)=>{
      const th = Math.max(7.4,(h-foot)*share)
      boxes.push([x,y,z,tw,th,td,style,seed+k*.13],[x,y+th,z,tw+.9,.9,td+.9,0,seed])
      // Buttresses run up the walls and end in pinnacles.
      const step = 6.8, across = Math.max(1,Math.round(tw/step)), deep = Math.max(1,Math.round(td/step))
      const post = (px,pz,size,over) => {
        boxes.push([px,y-(k?0:.6),pz,size,th+over,size,0,seed])
        if(size>1||k===0&&style===1) roofs.push([px,y+th+over-(k?0:.6),pz,size*1.25,size*3.2,size*1.25,5,seed])
      }
      for(const sx of [-1,1]) for(const sz of [-1,1]) post(x+sx*tw/2,z+sz*td/2,1.7,2.4)
      if(k<2){
        for(let i=1;i<across;i++) for(const s of [-1,1]) post(x-tw/2+i*tw/across,z+s*(td/2+.1),.8,style===1?1.6:.3)
        for(let i=1;i<deep;i++) for(const s of [-1,1]) post(x+s*(tw/2+.1),z-td/2+i*td/deep,.8,style===1?1.6:.3)
      }
      y += th+.9
      if(k<tiers.length-1){ tw *= .76; td *= .76 }
    })
    const least = Math.min(tw,td), crown = rand()
    if(crown<.42){
      const spire = least*(1.1+rand()*1.3)
      roofs.push([x,y,z,tw*.86,spire,td*.86,5,seed])
      boxes.push([x,y+spire*.86,z,.35,least*.6,.35,3,seed])
      beacons.push([x,y+spire*.86+least*.6,z])
    }else if(crown<.7){
      for(let i=0;i<3;i++){ tw *= .74; td *= .74; boxes.push([x,y,z,tw,3.4,td,0,seed]); y += 3.4 }
      roofs.push([x,y,z,tw,tw*1.6,td,5,seed])
    }else{
      boxes.push([x+tw*.2,y,z-td*.1,tw*.3,4.5,td*.34,0,seed],[x-tw*.24,y+2,z+td*.2,3.4,4,3.4,3,seed])
      roofs.push([x-tw*.24,y+6,z+td*.2,3.8,1.8,3.8,5,seed])
      if(h>60){ boxes.push([x+tw*.1,y,z+td*.25,.3,17,.3,3,seed]); beacons.push([x+tw*.1,y+17,z+td*.25]) }
    }
    if(open) for(const sx of [-1,1]) for(const sz of [-1,1]) if(rand()<.7)
      beasts.push([x+sx*(w/2+.3),foot+1.2,z+sz*(d/2+.3),Math.atan2(-sx,-sz),1.15])
    return y
  }
  const blocks = 2*EDGE/PITCH, plazas = new Set(['1,5','6,1'])
  for(let i=0;i<blocks;i++) for(let j=0;j<blocks;j++){
    const x = (i+.5)*PITCH-EDGE, z = (j+.5)*PITCH-EDGE, key = [i,j].join()
    if(plazas.has(key)){
      // A square with a column. Cars may cross it.
      boxes.push([x,0,z,11,1.1,11,0,.3],[x,1.1,z,8,1.1,8,0,.3],[x,2.2,z,3.6,17,3.6,0,.6],[x,19.2,z,5.4,1.2,5.4,0,.6])
      beasts.push([x,21.2,z,.7,3.4])
      solids.push([x-5.5,z-5.5,x+5.5,z+5.5,19])
      continue
    }
    solids.push([x-WALL,z-WALL,x+WALL,z+WALL,99])
    const middle = 1-Math.hypot(x,z)/520, size = 2*WALL
    const high = () => 30+rand()*42+middle*(20+rand()*85)
    if(i===3&&j===3){
      // The tallest tower, in the middle of the island
      const top = tower(x,z,size,size,235,true)
      for(const sx of [-1,1]) for(const sz of [-1,1]) tower(x+sx*21,z+sz*21,14,14,64,false)
      roofOf.set(key,top)
      continue
    }
    const plan = rand(), half = size/2-1
    if(plan<.4) for(const sx of [-1,1]) for(const sz of [-1,1]) tower(x+sx*(half/2+1),z+sz*(half/2+1),half,half,high())
    else if(plan<.62) for(const s of [-1,1]) tower(x+s*(half/2+1),z,half,size,high())
    else if(plan<.84) for(const s of [-1,1]) tower(x,z+s*(half/2+1),size,half,high())
    else tower(x,z,size,size,high()+18)
    // Walls close the gaps between the houses.
    boxes.push([x,0,z,size-2,7,.8,0,.2],[x,0,z,.8,7,size-2,0,.2])
  }
  // The other bank, only a skyline
  for(let i=0;i<230;i++){
    const angle = i/230*Math.PI*2+rand()*.02, far = 640+rand()*330
    const h = 30+rand()*70+(rand()<.16?90:0), w = 24+rand()*30
    boxes.push([Math.cos(angle)*far,-1,Math.sin(angle)*far,w,h,w,rand()<.5?1:2,rand()])
    if(rand()<.5) roofs.push([Math.cos(angle)*far,h-1,Math.sin(angle)*far,w*.8,w*(.6+rand()),w*.8,5,rand()])
  }
  // The quay
  for(const s of [-1,1]){
    boxes.push([s*(SHORE+.6),0,0,1,1.15,2*SHORE+2,0,.4],[0,0,s*(SHORE+.6),2*SHORE+2,1.15,1,0,.4])
    for(let a=-SHORE;a<=SHORE;a+=15){
      boxes.push([s*(SHORE+.6),0,a,1.5,1.9,1.5,0,.4],[a,0,s*(SHORE+.6),1.5,1.9,1.5,0,.4])
      roofs.push([s*(SHORE+.6),1.9,a,1.6,1,1.6,5,.4],[a,1.9,s*(SHORE+.6),1.6,1,1.6,5,.4])
    }
  }
  // The elevated railway
  for(let x=-EDGE;x<=EDGE;x+=15){
    if(Math.abs(((x+45)%90+90)%90-45)<12) continue
    for(const s of [-1,1]) boxes.push([x,0,RAIL+s*9.9,.8,9,.8,3,.1])
    boxes.push([x,8.6,RAIL,.7,1,21,3,.1])
  }
  for(const s of [-1,1]) boxes.push([0,9.6,RAIL+s*3.4,2*EDGE+30,1.1,.5,3,.1],[0,9.6,RAIL+s*1,2*EDGE+30,.5,.3,3,.1],[0,10.7,RAIL+s*3.7,2*EDGE+30,.9,.12,3,.1])
  boxes.push([0,9.5,RAIL,2*EDGE+30,.2,6.6,3,.1])
  scene.add(masonry(boxes),masonry(roofs,pyramid))

  /* Lanterns, beasts on the ledges, signs */

  const iron = new T.MeshStandardMaterial({vertexColors:true,roughness:.5,metalness:.6})
  const lit = new T.MeshBasicMaterial({vertexColors:true})
  const posts = []
  for(let i=-EDGE;i<=EDGE;i+=PITCH) for(let a=-EDGE+22.5;a<EDGE;a+=45) for(const s of [-1,1]){
    if(Math.abs(i+s*12.4)<=SHORE) posts.push([i+s*12.4,0,a,s>0?0:Math.PI],[a,0,i+s*12.4,s>0?-Math.PI/2:Math.PI/2])
  }
  const lampPost = join([
    [new T.CylinderGeometry(.32,.42,.7,8),'#1b1f24',0,.35],[new T.CylinderGeometry(.09,.15,6.6,8),'#1b1f24',0,3.9],
    [cuboid(2.4,.1,.1),'#1b1f24',-1.25,7.15],[new T.TorusGeometry(.55,.05,5,12,Math.PI/2),'#1b1f24',-.62,6.55],
    [new T.ConeGeometry(.42,.6,6),'#1b1f24',-2.5,7.45],[new T.ConeGeometry(.12,.7,4),'#1b1f24',0,7.5]
  ])
  const lampHead = join([[new T.CylinderGeometry(.3,.19,.62,6),{color:'#ffb055',power:5},-2.5,6.85]])
  const lampPosts = instances(lampPost,iron,posts), lampHeads = instances(lampHead,lit,posts)
  // A winged beast that looks down into the street
  const beast = join([
    [new T.SphereGeometry(.5,8,6),'#23272e',0,.55,-.1],[new T.SphereGeometry(.3,8,6),'#23272e',0,.95,-.75],
    [new T.ConeGeometry(.09,.4,4),'#23272e',-.16,1.3,-.7],[new T.ConeGeometry(.09,.4,4),'#23272e',.16,1.3,-.7],
    [new T.ConeGeometry(.42,1.7,3),'#1d2127',-.7,1.15,.25,.35,0,.75],[new T.ConeGeometry(.42,1.7,3),'#1d2127',.7,1.15,.25,.35,0,-.75],
    [cuboid(.22,.7,.3),'#23272e',-.28,.25,-.55],[cuboid(.22,.7,.3),'#23272e',.28,.25,-.55]
  ])
  const beacon = instances(new T.SphereGeometry(.45,8,6),new T.MeshBasicMaterial({color:new T.Color('#ff2b1c').multiplyScalar(3)}),beacons)
  scene.add(lampPosts,lampHeads,instances(beast,iron,beasts),beacon)

  const NAMES = ['HOTEL PING','CAFÉ CACHE','TTL PFANDHAUS','404 MOTEL','DNS DINER','ROOT BAR','PROXY CLUB','RAID & SÖHNE'], TALL = ['HOTEL','KABEL','RADIO','PORT 80','KINO','LAN BAR','OPER','SWITCH']
  const TONES = ['#ff5a3c','#39d8ff','#ffb03a','#ff4f9a','#6affc0','#ffd76a','#b18cff','#ff7a3a']
  function atlas(names,tall){
    const canvas = document.createElement('canvas'), g = canvas.getContext('2d')
    canvas.width = canvas.height = 1024
    g.textAlign = 'center'; g.textBaseline = 'middle'
    names.forEach((name,i)=>{
      g.save()
      if(tall) g.translate(i*128+64,512)
      else g.translate(512,i*128+64)
      g.fillStyle = '#0c0e13'
      if(tall) g.fillRect(-60,-508,120,1016)
      else g.fillRect(-508,-60,1016,120)
      g.strokeStyle = g.fillStyle = g.shadowColor = TONES[(i+(tall?3:0))%8]
      g.lineWidth = 6; g.shadowBlur = 18
      if(tall) g.strokeRect(-50,-498,100,996)
      else g.strokeRect(-498,-50,996,100)
      g.font = `700 ${tall?96:84}px ${mono}`
      if(tall) [...name].forEach((letter,k,all)=>g.fillText(letter,0,(k-(all.length-1)/2)*Math.min(150,930/all.length)))
      else g.fillText(name,0,6,960)
      g.restore()
    })
    const map = new T.CanvasTexture(canvas)
    map.colorSpace = T.SRGBColorSpace
    map.anisotropy = 4
    return map
  }
  function signs(names,tall,list){
    const shape = new T.PlaneGeometry(1,1), cell = new Float32Array(list.length*2)
    const mesh = new T.InstancedMesh(shape,new T.ShaderMaterial({
      uniforms:{...lights,map:{value:atlas(names,tall)}},
      vertexShader:`attribute vec2 cell;varying vec2 vUv;varying float vSeed;varying vec3 vWorld;
        void main(){vUv=${tall?'vec2((uv.x+cell.x)/8.,uv.y)':'vec2(uv.x,1.-(cell.x+1.-uv.y)/8.)'};vSeed=cell.y;
          vec4 w=modelMatrix*instanceMatrix*vec4(position,1.);vWorld=w.xyz;gl_Position=projectionMatrix*viewMatrix*w;}`,
      fragmentShader:`${LIGHTS} uniform sampler2D map;varying vec2 vUv;varying float vSeed;varying vec3 vWorld;
        void main(){float on=.75+.25*sin(time*50.*step(.8,vSeed))*step(.5,noise(vec2(time*3.,vSeed*40.)));
          vec3 c=texture2D(map,vUv).rgb;gl_FragColor=vec4(haze(c*c*3.4*on+c*.15,vWorld),1.);${END}}`
    }),list.length)
    list.forEach(([x,y,z,turn,w,h],i)=>{
      place.position.set(x,y,z); place.rotation.set(0,turn,0); place.scale.set(w,h,1); place.updateMatrix()
      mesh.setMatrixAt(i,place.matrix)
      cell[i*2] = Math.floor(rand()*8); cell[i*2+1] = rand()
    })
    shape.setAttribute('cell',new T.InstancedBufferAttribute(cell,2))
    mesh.frustumCulled = false
    return mesh
  }
  const flat = [], upright = []
  for(let i=0;i<blocks;i++) for(let j=0;j<blocks;j++){
    if(plazas.has([i,j].join())) continue
    const x = (i+.5)*PITCH-EDGE, z = (j+.5)*PITCH-EDGE
    for(let side=0;side<4;side++){
      const turn = side*Math.PI/2, nx = Math.sin(turn), nz = Math.cos(turn)
      const at = (along,out) => [x+nx*(WALL+out)+nz*along,z+nz*(WALL+out)-nx*along]
      if(rand()<.55){ const [sx,sz] = at((rand()-.5)*34,.75); flat.push([sx,6.4,sz,turn,8.4,1.05]) }
      if(rand()<.5){
        const [sx,sz] = at((rand()-.5)*48,1.9), y = 13+rand()*9
        upright.push([sx,y,sz,turn+Math.PI/2,1.5,9],[sx,y,sz,turn-Math.PI/2,1.5,9])
      }
    }
  }
  const neon = [signs(NAMES,false,flat),signs(TALL,true,upright)]
  scene.add(...neon)

  /* Streets with a mirror */

  const mirror = new T.WebGLRenderTarget(4,4,{type:T.HalfFloatType}), mirrorMatrix = new T.Matrix4()
  const ground = groundMaterial(mirror.texture,mirrorMatrix)
  const plain = new T.Mesh(new T.PlaneGeometry(2600,2600).rotateX(-Math.PI/2),ground)
  const slabs = new T.InstancedMesh(new T.BoxGeometry(1,1,1),ground,blocks*blocks+4)
  {
    let n = 0
    for(let i=0;i<blocks;i++) for(let j=0;j<blocks;j++){
      place.position.set((i+.5)*PITCH-EDGE,.08,(j+.5)*PITCH-EDGE); place.rotation.set(0,0,0); place.scale.set(PITCH-2*ROAD,.16,PITCH-2*ROAD); place.updateMatrix()
      slabs.setMatrixAt(n++,place.matrix)
    }
    for(const s of [-1,1]) for(const turned of [false,true]){
      const c = s*(EDGE+ROAD+2)
      place.position.set(turned?0:c,.08,turned?c:0); place.scale.set(turned?2*SHORE:4,.16,turned?4:2*SHORE); place.updateMatrix()
      slabs.setMatrixAt(n++,place.matrix)
    }
    slabs.frustumCulled = plain.frustumCulled = false
  }
  scene.add(plain,slabs)
  const double = new T.PerspectiveCamera(), normal = new T.Vector3(0,1,0), look = new T.Vector3(), forward = new T.Vector3()
  /** Draws the city upside down into the mirror. `hide` names what the street does not show. */
  function reflect(renderer,camera,hide,width,height){
    if(!width){ ground.uniforms.mirrored.value = 0; return }
    ground.uniforms.mirrored.value = 1
    if(mirror.width!==width||mirror.height!==height) mirror.setSize(width,height)
    camera.updateMatrixWorld()
    double.position.setFromMatrixPosition(camera.matrixWorld)
    forward.set(0,0,-1).transformDirection(camera.matrixWorld)
    look.copy(double.position).add(forward)
    look.y *= -1
    double.position.y *= -1
    double.up.set(0,1,0).transformDirection(camera.matrixWorld).reflect(normal)
    double.lookAt(look)
    double.projectionMatrix.copy(camera.projectionMatrix)
    double.projectionMatrixInverse.copy(camera.projectionMatrixInverse)
    double.updateMatrixWorld()
    mirrorMatrix.set(.5,0,0,.5,0,.5,0,.5,0,0,.5,.5,0,0,0,1).multiply(double.projectionMatrix).multiply(double.matrixWorldInverse)
    const hidden = [plain,slabs,...hide].filter(mesh=>mesh.visible)
    for(const mesh of hidden) mesh.visible = false
    renderer.setRenderTarget(mirror)
    renderer.clear()
    renderer.render(scene,double)
    renderer.setRenderTarget(null)
    for(const mesh of hidden) mesh.visible = true
  }

  /* Sky, rain, signal */

  const sky = new T.Mesh(new T.SphereGeometry(1000,32,20),skyMaterial())
  sky.frustumCulled = false
  sky.renderOrder = -1
  const RAIN = 2600, BOX = 46
  const rainShape = new T.BufferGeometry()
  {
    const at = new Float32Array(RAIN*6), end = new Float32Array(RAIN*2)
    for(let i=0;i<RAIN;i++){
      const p = [rand()*BOX,rand()*BOX,rand()*BOX]
      at.set([...p,...p],i*6)
      end[i*2+1] = 1
    }
    rainShape.setAttribute('position',new T.BufferAttribute(at,3))
    rainShape.setAttribute('end',new T.BufferAttribute(end,1))
  }
  const drift = {value:new T.Vector3()}
  const rain = new T.LineSegments(rainShape,new T.ShaderMaterial({
    transparent:true,depthWrite:false,blending:T.AdditiveBlending,uniforms:{...lights,drift},
    vertexShader:`attribute float end;uniform float time;uniform vec3 drift;varying float vA;varying vec3 vWorld;
      void main(){
        vec3 fall=vec3(2.5,-27.,1.2),p=position+fall*time;
        p=mod(p-cameraPosition,${BOX}.)-${BOX/2}.+cameraPosition;
        vWorld=p;p-=(fall-drift)*end*.022;
        vA=(1.-end)*step(0.,p.y)*smoothstep(0.,3.,distance(p,cameraPosition));
        gl_Position=projectionMatrix*viewMatrix*vec4(p,1.);
      }`,
    fragmentShader:`${LIGHTS} varying float vA;varying vec3 vWorld;
      void main(){vec3 l=vec3(.10,.13,.18)+lamps(vWorld,vec3(0.,1.,0.))*.8+carLights(vWorld,vec3(0.,1.,0.))*.35+flash;gl_FragColor=vec4(l*vA*.55,1.);}`
  }))
  rain.frustumCulled = false
  scene.add(sky,rain)

  // Our own signal: the shield of a firewall with a flame of bricks
  function signalTexture(){
    const canvas = document.createElement('canvas'), g = canvas.getContext('2d')
    canvas.width = canvas.height = 512
    const halo = g.createRadialGradient(256,256,150,256,256,254)
    halo.addColorStop(0,'#fff'); halo.addColorStop(.8,'#ffffffd0'); halo.addColorStop(1,'#fff0')
    g.fillStyle = halo; g.beginPath(); g.arc(256,256,254,0,7); g.fill()
    g.globalCompositeOperation = 'destination-out'
    g.beginPath()
    g.moveTo(256,84); g.quadraticCurveTo(322,126,404,128); g.quadraticCurveTo(410,322,256,424); g.quadraticCurveTo(102,322,108,128); g.quadraticCurveTo(190,126,256,84)
    g.fill()
    g.globalCompositeOperation = 'source-over'
    g.fillStyle = '#fff'
    g.save()
    g.beginPath(); g.moveTo(256,122); g.bezierCurveTo(286,196,350,214,342,290); g.bezierCurveTo(338,352,290,376,256,384); g.bezierCurveTo(214,376,172,350,172,292); g.bezierCurveTo(172,250,204,238,206,196); g.bezierCurveTo(226,206,232,222,234,240); g.bezierCurveTo(258,210,262,168,256,122); g.clip()
    for(let y=0;y<9;y++) for(let x=0;x<6;x++) g.fillRect(150+x*46-(y%2)*23,112+y*31,41,26)
    g.restore()
    const map = new T.CanvasTexture(canvas)
    map.colorSpace = T.SRGBColorSpace
    return map
  }
  const signal = new T.Group()
  const tone = {value:new T.Color('#ffe2a8')}
  const onCloud = new T.Mesh(new T.PlaneGeometry(150,150),new T.ShaderMaterial({
    transparent:true,depthWrite:false,blending:T.AdditiveBlending,side:T.DoubleSide,uniforms:{...lights,map:{value:signalTexture()},tone},
    vertexShader:'varying vec2 vUv;void main(){vUv=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
    fragmentShader:`${LIGHTS} uniform sampler2D map;uniform vec3 tone;varying vec2 vUv;
      void main(){vec2 d=(vec2(noise(vUv*9.+time*.2),noise(vUv*9.-time*.2+9.))-.5)*.02;float a=texture2D(map,vUv+d).a;
        gl_FragColor=vec4(tone*a*(.45+.75*fbm(vUv*5.+time*.06)),1.);}`
  }))
  const ray = new T.Mesh(new T.CylinderGeometry(52,2,1,40,1,true).translate(0,.5,0),new T.ShaderMaterial({
    transparent:true,depthWrite:false,blending:T.AdditiveBlending,side:T.DoubleSide,uniforms:{...lights,tone},
    vertexShader:'varying vec2 vUv;varying vec3 vN,vV;void main(){vUv=uv;vec4 v=modelViewMatrix*vec4(position,1.);vN=normalize(normalMatrix*vec3(normal.x,0.,normal.z));vV=normalize(-v.xyz);gl_Position=projectionMatrix*v;}',
    fragmentShader:`${LIGHTS} uniform vec3 tone;varying vec2 vUv;varying vec3 vN,vV;
      void main(){float edge=pow(abs(dot(vN,vV)),2.2);gl_FragColor=vec4(tone*edge*(.035+.13*pow(1.-vUv.y,2.5))*(.7+.6*noise(vec2(vUv.x*8.,vUv.y*6.-time*.3))),1.);}`
  }))
  signal.add(onCloud,ray)
  signal.visible = false
  scene.add(signal)
  const reach = new T.Vector3()
  /** Points the signal at a place. The shield hangs in the clouds above it. */
  function shine(x,z,colour='#ffe2a8'){
    signal.visible = x!=null
    if(x==null) return
    tone.value.set(colour)
    signal.position.set(x,0,z)
  }

  // An airship, and the train above the street
  const ship = new T.Group()
  ship.add(new T.Mesh(join([
    [new T.SphereGeometry(1,24,14).scale(7,7,24),'#2b3038'],[cuboid(3,2.4,9),'#1a1d22',0,-7.4,-2],
    [cuboid(.5,9,6),'#23272e',0,5,20],[cuboid(.5,9,6),'#23272e',0,-5,20],[cuboid(9,.5,6),'#23272e',5,0,20],[cuboid(9,.5,6),'#23272e',-5,0,20]
  ]),new T.MeshStandardMaterial({vertexColors:true,roughness:.6,metalness:.3})),new T.Mesh(join([
    [cuboid(3.1,.7,8),{color:'#ffc27a',power:2.5},0,-7.2,-2],[new T.SphereGeometry(.5,6,5),{color:'#ff2b1c',power:4},0,0,24.3]
  ]),lit))
  scene.add(ship)
  const train = new T.Group()
  {
    const body = [], windows = []
    for(let i=0;i<5;i++){
      body.push([cuboid(15.4,3.1,3),'#2d333c',i*16.2,12.4],[cuboid(15,.3,2.6),'#1b1f25',i*16.2,14.1],[cuboid(14,.6,2.2),'#14171b',i*16.2,10.6])
      windows.push([cuboid(14.2,1,3.04),{color:'#ffd18a',power:1.7},i*16.2,12.9])
      for(let k=0;k<7;k++) body.push([cuboid(.35,1.1,3.1),'#2d333c',i*16.2-6+k*2,12.9])
    }
    windows.push([cuboid(.1,.4,2),{color:'#fff3d8',power:6},-7.8,11.6],[cuboid(.1,.3,2),{color:'#ff2b1c',power:4},72.6,11.6])
    train.add(new T.Mesh(join(body),iron),new T.Mesh(join(windows),lit))
    train.position.z = RAIL
  }
  scene.add(train)

  /* Firewalls. The upper level belongs to TCP, the lower one to UDP. */

  const profile = a => DECK*smooth((RAMP-Math.abs(a))/(RAMP-CREST))
  const deckShape = (()=>{
    const at = [], normals = [], add = (...points) => {
      const [a,b,c] = points.map(p=>new T.Vector3(...p)), n = b.clone().sub(a).cross(c.clone().sub(a)).normalize()
      for(const p of points){ at.push(...p); normals.push(n.x,n.y,n.z) }
    }
    const quad = (a,b,c,d) => { add(a,b,c); add(a,c,d) }
    for(let i=0;i<32;i++){
      const a = -RAMP+i*2, b = a+2, ha = profile(a), hb = profile(b), l = INNER, r = ROAD
      quad([l,ha,-a],[r,ha,-a],[r,hb,-b],[l,hb,-b])
      quad([l,0,-a],[l,ha,-a],[l,hb,-b],[l,0,-b])
      quad([r,ha,-a],[r,0,-a],[r,0,-b],[r,hb,-b])
    }
    const g = new T.BufferGeometry()
    g.setAttribute('position',new T.BufferAttribute(new Float32Array(at),3))
    g.setAttribute('normal',new T.BufferAttribute(new Float32Array(normals),3))
    return g
  })()
  const deckInstance = new T.InstancedBufferAttribute(new Float32Array([6,.5]),2)
  deckShape.setAttribute('style',deckInstance)
  function board(text,sub,colour,w,h,{big=120,back='#0b0d12'}={}){
    const canvas = document.createElement('canvas'), g = canvas.getContext('2d')
    canvas.width = 1024; canvas.height = Math.round(1024*h/w)
    g.fillStyle = back; g.fillRect(0,0,1024,canvas.height)
    g.strokeStyle = colour; g.lineWidth = 12; g.strokeRect(12,12,1000,canvas.height-24)
    g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillStyle = colour
    g.font = `700 ${big}px ${mono}`
    g.fillText(text,512,canvas.height*(sub?.37:.53),940)
    if(sub){ g.font = `600 ${Math.round(big*.5)}px ${mono}`; g.fillStyle = '#eef1f1'; g.fillText(sub,512,canvas.height*.75,940) }
    const map = new T.CanvasTexture(canvas)
    map.colorSpace = T.SRGBColorSpace
    map.anisotropy = 8
    const mesh = new T.Mesh(new T.PlaneGeometry(w,h),new T.MeshBasicMaterial({map,color:new T.Color(1.5,1.5,1.5),fog:false}))
    mesh.userData.own = true
    return mesh
  }
  function fieldOf(w,h){
    const mesh = new T.Mesh(new T.PlaneGeometry(w,h),new T.ShaderMaterial({
      transparent:true,depthWrite:false,side:T.DoubleSide,blending:T.AdditiveBlending,
      uniforms:{...lights,open:{value:0},hit:{value:0},color:{value:new T.Color('#ffb03a')},size:{value:new T.Vector2(w,h)}},
      vertexShader:'varying vec2 vUv;void main(){vUv=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
      fragmentShader:`${LIGHTS} uniform float open,hit;uniform vec3 color;uniform vec2 size;varying vec2 vUv;
        void main(){
          vec2 p=vUv*size;
          // Bricks of light
          float row=floor(p.y/.8);vec2 q=vec2(p.x/1.7+.5*mod(row,2.),p.y/.8),id=floor(q),f=fract(q);
          float r=hash(id+3.),burn=length(vUv-.5)*.75+r*.4-open*1.3;
          if(burn<0.) discard;
          float line=1.-smoothstep(.03,.09,min(min(f.x,1.-f.x)*1.7,min(f.y,1.-f.y)*.8));
          float scan=smoothstep(.06,0.,abs(vUv.y-fract(time*.35)))*.8;
          float beat=pow(.5+.5*sin(time*1.7+r*30.),8.);
          float a=.09+line*.75+scan*.5+beat*.2+hit*.6+smoothstep(.12,0.,burn)*step(.01,open)*1.5;
          gl_FragColor=vec4(color*a,1.);
        }`
    }))
    mesh.userData.own = true
    return mesh
  }
  /** Builds a firewall across a street. h is the direction in which its upper level lies on the right. */
  function buildGate({x,z,h,title,sub,color}){
    const group = new T.Group(), seed = .37
    group.position.set(x,0,z)
    group.rotation.y = -h
    const stone = [], tips = [], TOP = 14.5
    for(const s of [-1,1]){
      stone.push([s*13.6,0,0,5,25,6,1,seed],[s*13.6,0,0,5.8,2,6.8,0,seed],[s*13.6,25,0,6.2,1.2,7.2,0,seed],[s*13.6,26.2,0,4,5,4.4,1,seed])
      for(const a of [-1,1]) for(const b of [-1,1]){ stone.push([s*13.6+a*2.6,2,b*3,.9,26,.9,0,seed]); tips.push([s*13.6+a*2.6,28,b*3,1.2,4,1.2,5,seed]) }
      tips.push([s*13.6,31.2,0,4.6,13,5,5,seed])
    }
    stone.push([0,0,0,1.6,TOP,4,0,seed],[0,TOP,0,23,1,4.6,0,seed],[0,TOP+1,0,22,5,3.4,0,seed],[0,TOP+6,0,23,.8,4.4,0,seed])
    for(let i=-4;i<=4;i++){ stone.push([i*2.6,TOP+6.8,0,1.2,1.6,3.4,0,seed]); tips.push([i*2.6,TOP+8.4,0,1.4,2.2,2,5,seed]) }
    // Above the lower level the wall comes down, so both openings are equally high.
    stone.push([-6,8.2,0,10.6,TOP-8.2,2.6,0,seed])
    const deck = new T.InstancedMesh(deckShape,facade,1)
    deck.setMatrixAt(0,new T.Matrix4())
    deck.frustumCulled = false
    // Rails along the deck, and lights that show the way up
    for(let a=-28;a<28;a+=4) for(const c of [INNER+.15,ROAD-.15]) stone.push([c,profile(a+2)-.2,-(a+2),.3,1.05,4.05,3,seed])
    group.add(masonry(stone),masonry(tips,pyramid),deck)
    const dots = []
    for(let a=-30;a<=30;a+=2.5) for(const c of [INNER+.15,ROAD-.15]) dots.push([cuboid(.16,.12,.5),{color:'#ffb03a',power:3},c,profile(a)+(Math.abs(a)>28?.1:.98),-a])
    for(let a=-26;a<=26;a+=2.5) dots.push([cuboid(.12,.12,.5),{color:'#39d8ff',power:3},.68,.5,-a],[cuboid(.12,.12,.5),{color:'#39d8ff',power:3},-ROAD,.35,-a])
    group.add(new T.Mesh(join(dots),lit))
    const fields = [fieldOf(9.4,TOP-DECK),fieldOf(9.6,8.2)]
    fields[0].position.set(5.9,(TOP+DECK)/2,0)
    fields[1].position.set(-5.7,4.1,0)
    fields[1].material.uniforms.color.value.set('#39d8ff')
    group.add(...fields)
    for(const s of [-1,1]){
      const face = (mesh,cx,y,out) => { mesh.position.set(cx,y,s*out); mesh.rotation.y = s>0?0:Math.PI; group.add(mesh) }
      face(board(title,sub,color,20,4.2,{big:112}),0,TOP+3.5,2.4)
      face(board('TCP',null,'#ffb03a',5.4,1.5,{big:200}),5.9,TOP-.35,2.5)
      face(board('UDP',null,'#39d8ff',5.4,1.5,{big:200}),-5.7,8.9,1.6)
    }
    scene.add(group)
    return {group,fields,x,z,h}
  }
  function dropGate(gate){
    gate.group.removeFromParent()
    gate.group.traverse(node=>{
      if(node.isInstancedMesh){ node.dispose(); if(node.geometry!==deckShape) node.geometry.dispose() }
      else if(node.isMesh) node.geometry.dispose()
      if(node.userData.own){ node.material.map?.dispose(); node.material.dispose() }
    })
  }

  /* Jumps: wooden ramps on the street, [x, z, direction] */

  const JUMP = {long:10,wide:2.6,high:2.3}
  const jumps = [[-270+5,45,0],[180-5,-45,Math.PI],[45,270+5,Math.PI/2],[-45,-270-5,-Math.PI/2],[270+5,135,0],[-90-5,225,Math.PI]].map(([x,z,h])=>({x,z,h}))
  {
    const shape = new T.Shape()
    shape.moveTo(-JUMP.long/2,0); shape.lineTo(JUMP.long/2,0); shape.lineTo(JUMP.long/2,JUMP.high); shape.lineTo(-JUMP.long/2,.02)
    const wedge = new T.ExtrudeGeometry(shape,{depth:JUMP.wide*2,bevelEnabled:false}).translate(0,0,-JUMP.wide).rotateY(Math.PI/2)
    const stripes = []
    for(let i=0;i<4;i++) stripes.push([cuboid(4.6,.06,.5),{color:'#ffb03a',power:1.6},0,.36+i*.56,3.4-i*2.4,Math.atan(JUMP.high/JUMP.long)])
    const list = jumps.map(({x,z,h})=>[x,0,z,-h])
    scene.add(instances(join([[wedge,'#4a3a2c']]),new T.MeshStandardMaterial({vertexColors:true,roughness:.85}),list),instances(join(stripes),lit,list))
  }

  /* What a car needs to know */

  let gates = []
  const local = (o,x,z) => { const s = Math.sin(o.h), c = Math.cos(o.h), dx = x-o.x, dz = z-o.z; return [dx*s-dz*c,dx*c+dz*s] }
  const nearGate = (x,z) => gates.find(g=>Math.abs(g.x-x)<46&&Math.abs(g.z-z)<46&&(Math.abs(Math.sin(g.h))>.5?Math.abs(g.z-z)<17:Math.abs(g.x-x)<17))
  /** Height of the ground below a point. A car below a deck stays below it. */
  function heightAt(x,z,y=0){
    const gx = Math.abs(((x+45)%90+90)%90-45), gz = Math.abs(((z+45)%90+90)%90-45)
    let h = gx<ROAD||gz<ROAD?0:.16
    if(Math.max(Math.abs(x),Math.abs(z))>EDGE+ROAD) h = .16
    const g = nearGate(x,z)
    if(g){
      const [a,c] = local(g,x,z), deck = profile(a)
      if(c>INNER&&c<ROAD&&deck>0&&y>deck-1.1) h = Math.max(h,deck)
    }
    for(const j of jumps){
      if(Math.abs(j.x-x)>8||Math.abs(j.z-z)>8) continue
      const [a,c] = local(j,x,z), top = JUMP.high*(a/JUMP.long+.5)
      if(Math.abs(a)<=JUMP.long/2&&Math.abs(c)<JUMP.wide&&y>top-.9) h = Math.max(h,top)
    }
    return h
  }
  const out = {x:0,z:0,nx:0,nz:0,hit:false}
  function pushOut(l,t,r,b,rad){
    const px = clamp(out.x,l,r), pz = clamp(out.z,t,b)
    let dx = out.x-px, dz = out.z-pz
    const d = Math.hypot(dx,dz)
    if(d>=rad) return
    if(d>1e-4){ dx /= d; dz /= d; out.x = px+dx*rad; out.z = pz+dz*rad }
    else{
      // Deep inside: the shortest way out
      const ways = [[out.x-l,-1,0],[r-out.x,1,0],[out.z-t,0,-1],[b-out.z,0,1]].sort((a,b)=>a[0]-b[0])[0]
      ;[,dx,dz] = ways
      out.x += dx*(ways[0]+rad); out.z += dz*(ways[0]+rad)
    }
    out.nx += dx; out.nz += dz; out.hit = true
  }
  // The same in the frame of a firewall or a jump, whose sides run along the axes as well.
  function pushLocal(o,a0,c0,a1,c1,rad){
    const s = Math.round(Math.sin(o.h)), c = Math.round(Math.cos(o.h))
    const p = (a,k) => [o.x+a*s+k*c,o.z-a*c+k*s], [x0,z0] = p(a0,c0), [x1,z1] = p(a1,c1)
    pushOut(Math.min(x0,x1),Math.min(z0,z1),Math.max(x0,x1),Math.max(z0,z1),rad)
  }
  /** Keeps a circle out of everything solid. Returns its new place and the direction of the push. */
  function collide(x,z,y,rad){
    Object.assign(out,{x,z,nx:0,nz:0,hit:false})
    const bi = Math.floor((x+EDGE)/PITCH), bj = Math.floor((z+EDGE)/PITCH)
    for(const s of solids){
      if(x>s[0]-rad&&x<s[2]+rad&&z>s[1]-rad&&z<s[3]+rad&&y<s[4]) pushOut(s[0],s[1],s[2],s[3],rad)
    }
    const g = nearGate(x,z)
    if(g){
      const [a,c] = local(g,x,z), deck = profile(a)
      for(const [a0,c0,a1,c1] of [[-3.2,11,3.2,17],[-3.2,-17,3.2,-11],[-2,-.8,2,.8]]) pushLocal(g,a0,c0,a1,c1,rad)
      if(deck>1.1){
        if(y<deck-1.1) pushLocal(g,-RAMP,INNER,RAMP,ROAD,rad)
        else if(c>INNER-.5&&c<ROAD+.5){ pushLocal(g,-RAMP,INNER-3,RAMP,INNER,rad); pushLocal(g,-RAMP,ROAD,RAMP,ROAD+3,rad) }
      }
    }
    for(const j of jumps){
      if(Math.abs(j.x-x)>9||Math.abs(j.z-z)>9) continue
      const [a,c] = local(j,x,z), top = JUMP.high*(a/JUMP.long+.5)
      if(y<top-.9&&a<JUMP.long/2+rad&&Math.abs(c)<JUMP.wide+rad) pushLocal(j,0,-JUMP.wide,JUMP.long/2,JUMP.wide,rad)
    }
    if(Math.abs(out.x)>SHORE-rad){ out.nx -= Math.sign(out.x); out.x = Math.sign(out.x)*(SHORE-rad); out.hit = true }
    if(Math.abs(out.z)>SHORE-rad){ out.nz -= Math.sign(out.z); out.z = Math.sign(out.z)*(SHORE-rad); out.hit = true }
    return out
  }

  /* Things that move by themselves */

  let bolt = 9
  function animate(dt,camera,still){
    lights.time.value += dt
    const time = lights.time.value
    bolt -= dt
    if(bolt<0){ bolt = 11+Math.random()*16; if(!still) lights.flash.value = 1 }
    const f = lights.flash
    f.value = f.value<.02?0:f.value*Math.exp(-dt*(f.value>.5?9:3.4))
    if(f.value>.2&&f.value<.32&&Math.random()<.2) f.value = .7
    drift.value.set(0,0,0)
    train.position.x = 560-((time*21)%1500)
    const round = time*.018
    ship.position.set(Math.cos(round)*230,150,Math.sin(round)*230)
    ship.rotation.y = -round+Math.PI
    beacon.visible = time%2<1.2
    if(signal.visible){
      // The shield turns to the camera and is never closer than the clouds.
      reach.set(signal.position.x-camera.position.x,0,signal.position.z-camera.position.z)
      const far = reach.length()
      reach.setLength(Math.max(0,260-far*.55))
      onCloud.position.set(reach.x,190,reach.z)
      onCloud.lookAt(camera.position.x,camera.position.y,camera.position.z)
      const top = onCloud.position, long = top.length()
      ray.scale.set(1,long,1)
      ray.quaternion.setFromUnitVectors(normal,look.copy(top).normalize())
    }
  }
  return {
    posts,lampPosts,lampHeads,iron,lampPost,
    lights,heightAt,collide,animate,reflect,shine,rain,signal,solids,
    fly:drift,
    gatesAt(list){ gates.forEach(dropGate); gates = list.map(buildGate); return gates },
    local,profile,
    /** Free space in front of the camera, so it never looks out of a wall. */
    clear(x,z,y){ return !solids.some(s=>y<s[4]&&x>s[0]-.6&&x<s[2]+.6&&z>s[1]-.6&&z<s[3]+.6) }
  }
}
