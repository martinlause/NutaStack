// What the dungeon of Dæmon looks like: stone, fire and light. Fires that stand still are baked into a picture of the
// ground with their shadows. The light of the hero and of spells is added on top, and walls throw shadows in it, too.
import * as T from './three.min.js'
import { join, cuboid, seeded } from './flow-city.js'
import { SIZE, TEX } from './flow-crypt-map.js'

const pi = Math.PI
export const SPOTS = 6   // lights of spells that can burn at the same time
export const glow = {
  time:{value:0},soil:{value:null},hero:{value:new T.Vector3()},heroTone:{value:new T.Color()},heroReach:{value:11},
  spots:{value:Array.from({length:SPOTS},()=>new T.Vector4(0,-99,0,1))},spotTones:{value:Array.from({length:SPOTS},()=>new T.Color(0,0,0))},
  ambient:{value:new T.Color()},haze:{value:new T.Color()},flash:{value:0},flashTone:{value:new T.Color('#9fd4ff')},
  stoneA:{value:new T.Color()},stoneB:{value:new T.Color()},vein:{value:new T.Color()},veins:{value:0},gloss:{value:.3},kind:{value:0}
}
/** The floors of the dungeon. Tones of lights are linear numbers, all others colours of the page. */
export const PLACES = {
  crypt:{kind:0,stone:['#6d6257','#3e3a3a'],vein:['#5f7a3a',.35],gloss:.28,ambient:'#1b2030',haze:'#06070b',hero:['#ffd9ae',1.25],
    light:{fire:[2.3,1.02,.34],candle:[1.5,.86,.4],altar:[.25,1.05,1.25],well:[1.3,.16,.3]},flame:['#ff8a2a','#ffd58a'],grade:[[.94,.98,1.1],[1.08,1,.9],1.02]},
  frost:{kind:1,stone:['#7d93a6','#3c4c60'],vein:['#a8dcff',.9],gloss:.8,ambient:'#1f3049',haze:'#070d16',hero:['#ffe6c8',.72],
    light:{fire:[.62,1.15,2.1],candle:[.7,1,1.4],altar:[.3,1.25,1.1],well:[1.15,.2,.9]},flame:['#3a9cff','#c8efff'],grade:[[.9,1,1.14],[1.02,1.01,1],.98]},
  cables:{kind:2,stone:['#5d6155','#2f3a36'],vein:['#7dff4a',1.15],gloss:.55,ambient:'#16261d',haze:'#050a08',hero:['#ffe0b0',1.15],
    light:{fire:[.75,1.7,.5],candle:[1,1.15,.4],altar:[.3,.95,1.4],well:[1.4,.3,.12]},flame:['#5ae04a','#e4ffb0'],grade:[[.92,1.06,1],[1.05,1.02,.88],1.05]},
  forge:{kind:3,stone:['#5d4a43','#2b2322'],vein:['#ff5a14',2.3],gloss:.35,ambient:'#2c1612',haze:'#0d0504',hero:['#ffdcb0',1.1],
    light:{fire:[2.7,.82,.2],candle:[1.8,.7,.25],altar:[.25,1,1.3],well:[1.7,.25,.1]},flame:['#ff5a1a','#ffc95a'],grade:[[1.06,.95,.96],[1.1,1,.86],1.08]},
  abyss:{kind:4,stone:['#4f4659','#211c2b'],vein:['#e0244e',1.7],gloss:.7,ambient:'#20142c',haze:'#08040d',hero:['#ffe2cc',1.15],
    light:{fire:[2,.3,.62],candle:[1.5,.4,.7],altar:[.35,1,1.4],well:[1.6,.15,.45]},flame:['#ff2a5a','#ffb0c8'],grade:[[1,.92,1.14],[1.08,.97,.96],1.1]}
}
const NOISE = `
  float hash(vec2 p){p=fract(p*vec2(.1031,.1130));p+=dot(p,p.yx+33.33);return fract((p.x+p.y)*p.x*57.31);}
  float noise(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),mix(hash(i+vec2(0,1)),hash(i+vec2(1,1)),f.x),f.y);}
  float fbm(vec2 p){float s=0.,a=.5;for(int i=0;i<4;i++){s+=a*noise(p);p=p*2.03+17.;a*=.5;}return s;}`
/** All surfaces of the dungeon share this light. */
export const LIGHT = `
  uniform sampler2D soil; uniform vec3 hero,heroTone,ambient,haze,flashTone,stoneA,stoneB,vein; uniform float time,heroReach,flash,veins,gloss,kind;
  uniform vec4 spots[${SPOTS}]; uniform vec3 spotTones[${SPOTS}];
  ${NOISE}
  vec4 ground(vec2 p){return texture2D(soil,p/${SIZE}.);}
  // How much light comes from b to a. The map knows at every place how far the next wall is.
  float shade(vec2 a,vec2 b){
    vec2 d=b-a;float l=length(d),s=.3,r=1.;d/=max(l,.01);
    for(int i=0;i<13;i++){if(s>l-.5)break;float h=ground(a+d*s).a;r=min(r,.45+h*7./(1.+s*.6));if(r<.02)break;s+=clamp(h,.17,1.5);}
    return clamp(r,0.,1.);
  }
  vec3 lamps(vec3 w,vec3 n,vec3 c,float shine){
    vec3 eye=normalize(cameraPosition-w);vec2 q=w.xz+n.xz*.55*step(abs(n.y),.6);
    vec4 g=ground(q);vec2 e=vec2(.55,0.);
    vec2 slope=vec2(dot(ground(q+e.xy).rgb-ground(q-e.xy).rgb,vec3(.5)),dot(ground(q+e.yx).rgb-ground(q-e.yx).rgb,vec3(.5)));
    vec3 from=normalize(vec3(slope.x*3.,.55,slope.y*3.)+1e-4);
    float high=1./(1.+max(0.,w.y-1.3)*max(0.,w.y-1.3)*.22);
    vec3 l=g.rgb*(.3+.95*max(dot(n,from),0.))*high,s=g.rgb*pow(max(dot(n,normalize(from+eye)),0.),22.)*shine*high;
    l+=ambient*(.7+.5*n.y);
    vec3 h=hero+vec3(0.,2.5,0.)-w;float d=length(h);h/=d;
    float k=max(0.,1.-d/heroReach);k*=k;
    if(k>.002){k*=shade(q,hero.xz);vec3 t=heroTone*k*2.3;l+=t*(.24+.9*max(dot(n,h),0.));s+=t*pow(max(dot(n,normalize(h+eye)),0.),26.)*shine;}
    for(int i=0;i<${SPOTS};i++){
      vec3 v=spots[i].xyz-w;float r=length(v),f=max(0.,1.-r/spots[i].w);
      if(f>.01&&spots[i].y>-9.){v/=r;f*=f;if(r>1.2)f*=.25+.75*shade(q,spots[i].xz);l+=spotTones[i]*f*(.3+.9*max(dot(n,v),0.));s+=spotTones[i]*f*pow(max(dot(n,normalize(v+eye)),0.),20.)*shine;}
    }
    l+=flash*flashTone*(.35+.5*max(n.y,0.));
    return c*l+s*.5;
  }
  // Who stands behind a pillar stays visible: stone between the camera and the hero turns into a fine grid.
  void clearView(vec3 w){
    vec3 a=hero+vec3(0.,1.,0.)-cameraPosition;float l=length(a);a/=l;vec3 b=w-cameraPosition;float t=dot(b,a);
    if(t<l-1.1&&w.y>.9){float r=length(b-a*t);if(r<1.9&&r<1.1+.8*hash(floor(gl_FragCoord.xy/2.)))discard;}
  }`
const END = `
  #include <tonemapping_fragment>
  #include <colorspace_fragment>`

/** Things of many parts. White takes the colour of its copy, colours above 1 shine by themselves. */
export function partsMaterial({clear=false}={}){
  return new T.ShaderMaterial({uniforms:glow,vertexColors:true,
    vertexShader:`varying vec3 vC,vN,vW;varying float vS;
      void main(){vC=color;vN=normalize(mat3(modelMatrix)*mat3(instanceMatrix)*normal);vec4 w=modelMatrix*instanceMatrix*vec4(position,1.);vS=fract(dot(instanceMatrix[3].xz,vec2(.37,.71)));vW=w.xyz;gl_Position=projectionMatrix*viewMatrix*w;}`,
    fragmentShader:`${LIGHT} varying vec3 vC,vN,vW;varying float vS;
      void main(){${clear?'clearView(vW);':''}
        vec3 n=normalize(vN);float top=max(vC.r,max(vC.g,vC.b));vec3 c;
        if(top>1.05){float on=.55+.45*step(.35,fract(sin(floor(time*(1.+vS*3.))*12.9+vS*78.+floor(vW.y*9.)*4.1+floor((vW.x+vW.z)*9.)*2.3)*43.7));c=vC*on;}
        else{
          float g=fbm(vW.xz*3.+vW.y*4.3);c=vC*vC*(.72+.56*g);
          // Dust and the colour of the floor lie on everything that faces up.
          c=mix(c,stoneB*.55,smoothstep(.5,1.,n.y)*.35*g);
          c=lamps(vW,n,c,.35+gloss*.5);
        }
        gl_FragColor=vec4(c,1.);${END}}`})
}

function floorMaterial(){
  return new T.ShaderMaterial({uniforms:glow,
    vertexShader:'varying vec3 vW;void main(){vec4 w=modelMatrix*vec4(position,1.);vW=w.xyz;gl_Position=projectionMatrix*viewMatrix*w;}',
    fragmentShader:`${LIGHT} varying vec3 vW;
      void main(){
        vec2 p=vW.xz;float off=ground(p).a;
        if(off<-.24){gl_FragColor=vec4(0.,0.,0.,1.);return;}
        // Flagstones of different length in rows
        float row=floor(p.y/1.3),shift=hash(vec2(row,3.))*2.,wide=1.5+hash(vec2(row,7.))*1.1;
        vec2 id=vec2(floor((p.x+shift)/wide),row),f=vec2(fract((p.x+shift)/wide)*wide,fract(p.y/1.3)*1.3);
        float who=hash(id+4.),edge=min(min(f.x,wide-f.x),min(f.y,1.3-f.y)),rough=fbm(p*2.2+who*20.);
        edge-=.035*rough+.01;
        // Some of them are broken.
        float crack=who>.62?abs(noise(p*1.35+who*40.)-.5)*1.6:1.;
        float joint=smoothstep(.0,.055,edge)*smoothstep(.0,.05,crack);
        vec3 c=mix(stoneB,stoneA,.25+.55*who*.7+.45*rough);c*=c;c*=.62+.5*noise(p*9.)*rough+.25*who;
        // A bevel towards the joints, and a stone that is never quite level
        vec2 e=vec2(.05,0.);float h0=fbm(p*3.1),hx=fbm((p+e.xy)*3.1)-h0,hy=fbm((p+e.yx)*3.1)-h0;
        vec3 n=normalize(vec3(-hx*3.6+(who-.5)*.07+smoothstep(.1,.0,f.x)*-.5+smoothstep(.1,.0,wide-f.x)*.5,1.,-hy*3.6+(hash(id)-.5)*.07+smoothstep(.1,.0,f.y)*-.5+smoothstep(.1,.0,1.3-f.y)*.5));
        c*=mix(.16,1.,joint);
        float patch_=smoothstep(.5,.72,fbm(p*.42+9.)),shine=gloss*(.35+.9*patch_),seam=1.-joint;
        vec3 own=vec3(0.);
        if(kind<.5){c=mix(c,vein*vein*.3,veins*seam*.8*smoothstep(.35,.7,fbm(p*.6)));}
        else if(kind<1.5){float ice=smoothstep(.42,.62,fbm(p*.5+3.));c=mix(c,vec3(.2,.34,.46)*(.7+.6*rough),ice*.75);shine+=ice*1.3;n=normalize(mix(n,vec3(0.,1.,0.),ice*.6));c=mix(c,vec3(.55,.66,.75),smoothstep(.56,.8,fbm(p*1.3+20.))*.7);}
        else if(kind<2.5){float pool=smoothstep(.57,.66,fbm(p*.33+5.));own=vein*vein*(pool*(.12+.14*noise(p*2.+time*.35))+seam*.28*smoothstep(.5,.75,fbm(p*.5+2.)))*veins;c*=1.-pool*.6;shine+=pool;n=normalize(mix(n,vec3(0.,1.,0.),pool*.8));}
        else if(kind<3.5){float hot=smoothstep(.45,.75,fbm(p*.45+vec2(time*.02,0.)));own=vein*vein*seam*hot*veins*(.8+.5*noise(p*1.5-time*.5));c*=1.-.3*hot;}
        else{float run=smoothstep(.5,.8,fbm(p*.4+11.));own=vein*vein*seam*run*veins*(.35+.65*pow(.5+.5*sin(length(p)*.9-time*1.6),3.));shine+=.3;}
        float near=smoothstep(-.15,1.25,off);c*=.25+.75*near;
        c=lamps(vec3(p.x,0.,p.y),n,c,shine)+own*(.4+.6*near);
        gl_FragColor=vec4(c,1.);${END}}`})
}

function wallMaterial(){
  return new T.ShaderMaterial({uniforms:glow,
    vertexShader:`varying vec3 vN,vW;varying float vTop;
      void main(){vN=normal;vec4 w=instanceMatrix*vec4(position,1.);vTop=instanceMatrix[1].y;vW=w.xyz;gl_Position=projectionMatrix*viewMatrix*w;}`,
    fragmentShader:`${LIGHT} varying vec3 vN,vW;varying float vTop;
      void main(){
        clearView(vW);
        vec3 n=vN;vec2 p=n.y>.5?vW.xz:vec2(abs(n.x)>.5?vW.z:vW.x,vW.y);float tall=step(2.,vTop);
        vec3 c;
        if(n.y>.5){c=stoneB*stoneB*(.5+.6*fbm(p*3.));c*=mix(1.,.16,tall);n=normalize(vec3(noise(p*5.)-.5,2.4,noise(p*5.+9.)-.5));}
        else{
          // Blocks in courses, a plinth, a ledge, and a pointed niche every four metres
          float high=p.y<.62?.62:.52,base=p.y<.62?0.:.62,row=floor((p.y-base)/high)+step(.62,p.y)*3.,w_=.95+hash(vec2(row,1.))*.5,s=hash(vec2(row,5.))*w_;
          vec2 f=vec2(fract((p.x+s)/w_)*w_,fract((p.y-base)/high)*high);float who=hash(vec2(floor((p.x+s)/w_),row));
          float edge=min(min(f.x,w_-f.x),min(f.y,high-f.y))-.02*noise(p*9.),joint=smoothstep(0.,.05,edge);
          c=mix(stoneB,stoneA,.2+.6*who*.8+.4*noise(p*2.4));c*=c;c*=(.6+.55*fbm(p*4.))*mix(.2,1.,joint);
          float bx=(noise(p*7.)-.5)*.3+(smoothstep(.09,0.,w_-f.x)-smoothstep(.09,0.,f.x))*.55,by=(noise(p*7.+5.)-.5)*.3+(smoothstep(.09,0.,high-f.y)-smoothstep(.09,0.,f.y))*.5;
          vec3 side=abs(n.x)>.5?vec3(0.,0.,1.):vec3(1.,0.,0.);
          float u=abs(fract(p.x/4.)-.5)*4.,arch=1.25-pow(u/.82,2.2)*1.25+1.55,in_=tall*step(u,.82)*step(.75,p.y)*smoothstep(0.,.06,arch-p.y)*step(.35,hash(vec2(floor(p.x/4.),n.x*3.+1.)));
          float rim=tall*(1.-in_)*step(u,1.02)*step(.62,p.y)*smoothstep(-.3,-.1,arch-p.y);
          c=mix(c,stoneA*stoneA*.95,rim*.6);
          if(in_>.01){
            // In the niche stands an old rack; its lights still blink.
            vec2 r=vec2(p.x*7.,p.y*7.5),i=floor(r);float on=step(.72,hash(i))*step(.3,hash(i+floor(time*(.4+hash(i.yy)*1.4))));
            c=mix(c,c*.12+vec3(.006)*step(.16,fract(r.y)),in_);
            vec3 led=mix(vec3(.15,1.,.55),vec3(1.,.3,.1),step(.82,hash(i+7.)))*on*smoothstep(.34,.1,length(fract(r)-.5))*in_*1.5;
            c*=1.;n=normalize(n+side*bx*.3);c=lamps(vW,n,c,.15)*smoothstep(5.2,1.,p.y)+led;gl_FragColor=vec4(c,1.);${END} return;
          }
          n=normalize(n+side*bx+vec3(0.,by+.5*smoothstep(.1,0.,abs(p.y-.66)),0.));
          if(kind>.5&&kind<1.5)c=mix(c,vec3(.5,.62,.72),smoothstep(.45,.75,fbm(p*vec2(2.2,.7)+4.))*smoothstep(.4,3.,p.y)*.7);
          c*=.35+.65*smoothstep(-.1,.7,p.y);
        }
        c=lamps(vW,n,c,.2+gloss*.4);
        // High up the walls fade into the dark.
        c*=mix(1.,smoothstep(5.,1.6,vW.y),tall);
        gl_FragColor=vec4(c,1.);${END}}`})
}

/** Flames that always face the camera: [x, y, z, width, height, strength]. */
export function createFlames(scene,most){
  const shape = new T.PlaneGeometry(1,1).translate(0,.5,0), data = new Float32Array(most*4), power = new Float32Array(most*2)
  shape.setAttribute('at',new T.InstancedBufferAttribute(data,4)); shape.setAttribute('force',new T.InstancedBufferAttribute(power,2))
  const tones = {low:{value:new T.Color('#ff8a2a')},high:{value:new T.Color('#ffd58a')}}
  const mesh = new T.InstancedMesh(shape,new T.ShaderMaterial({transparent:true,depthWrite:false,blending:T.AdditiveBlending,uniforms:{...glow,...tones},
    vertexShader:`attribute vec4 at;attribute vec2 force;varying vec2 vUv;varying vec2 vF;varying float vS;
      void main(){vUv=uv;vF=force;vS=fract(at.x*3.7+at.z*1.9);vec3 side=normalize(vec3(viewMatrix[0][0],viewMatrix[1][0],viewMatrix[2][0]));
        vec3 w=at.xyz+side*position.x*at.w+vec3(0.,position.y*at.w*1.75*(.55+.45*force.x),0.);gl_Position=projectionMatrix*viewMatrix*vec4(w,1.);}`,
    fragmentShader:`uniform float time;uniform vec3 low,high;varying vec2 vUv,vF;varying float vS;${NOISE}
      void main(){
        vec2 p=vUv-vec2(.5,0.);float t=time*1.5+vS*40.;
        float n=fbm(vec2(p.x*4.5+vS*9.,p.y*3.1-t*1.6)),m=noise(vec2(p.x*9.,p.y*7.-t*3.));
        p.x+=(n-.5)*.34*p.y*1.6;
        float body=1.-smoothstep(.0,.36*(1.-p.y*.82)+.02,abs(p.x)*(1.+.35*m));
        float a=body*smoothstep(1.,.25,p.y+(n-.45)*.9)*smoothstep(0.,.08,vUv.y);
        vec3 tone=mix(low,high,smoothstep(.35,.95,a*(1.15-p.y)));
        if(vF.y>.5)tone=vF.y>1.5?vec3(1.,.12,.2):vec3(.25,1.,.45);
        tone.b*=.75;gl_FragColor=vec4(tone*a*(1.+.9*a)*vF.x,1.);}`}),most)
  mesh.frustumCulled = false
  mesh.renderOrder = 4
  scene.add(mesh)
  let n = 0
  return {
    begin(){ n = 0 },
    add(x,y,z,size,strength=1,hue=0){ if(n>=most||strength<.01) return; data.set([x,y,z,size],n*4); power.set([strength,hue],n*2); n++ },
    done(){ mesh.count = n; shape.attributes.at.needsUpdate = shape.attributes.force.needsUpdate = true },
    tone(low,high){ tones.low.value.set(low); tones.high.value.set(high) }
  }
}

/** Circles of runes on the ground: below altars, wells and spells. */
export function createCircles(scene,most=24){
  const shape = new T.PlaneGeometry(2,2).rotateX(-pi/2), data = new Float32Array(most*4), tint = new Float32Array(most*4)
  shape.setAttribute('at',new T.InstancedBufferAttribute(data,4)); shape.setAttribute('tint',new T.InstancedBufferAttribute(tint,4))
  const mesh = new T.InstancedMesh(shape,new T.ShaderMaterial({transparent:true,depthWrite:false,blending:T.AdditiveBlending,uniforms:glow,
    vertexShader:'attribute vec4 at,tint;varying vec2 vP;varying vec4 vT;varying float vS;void main(){vP=position.xz;vT=tint;vS=at.y;vec3 w=vec3(at.x,.04,at.z)+position*at.w;gl_Position=projectionMatrix*viewMatrix*vec4(w,1.);}',
    fragmentShader:`uniform float time;varying vec2 vP;varying vec4 vT;varying float vS;${NOISE}
      float ring(float r,float at,float w){return smoothstep(w,0.,abs(r-at));}
      void main(){
        float r=length(vP),a=atan(vP.y,vP.x),l=0.;
        if(r>1.)discard;
        if(vS<.5){ // runes between two rings and a star
          l=ring(r,.96,.022)+ring(r,.74,.016)+.5*ring(r,.38,.014);
          float k=(a+time*.12)/6.2832*26.;vec2 q=vec2(fract(k)*4.,(r-.76)/.18*5.);float glyph=step(.5,hash(floor(q)+floor(k)*7.3))*step(0.,q.y)*step(q.y,5.)*step(.35,q.x)*step(q.x,3.6);l+=glyph*.75;
          for(int i=0;i<5;i++){float b=float(i)*2.5133-time*.07;vec2 u=vec2(cos(b),sin(b))*.74,v=vec2(cos(b+2.5133),sin(b+2.5133))*.74,d=v-u;float h=clamp(dot(vP-u,d)/dot(d,d),0.,1.);l+=smoothstep(.016,.0,length(vP-u-d*h))*.7;}
          l+=.10*(1.-r);
        }else if(vS<1.5){ // a wave that runs outwards
          l=ring(r,.93,.09)*(.7+.6*noise(vec2(a*9.,time*6.)))+.25*smoothstep(.2,.95,r);
        }else if(vS<2.5){ // a well: a whirl that sinks
          float w=a+log(r+.06)*2.4+time*1.1;l=(.45+.55*sin(w*3.))*smoothstep(1.,.5,r)*(.35+.9*fbm(vP*4.+time*.2))+ring(r,.9,.05);l*=1.1;
        }else{ // a mark below somebody
          l=ring(r,.86,.075);
        }
        gl_FragColor=vec4(vT.rgb*vT.rgb*l*vT.a,1.);}`}),most)
  mesh.frustumCulled = false
  mesh.renderOrder = 2
  scene.add(mesh)
  let n = 0
  const c = new T.Color()
  return {
    begin(){ n = 0 },
    /** kind: 0 runes, 1 wave, 2 well, 3 mark */
    add(x,z,size,color,strength=1,kind=0){ if(n>=most) return; c.set(color); data.set([x,kind,z,size],n*4); tint.set([c.r,c.g,c.b,strength],n*4); n++ },
    done(){ mesh.count = n; shape.attributes.at.needsUpdate = shape.attributes.tint.needsUpdate = true }
  }
}

/** Sparks, smoke, embers and blood: one cloud of points for everything. */
export function createMotes(scene,most=900){
  const list = Array.from({length:most},()=>({life:0})), shape = new T.BufferGeometry(), at = new Float32Array(most*3), tint = new Float32Array(most*4), look = new Float32Array(most*2)
  shape.setAttribute('position',new T.BufferAttribute(at,3)); shape.setAttribute('tint',new T.BufferAttribute(tint,4)); shape.setAttribute('look',new T.BufferAttribute(look,2))
  const high = {value:700}
  const mesh = new T.Points(shape,new T.ShaderMaterial({transparent:true,depthWrite:false,premultipliedAlpha:true,uniforms:{high},
    vertexShader:`attribute vec4 tint;attribute vec2 look;uniform float high;varying vec4 vT;varying float vH;
      void main(){vT=tint;vH=look.y;vec4 v=viewMatrix*vec4(position,1.);gl_Position=projectionMatrix*v;gl_PointSize=clamp(look.x*high*projectionMatrix[1][1]*.5/max(-v.z,.1),0.,400.);}`,
    fragmentShader:`varying vec4 vT;varying float vH;void main(){float d=length(gl_PointCoord-.5)*2.;float a=vT.a*mix(pow(max(0.,1.-d),1.5),smoothstep(1.,.15,d),vH);gl_FragColor=vec4(vT.rgb*a,a*(1.-vH));}`}))
  mesh.frustumCulled = false
  mesh.renderOrder = 5
  scene.add(mesh)
  let next = 0
  const c = new T.Color()
  return {
    high,mesh,
    add(x,y,z,color,{life=1,size=.2,grow=0,a=1,hot=1,vx=0,vy=0,vz=0,drop=0,drag=0}={}){ c.set(color); Object.assign(list[next++%most],{life,all:life,x,y,z,vx,vy,vz,r:c.r,g:c.g,b:c.b,a,size,grow,hot,drop,drag}) },
    burst(x,y,z,color,count,speed,more={}){ for(let i=0;i<count;i++){ const a = Math.random()*6.28, v = speed*(.25+Math.random()*.9); this.add(x,y,z,color,{life:.3+Math.random()*.55,size:.11+Math.random()*.1,a:2.4,vx:Math.cos(a)*v,vz:Math.sin(a)*v,vy:Math.random()*speed*.9,drop:11,...more}) } },
    move(dt){
      list.forEach((p,i)=>{
        if(p.life<=0){ look[i*2] = 0; return }
        p.life -= dt
        p.vy -= p.drop*dt
        const slow = Math.exp(-p.drag*dt); p.vx *= slow; p.vz *= slow; p.vy *= slow
        p.x += p.vx*dt; p.y += p.vy*dt; p.z += p.vz*dt
        if(p.y<.04&&p.drop){ p.y = .04; p.vy *= -.35; p.vx *= .6; p.vz *= .6 }
        p.size += p.grow*dt
        const q = Math.max(0,p.life/p.all), fade = p.hot?q:Math.min(1,q*2)*Math.min(1,(1-q)*6)
        at[i*3] = p.x; at[i*3+1] = p.y; at[i*3+2] = p.z
        const k = p.hot?2:1
        tint[i*4] = p.r*k; tint[i*4+1] = p.g*k; tint[i*4+2] = p.b*k; tint[i*4+3] = p.a*fade
        look[i*2] = p.life>0?p.size:0; look[i*2+1] = p.hot
      })
      for(const name of ['position','tint','look']) shape.attributes[name].needsUpdate = true
    }
  }
}

const IRON = '#3b3a40', DARK = '#26252b', STONE = '#8d8478', PALE = '#a59b8c'
const lathe = (list,sides=8) => list.map(([y,h,r0,r1,paint=STONE])=>[new T.CylinderGeometry(r1,r0,h,sides),paint,0,y+h/2,0,0,pi/sides])
/** The building blocks of a floor. They are made once and placed anew for every dungeon. */
export function createHalls(scene){
  const group = new T.Group(), place = new T.Object3D()
  scene.add(group)
  const plain = partsMaterial(), clear = partsMaterial({clear:true}), floor = new T.Mesh(new T.PlaneGeometry(SIZE,SIZE).rotateX(-pi/2).translate(SIZE/2,0,SIZE/2),floorMaterial()), walls = wallMaterial()
  floor.frustumCulled = false
  scene.add(floor)
  const unit = cuboid(1,1,1).translate(0,.5,0)
  const shapes = {
    pillar:join([...lathe([[0,.34,.98,.98],[.34,.2,.92,.74],[.54,3.5,.56,.5,PALE],[4.04,.22,.52,.78],[4.26,.4,.94,.98]]),...[0,1,2,3].map(i=>[new T.CylinderGeometry(.13,.15,3.5,6),STONE,Math.cos(i*pi/2+pi/4)*.56,2.3,Math.sin(i*pi/2+pi/4)*.56]),
      ...[1.6,3].map(y=>[new T.TorusGeometry(.66,.06,5,16),IRON,0,y,0,pi/2])]),
    // A rack that became a coffin: an iron body with a pointed lid, and lights that never went out
    coffin:join([[cuboid(1.3,.2,1.3),STONE,0,.1,0],[cuboid(1.12,2.05,1),DARK,0,1.2,0],[cuboid(.12,2.15,1.1),IRON,-.58,1.24,0],[cuboid(.12,2.15,1.1),IRON,.58,1.24,0],
      [new T.ConeGeometry(.86,.72,4),IRON,0,2.62,0,0,pi/4],[cuboid(.07,.5,.07),PALE,0,3.12,0],[cuboid(.3,.07,.07),PALE,0,3.16,0],
      ...[0,1,2,3,4,5].flatMap(i=>[[cuboid(.94,.22,.05),i%2?'#1b1b20':'#232329',0,.5+i*.29,.5],[cuboid(.05,.05,.03),{color:i%3?'#35ff9a':'#ff6a2a',power:2.3},-.34,.5+i*.29,.54],[cuboid(.05,.05,.03),{color:'#35ff9a',power:1.6},-.24,.5+i*.29,.54]])]),
    brazier:join([...[0,1,2].map(i=>[cuboid(.07,1.15,.07),IRON,Math.cos(i*2.1)*.3,.5,Math.sin(i*2.1)*.3,Math.sin(i*2.1)*-.3,0,Math.cos(i*2.1)*.3]),[new T.CylinderGeometry(.52,.24,.34,10),IRON,0,1.06],[new T.TorusGeometry(.5,.05,5,16),PALE,0,1.24,0,pi/2],
      ...[0,1,2,3,4].map(i=>[new T.IcosahedronGeometry(.17,0),{color:'#ff5a14',power:1.5},Math.cos(i*1.3)*.2,1.22,Math.sin(i*1.3)*.2])]),
    candle:join([[new T.CylinderGeometry(.09,.11,.34,7),'#c9b892',0,.17],[new T.CylinderGeometry(.07,.09,.52,7),'#d6c7a2',.2,.26,.08],[new T.CylinderGeometry(.08,.1,.2,7),'#bda982',-.08,.1,.2],[new T.CylinderGeometry(.34,.38,.05,10),'#8d8066',.05,.02,.06],
      ...[[0,.39,0],[.2,.57,.08],[-.08,.25,.2]].map(([x,y,z])=>[new T.ConeGeometry(.035,.12,6),{color:'#ffb050',power:3.4},x,y,z])]),
    // Dead disks in a heap
    pile:join(Array.from({length:9},(_,i)=>{ const a = i*2.4, r = .1+.09*i; return [i%3?cuboid(.42,.11,.3):new T.CylinderGeometry(.17,.17,.05,14),i%3?'#55545c':'#a9adb5',Math.cos(a)*r,.07+(9-i)*.032,Math.sin(a)*r,(i%4-1.5)*.16,a,(i%3-1)*.24] })),
    altar:join([...lathe([[0,.22,1.5,1.42],[.22,.2,1.24,1.18],[.42,.62,.78,.66,PALE],[1.04,.2,.72,1.02]]),[new T.OctahedronGeometry(.34),{color:'#5fe8ff',power:1.9},0,1.86],...[0,1,2,3].map(i=>[cuboid(.1,.72,.1),IRON,Math.cos(i*pi/2)*.72,1.5,Math.sin(i*pi/2)*.72,Math.sin(i*pi/2)*.35,0,-Math.cos(i*pi/2)*.35])]),
    well:join([...Array.from({length:12},(_,i)=>[cuboid(.7,.34,.42),i%2?STONE:PALE,Math.cos(i*pi/6)*1.5,.14,Math.sin(i*pi/6)*1.5,0,-i*pi/6+pi/2,0]),...[0,1,2,3].map(i=>[new T.ConeGeometry(.2,1.1,5),DARK,Math.cos(i*pi/2+.4)*1.72,.5,Math.sin(i*pi/2+.4)*1.72])]),
    banner:join([[cuboid(1.5,.08,.08),IRON,0,3.5,.16],[cuboid(1.24,1.9,.03),'#7a1f1c',0,2.52,.14],[cuboid(.07,1.9,.035),'#b08a3c',-.52,2.52,.145],[cuboid(.07,1.9,.035),'#b08a3c',.52,2.52,.145],...[-1,0,1].map(i=>[new T.ConeGeometry(.21,.4,4),'#7a1f1c',i*.41,1.4,.14,pi,pi/4,0]),
      // The sign of our order: a shield of bricks
      ...[[0,2.95,.5],[-.14,2.76,.24],[.14,2.76,.24],[0,2.57,.42],[0,2.38,.22]].map(([x,y,w])=>[cuboid(w,.15,.02),'#d8b25a',x,y,.165])]),
    chain:join([...Array.from({length:9},(_,i)=>[new T.TorusGeometry(.085,.022,4,8),IRON,0,i*.15,0,0,i%2?pi/2:0]),[new T.TorusGeometry(.16,.035,5,10,4.4),PALE,0,-.2,0]]),
    arch:join([[cuboid(.9,4.3,.9),STONE,-3.02,2.15],[cuboid(.9,4.3,.9),STONE,3.02,2.15],[cuboid(1.1,.4,1.1),PALE,-3.02,.2],[cuboid(1.1,.4,1.1),PALE,3.02,.2],[cuboid(6.9,.6,.8),STONE,0,4.5],[new T.ConeGeometry(.5,1,4),IRON,-3.02,5.1,0,0,pi/4],[new T.ConeGeometry(.5,1,4),IRON,3.02,5.1,0,0,pi/4],[cuboid(5.2,.06,.5),{color:'#ff7a2a',power:1.2},0,.03]])
  }
  let made = []
  function put(shape,material,list){
    if(!list.length) return
    const mesh = new T.InstancedMesh(shape,material,list.length)
    list.forEach(([x,y,z,turn=0,size=1,high=size],i)=>{ place.position.set(x,y,z); place.rotation.set(0,turn,0); place.scale.set(size,high,size); place.updateMatrix(); mesh.setMatrixAt(i,place.matrix) })
    mesh.frustumCulled = false
    group.add(mesh); made.push(mesh)
    return mesh
  }
  function build(dungeon,look){
    for(const mesh of made){ group.remove(mesh); mesh.dispose() }
    made = []
    const light = dungeon.bake(look.light), half = new Uint16Array(light.length)
    for(let i=0;i<light.length;i++) half[i] = T.DataUtils.toHalfFloat(light[i])
    glow.soil.value?.dispose()
    const map = new T.DataTexture(half,TEX,TEX,undefined,T.HalfFloatType)
    map.minFilter = map.magFilter = T.LinearFilter
    map.needsUpdate = true
    glow.soil.value = map
    glow.kind.value = look.kind; glow.stoneA.value.set(look.stone[0]); glow.stoneB.value.set(look.stone[1]); glow.vein.value.set(look.vein[0]); glow.veins.value = look.vein[1]
    glow.gloss.value = look.gloss; glow.ambient.value.set(look.ambient); glow.haze.value.set(look.haze)
    // Walls in front of a room are low, so nobody has to look around them.
    const {isOpen} = dungeon, blocks = []
    for(let z=1;z<SIZE-1;z++) for(let x=1;x<SIZE-1;x++){
      if(isOpen(x,z)) continue
      let near = false
      for(let a=-1;a<=1&&!near;a++) for(let b=-1;b<=1;b++) if(isOpen(x+a,z+b)){ near = true; break }
      if(!near) continue
      const front = [1,2,3,4,5].some(k=>isOpen(x,z-k))
      blocks.push([x+.5,0,z+.5,0,1,front?.55:4.6])
    }
    put(unit,walls,blocks)
    const rand = seeded(99)
    put(shapes.pillar,clear,dungeon.pillars.map(([x,z])=>[x,0,z]))
    put(shapes.coffin,clear,dungeon.coffins.map(([x,z,turn,s])=>[x,0,z,turn+(s-.5)*.12,.95+s*.12]))
    put(shapes.brazier,plain,dungeon.fires.map(([x,z])=>[x,0,z,rand()*6]))
    put(shapes.candle,plain,dungeon.candles.map(([x,z,s])=>[x,0,z,s*6,.8+s*.5]))
    put(shapes.pile,plain,dungeon.piles.map(([x,z,s])=>[x,0,z,s*6,.8+s*.6]))
    put(shapes.altar,plain,dungeon.rooms.map(r=>[r.altar.x,0,r.altar.z]))
    put(shapes.well,plain,dungeon.rooms.filter(r=>r.well).map(r=>[r.well.x,0,r.well.z]))
    put(shapes.banner,plain,dungeon.banners.map(([x,z])=>[x,0,z]))
    put(shapes.chain,clear,dungeon.chains.map(([x,z,y])=>[x,y+1.4,z]))
    put(shapes.arch,clear,dungeon.gates.flatMap(g=>g.ends.map(e=>[e.x,0,e.z,g.dx?pi/2:0])))
  }
  return {build,floor,group,clear,plain}
}
