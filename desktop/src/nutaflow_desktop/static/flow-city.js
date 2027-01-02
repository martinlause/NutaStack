// The city of the drive in NutaFlow 3D: an island at night with gothic towers, wet streets and a signal in the clouds.
// Everything is made in code. flow-map.js says where the streets lie, this file builds the houses, bridges and tunnels on it.
import * as T from './three.min.js'
import { shopBoards, bladeBoards, posterBoards, bladeTone, SHOPS } from './flow-signs.js'
import { createMap, SPAN, LANES, LIFT, HALF } from './flow-map.js'

const clamp = (v,lo,hi) => Math.max(lo,Math.min(v,hi))
const smooth = v => { v = clamp(v,0,1); return v*v*(3-2*v) }
const mix = (a,b,q) => a+(b-a)*q
const mono = '"Red Hat Mono",ui-monospace,Menlo,monospace'
const SHOPTONES = SHOPS.map(([,back,ink])=>parseInt(back.slice(1,3),16)>150||parseInt(back.slice(3,5),16)>100?back:ink)
export const TONE = ['#ffb03a','#b4c4d0','#39d8ff']   // over the ramp, straight on, through the underpass

/* Shaders. All of them share the lights of the city, which lie in a map of the ground and need no light objects. */

export const lights = {
  time:{value:0},flash:{value:0},power:{value:0},wet:{value:1},
  carPos:{value:new T.Vector3()},carDir:{value:new T.Vector3(0,0,-1)},beam:{value:1},
  glow:{value:new T.Color()},siren:{value:new T.Vector4(0,-99,0,0)},sirenColor:{value:new T.Color()},
  moon:{value:new T.Vector3(-.5,.42,-.76).normalize()},
  // Per place: distance to the edge of the street, place across it, light of lanterns, distance to a junction
  plan:{value:null},
  // Per place: metres along the street, openings, land, light of neon signs
  soil:{value:null},
  // The mood of a level: light from the sky, haze, clouds, what is switched on, and what falls from above
  sunCol:{value:new T.Color()},skyAmb:{value:new T.Color()},hazeLow:{value:new T.Color()},hazeHigh:{value:new T.Color()},
  skyTop:{value:new T.Color()},skyLow:{value:new T.Color()},cloudCol:{value:new T.Color()},halo:{value:new T.Color()},
  dense:{value:1},cover:{value:0},orb:{value:0},lampOn:{value:1},neonOn:{value:1},rooms:{value:1},shaft:{value:1},
  snow:{value:0},canyon:{value:0},
  // The colour of the lanterns, and the line of light along the kerb
  lampCol:{value:new T.Color()},kerb:{value:0},kerbCol:{value:new T.Color()},
  // During a blackout the power comes back in circles: x, z, reach
  grid:{value:0},cells:{value:Array.from({length:6},()=>new T.Vector3())}
}
/** What the levels look like. Colours above 1 are what the bloom picks up. `scene` is the light for cars and iron. */
export const MOODS = {
  night:{daemon:true,lamp:['#c9dcff',.8],kerb:['#22e6d2',1],sun:['#aec8f9',1],from:[-.5,.42,-.76],sky:['#7c83b4',1.1],low:['#4a4a78',1],high:['#2b3358',1],top:['#1c2244',1],rim:['#4a4470',1],cloud:['#5c4f78',1],halo:['#899cb4',1],
    dense:1,cover:0,orb:0,lamps:1,neon:1,rooms:1,shaft:1,wet:1,rain:1,snow:0,canyon:0,storm:18,beam:1,exposure:1.15,
    scene:{hemi:['#98a6dc','#2a2438',1],moon:['#a9bcff',1.2],env:1,fog:'#1c1e38'},grade:[[.96,.99,1.08],[1.04,1,.97],1.08]},
  fog:{lamp:['#ffc98f',.8],kerb:['#3ce0d8',1],sun:['#9fc3c0',.5],from:[.3,.7,-.5],sky:['#6d8f94',1],low:['#5d7470',1],high:['#50666c',1],top:['#2f4147',1],rim:['#5d706f',1],cloud:['#40555a',1],halo:['#9ab0a8',.5],
    dense:4.6,cover:.5,orb:0,lamps:1.25,neon:1.2,rooms:.8,shaft:2.6,wet:.8,rain:0,snow:0,canyon:0,storm:0,beam:1.1,exposure:1.2,
    scene:{hemi:['#8fb0b4','#2c3630',1],moon:['#a9cfd0',.6],env:.8,fog:'#3b4d4e'},grade:[[.92,1.04,1.04],[1.05,1.01,.9],.9]},
  gold:{lamp:['#ffb46e',.9],kerb:['#ff9a4a',.35],sun:['#ffb067',4.6],from:[-.74,.2,-.64],sky:['#a79fc4',1.5],low:['#dd9c70',1],high:['#a58ba6',1],top:['#54669f',1],rim:['#f7ab6c',1],cloud:['#ff9d86',1],halo:['#ffb562',1.6],
    dense:.85,cover:-.1,orb:1,lamps:.55,neon:.75,rooms:.8,shaft:.3,wet:.16,rain:0,snow:0,canyon:1,storm:0,beam:.3,exposure:1.02,
    scene:{hemi:['#c3b6d8','#6a4a3a',1.5],moon:['#ffb877',3.2],env:1.7,fog:'#8a6a66'},grade:[[.98,.98,1.07],[1.07,1.,.9],1.08]},
  snow:{lamp:['#ffdcae',.85],kerb:['#39d8ff',.9],sun:['#b5cdf5',1.35],from:[.42,.6,-.68],sky:['#8fa9cf',1.25],low:['#7d8ba3',1],high:['#5f7190',1],top:['#33435d',1],rim:['#76869f',1],cloud:['#6d7d99',1],halo:['#c2d3ee',.7],
    dense:2.1,cover:.35,orb:0,lamps:.62,neon:.9,rooms:1.1,shaft:1.6,wet:.42,rain:0,snow:1,canyon:0,storm:0,beam:.6,exposure:.86,
    scene:{hemi:['#b9cdf0','#66748c',1.25],moon:['#cfe0ff',1.3],env:1.1,fog:'#4a5870'},grade:[[.94,1,1.09],[1.04,1,.95],.96]},
  blackout:{daemon:true,lamp:['#ffd0b0',.9],kerb:['#ff3d6e',1],sun:['#8c8fd8',.55],from:[-.5,.42,-.76],sky:['#5a5c86',.72],low:['#4a2630',1],high:['#2a2036',1],top:['#1a1626',1],rim:['#5e2a2f',1],cloud:['#6b3440',1],halo:['#a05058',.8],
    dense:1.15,cover:.16,orb:0,lamps:.03,neon:.05,rooms:.05,shaft:1,wet:1,rain:.7,snow:0,canyon:0,storm:5,beam:1.35,exposure:1.2,grid:1,
    scene:{hemi:['#7f80b4','#2a1216',.6],moon:['#9a9cf0',.75],env:.55,fog:'#150d12'},grade:[[1.02,.96,1.1],[1.08,.98,.92],1.05]}
}
const NOISE = `
  float hash(vec2 p){p=fract(p*vec2(.1031,.1130));p+=dot(p,p.yx+33.33);return fract((p.x+p.y)*p.x*57.31);}
  float noise(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);
    return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),mix(hash(i+vec2(0,1)),hash(i+vec2(1,1)),f.x),f.y);}
  float fbm(vec2 p){float s=0.,a=.5;for(int i=0;i<4;i++){s+=a*noise(p);p=p*2.03+17.;a*=.5;}return s;}`
export const LIGHTS = `${NOISE}
  uniform float time,flash,power,beam,wet,dense,cover,orb,lampOn,neonOn,rooms,shaft,snow,canyon,grid; uniform vec3 carPos,carDir,glow,sirenColor,moon; uniform vec4 siren;
  uniform vec3 lampCol,kerbCol; uniform float kerb; uniform vec3 sunCol,skyAmb,hazeLow,hazeHigh,skyTop,skyLow,cloudCol,halo; uniform vec3 cells[6];
  uniform sampler2D plan,soil;
  vec2 spot(vec3 w){return w.xz/920.+.5;}
  // How much of the power is on. After a blackout it comes back around every firewall that has opened.
  float live(vec3 w,float on){
    if(grid<.5) return on;
    float back=0.;
    for(int i=0;i<6;i++){float d=distance(w.xz,cells[i].xy);back=max(back,smoothstep(cells[i].z,cells[i].z*.8,d)*step(1.,cells[i].z)*(1.+1.6*smoothstep(26.,0.,cells[i].z-d)));}
    return max(on,back);
  }
  // A low sun only reaches the upper floors, and the streets that lie in its direction.
  float sunlit(vec3 w){
    if(canyon<.5) return 1.;
    vec2 way=normalize(moon.xz);float along=dot(w.xz,way),line=dot(w.xz,vec2(-way.y,way.x));
    float gap=smoothstep(.5,.6,noise(vec2(line*.045,along*.006)))*smoothstep(-2.,-1.,w.y);
    return max(smoothstep(9.,34.,w.y+9.*noise(vec2(line*.09,3.))-along*.0),gap*.9);
  }
  vec3 lamps(vec3 w,vec3 n){
    vec2 at=spot(w);float up=max(w.y-6.,0.),low=step(-1.5,w.y);
    float l=texture2D(plan,at).b,s=texture2D(soil,at).a;
    vec3 sign_=s>0.?vec3(1.,.16,.42)*s:vec3(.08,.62,1.)*-s;
    return (lampCol*l/(1.+up*up*.035)*live(w,lampOn)+sign_*(1.-.62*snow)/(1.+up*up*.012)*live(w,neonOn))*(.55+.45*max(n.y,0.))*low;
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
    float f=1.-exp(-pow(d*.0031*dense,1.3)*(.3+.85*low));
    vec3 h=mix(hazeHigh,hazeLow,low*.75)*(1.+flash*2.5);
    // Towards the sun the haze itself shines.
    h+=halo*orb*.55*pow(max(dot((w-cameraPosition)/max(d,.01),moon),0.),7.);
    return mix(c,h,f);
  }`
export const END = `
  #include <tonemapping_fragment>
  #include <colorspace_fragment>`

// Kinds of masonry: 0 plain stone, 1 gothic windows, 2 narrow bands of windows, 3 iron, 4 shops, 5 slate,
// 6 a tower of glass and panels, 7 a modern shop front, 8 a line of light
function facadeMaterial(){
  return new T.ShaderMaterial({
    uniforms:lights,
    vertexShader:`attribute vec2 style; varying vec3 vPos,vN,vNw,vWorld,vEye; flat varying vec3 vSize; flat varying vec2 vStyle;
      void main(){
        vec4 w=modelMatrix*instanceMatrix*vec4(position,1.);
        vSize=vec3(length(instanceMatrix[0].xyz),length(instanceMatrix[1].xyz),length(instanceMatrix[2].xyz));
        vPos=position*vSize;vN=normal;vNw=normalize(mat3(modelMatrix)*mat3(instanceMatrix)*(normal/(vSize*vSize)));
        vWorld=w.xyz;vStyle=style;
        vEye=(vWorld-cameraPosition)*mat3(instanceMatrix[0].xyz/vSize.x,instanceMatrix[1].xyz/vSize.y,instanceMatrix[2].xyz/vSize.z);
        gl_Position=projectionMatrix*viewMatrix*w;
      }`,
    fragmentShader:`${LIGHTS} varying vec3 vPos,vN,vNw,vWorld,vEye; flat varying vec3 vSize; flat varying vec2 vStyle;
      // A shop of our time: shelves full of bright goods, tubes on the ceiling, a shining floor and customers
      vec3 arcade(vec3 o,vec3 ray,vec3 size,vec2 id,vec3 lampC,vec3 t,float q,vec3 h){
        float who=hash(id+11.);vec3 trade=.5+.5*cos(6.283*(who+vec3(0.,.33,.67))),c;
        float tubes=.35+.9*exp(-abs(fract(h.x/2.2)-.5)*2.5);
        if(q==t.y){
          if(ray.y<0.) c=vec3(.3,.31,.34)*(.55+.45*step(.5,fract(h.x*.8+floor(h.z*1.25)*.5)))*.8;
          else c=vec3(.16)+vec3(3.)*step(abs(fract(h.x/2.2)-.5),.05)*step(.12,fract(h.z*.45));
        }else{
          float u=q==t.z?h.x:h.z+7.;vec2 b=vec2(u*5.2,h.y*2.3),k=floor(b),f=fract(b);
          vec3 good=.5+.5*cos(6.283*(hash(vec2(floor(k.x/3.),k.y)+id)+vec3(0.,.33,.67)));good=mix(good,vec3(.55,.5,.46),.5+.3*hash(k+5.));
          float full=step(.08,f.x)*step(f.x,.92)*step(f.y,.45+.4*hash(k+2.))*step(h.y,2.75);
          c=mix(vec3(.04,.045,.06),good*(.35+.45*hash(k+7.)),full)+lampC*.34*smoothstep(.9,1.,f.y)*step(h.y,2.9);
          if(who<.38){
            // A kitchen instead: wood, a board with the menu, small lanterns
            c=vec3(.34,.17,.08)*(.6+.5*step(.12,fract(u*1.6)))*(.7+.4*step(1.1,h.y));
            vec2 m=vec2(fract(u/1.5)-.5,h.y-2.2);
            c=mix(c,vec3(.95,.86,.62)*(.5+.5*step(.3,fract(m.y*9.))),step(abs(m.x),.3)*step(abs(m.y),.42));
            c+=vec3(2.6,.7,.2)*smoothstep(.17,.13,length(vec2((fract(u/1.1)-.5)*1.1,(h.y-3.25)*.8)));
          }else if(who<.58){
            // A bar: dark, bottles in front of a shining wall
            c=vec3(.03,.02,.045)+trade*trade*(.9*smoothstep(.0,.9,fract(h.y*1.1))*step(1.,h.y)*step(h.y,2.8));
            c*=1.-.75*step(.3,f.x)*step(f.x,.7)*step(f.y,.75)*step(h.y,2.6)*step(1.,h.y);
          }
          // Above the shelves runs a band in the colour of the shop.
          c=mix(c,trade*.9,step(3.,h.y));
        }
        c*=lampC*tubes*1.15/(1.+.02*h.z*h.z);
        // A counter, and somebody in front of it
        float bar=size.z*.42/ray.z;
        if(bar<q){ vec2 m=(o+ray*bar).xy;float in_=step(abs(m.x-size.x*(.25+.5*who)),1.1)*step(m.y,1.05);c=mix(c,mix(trade*.5,vec3(.9,.95,1.)*1.1,step(.97,m.y)),in_); }
        float far=size.z*.3/ray.z;
        if(far<q&&hash(id+31.)>.3){
          vec2 m=(o+ray*far).xy-vec2(size.x*(.5+.34*sin(time*.2*(.5+who)+who*40.)),0.);
          float body=smoothstep(.02,-.02,abs(m.x)-.25+.09*smoothstep(1.1,1.5,m.y))*step(m.y,1.48);
          c=mix(c,vec3(.03,.03,.045),max(body,smoothstep(.17,.14,length(m-vec2(0.,1.68)))));
        }
        return c;
      }
      // What one sees in a room of this size through the pane at o: walls, a lamp, shelves and somebody who lives there
      vec3 chamber(vec3 o,vec3 ray,vec3 size,vec2 id,vec3 lampC,float shop){
        ray+=vec3(1e-4);
        vec3 t=(step(0.,ray)*size-o)/ray;float q=min(t.x,min(t.y,t.z));
        vec3 h=o+ray*q,lamp=vec3(size.x*.5,min(size.y*.86,4.),size.z*.45);
        float who=hash(id+11.);
        if(shop>1.5) return arcade(o,ray,size,id,lampC,t,q,h);
        vec3 c=mix(vec3(.62,.44,.28),mix(vec3(.3,.42,.46),vec3(.55,.3,.3),step(.72,who)),step(.45,who));
        if(q==t.y) c=ray.y<0.?vec3(.26,.16,.1)*(.7+.5*step(.12,fract(h.x*2.6))):vec3(.72,.68,.62);
        else if(q==t.z){
          // Shelves with books or goods, or a picture
          vec2 b=vec2(h.x*mix(6.,3.4,shop),h.y*mix(2.2,1.7,shop)),k=floor(b);
          float shelf=step(.38,max(hash(id+21.),shop))*step(h.y,2.7),full=step(fract(b.y),.35+.5*hash(k))*step(.1,fract(b.x));
          c=mix(c,mix(c*.25,mix(vec3(.75,.3,.16),mix(vec3(.18,.42,.5),vec3(.85,.7,.35),step(.6,hash(k+5.))),step(.35,hash(k+9.))),full),shelf);
          vec2 f=abs(h.xy-vec2(size.x*(.3+.4*who),2.));c=mix(c,vec3(.1,.07,.05)+.7*step(max(f.x-.42,f.y-.3),0.)*vec3(hash(id),hash(id+3.),.5),(1.-shelf)*step(max(f.x-.48,f.y-.36),0.));
        }
        vec3 d=h-lamp;c*=lampC*(.16+2.1/(1.+dot(d,d)*.42));
        // Somebody walks up and down between us and the wall.
        float far=size.z*.5/ray.z;
        if(far<q&&hash(id+31.)>.45){
          vec2 m=(o+ray*far).xy-vec2(size.x*(.5+.32*sin(time*.23*(.5+who)+who*40.)),0.);
          float body=smoothstep(.02,-.02,abs(m.x)-.25+.09*smoothstep(1.1,1.5,m.y))*step(m.y,1.48);
          c=mix(c,vec3(.035,.026,.03),max(body,smoothstep(.17,.14,length(m-vec2(0.,1.68)))));
        }
        // The lamp itself hangs in the room.
        vec3 l=lamp-o;float at=dot(l,ray),miss=length(l-ray*at);
        return c+lampC*(5.*smoothstep(.17,.13,miss)+.35*exp(-miss*2.6));
      }
      void main(){
        float kind=floor(vStyle.x+.5),seed=vStyle.y;
        vec3 n=normalize(vNw),face=floor(n+.5),light=vec3(0.);
        bool side=abs(vN.x)>.5;
        float span=side?vSize.z:vSize.x;
        vec2 p=vec2(side?vPos.z:vPos.x,vPos.y+vSize.y*.5);
        vec3 c=mix(vec3(.062,.068,.084),vec3(.105,.088,.074),hash(vec2(seed*91.,3.)))*(.6+.7*fbm(vWorld.xz*.35+vWorld.y*.4));
        float upright=step(abs(n.y),.5);
        if(kind==3.) c=vec3(.05,.055,.065);
        if(kind>5.5) c=mix(vec3(.05,.056,.082),vec3(.082,.076,.1),hash(vec2(seed*71.,5.)))*(.8+.3*noise(vec2(p.x*.7+seed*9.,p.y*.05)));
        vec3 trade=.5+.5*cos(6.283*(hash(vec2(seed*33.,1.))+vec3(0.,.33,.67)));
        if(kind==5.) c=vec3(.045,.06,.075)*(.7+.6*step(.5,fract(p.y*1.4)));
        float white=snow*smoothstep(.22,.5,n.y+.35*(noise(vWorld.xz*.9+vWorld.y*.3)-.5));
        c=mix(c,vec3(.55,.6,.7),white*.92);
        if(upright>.5&&kind!=3.&&kind<5.){
          // Courses of stone, and soot that the rain has washed down
          float close=smoothstep(60.,15.,distance(vWorld,cameraPosition)),row=floor(p.y/.9);
          vec2 q=vec2(p.x/2.1+.5*mod(row,2.),p.y/.9);
          c*=mix(1.,(.72+.5*hash(floor(q)+seed*50.))*(.6+.4*smoothstep(0.,.05,fract(q.y))*smoothstep(0.,.025,fract(q.x))),close);
          c*=.62+.5*noise(vec2(p.x*1.6+seed*40.,p.y*.12));
        }
        if(upright>.5&&kind>5.5&&kind<7.5){
          bool shop=kind==7.;
          float high=shop?vSize.y:3.5,bays=max(1.,floor(span/(shop?6.2:2.7))),u=(p.x/span+.5)*bays,v=p.y/high;
          vec2 id=vec2(floor(u),floor(v))+floor(seed*997.)+(side?41.:0.)+dot(face,vec3(7.,0.,13.));
          float fx=abs(fract(u)-.5),fy=fract(v),blur=max(fwidth(u),fwidth(v));
          // One tenant has several windows side by side.
          vec2 flat_=shop?id:vec2(floor(u/3.),floor(v))+floor(seed*997.)+(side?41.:0.)+dot(face,vec3(7.,0.,13.));
          float open=shop?smoothstep(.478,.468,fx)*smoothstep(.05,.06,fy)*smoothstep(.625,.615,fy):smoothstep(.46,.445,fx)*smoothstep(.24,.27,fy)*smoothstep(.93,.9,fy);
          // Panels with dark joints, a bright edge on every ceiling
          c*=(.72+.4*hash(vec2(floor(u*2.),floor(v*2.))+seed*9.))*(.55+.45*smoothstep(.0,.03,abs(fract(u*2.)-.5)*.5));
          if(!shop) c+=vec3(.03,.034,.05)*smoothstep(.05,.02,fy);
          float bars=shop?smoothstep(.004,.012,abs(fract(u*3.)-.5)*.33)*smoothstep(.004,.012,abs(fy-.5)):smoothstep(.01,.03,fx);
          float chance=shop?.94:.34+.2*step(.55,hash(vec2(seed*17.,floor(v/5.))));
          float who=hash(flat_),there=live(vWorld,rooms),on=step(who,chance*min(1.4,rooms+grid)+power*.6)*(grid>.5?min(there,1.6):1.);
          float tone=hash(flat_+9.);
          vec3 lampC=shop?mix(vec3(1.,.82,.58),vec3(.78,.94,1.),step(.45,tone)):tone<.4?vec3(1.,.66,.34):tone<.75?vec3(.86,.9,1.):tone<.9?vec3(.35,.8,.95):vec3(.85,.35,.8);
          float things=smoothstep(.35,.6,noise(vec2(fract(u)*4.+hash(id)*30.,fy*5.))+fy*.55-.12)*.7+.3;
          float blind=mix(1.,.5+.25*step(.5,fract(fy*18.)),step(.66,hash(id+2.))*step(hash(id+6.),fy));
          vec3 inside=lampC*(.3+.7*hash(id+5.))*(.35+.9*fy)*things*(shop?1.5:.95*blind);
          float dist=distance(vWorld,cameraPosition);
          if(dist<78.&&on*open>.01){
            vec3 size=vec3(span/bays,shop?vSize.y*.72:high,shop?6.5:4.5);
            vec3 ray=normalize(vec3(side?vEye.z:vEye.x,vEye.y,abs(side?vEye.x:vEye.z)+.02));
            inside=mix(inside,chamber(vec3(fract(u)*size.x,fy*high,0.),ray,size,id,lampC*(shop?1.25:.6),shop?2.:0.)*(shop?.95:.8*blind),smoothstep(78.,48.,dist));
          }
          vec3 view=normalize(vWorld-cameraPosition),back=reflect(view,normalize(n+(hash(id+4.)-.5)*.03));
          float fres=pow(1.-abs(dot(view,n)),3.);
          vec3 glass=vec3(.01,.014,.028)+flash*.12+mix(skyLow,skyTop,clamp(back.y*2.,0.,1.))*(.16+.7*fres)+lamps(vWorld,vec3(0.,1.,0.))*fres*.5+sunCol*orb*.5*pow(max(dot(back,moon),0.),30.)*sunlit(vWorld);
          c=mix(mix(c,glass,open),mix(c,glass,.6),smoothstep(.3,.8,blur));
          light=mix(inside*on*open*mix(.2,1.,bars),lampC*.14*(chance*there+power*.6)*step(.3,hash(floor(flat_*.5))),smoothstep(.3,.8,blur));
          if(shop){
            // A lit frieze above the windows, and a line of light below the ceiling
            float panel=smoothstep(.485,.475,fx)*smoothstep(.66,.67,fy)*smoothstep(.95,.94,fy);
            vec3 own=.5+.5*cos(6.283*(hash(id+14.)+vec3(0.,.33,.67)));
            c=mix(c,vec3(.03,.032,.045)*(.6+.8*step(.5,fract(p.x*3.))),panel*.8);light+=panel*own*own*.1*min(1.5,live(vWorld,neonOn));
            light+=vec3(.9,.95,1.)*smoothstep(.012,.0,abs(fy-.64))*1.3*min(1.5,live(vWorld,neonOn));
          }else{
            // Some towers carry a line of light along their edges.
            float edge=span*.5-abs(p.x),line=smoothstep(.2,.1,abs(edge-.34))*step(.5,hash(vec2(seed*7.,2.)));
            light+=line*trade*trade*1.5*min(1.5,live(vWorld,neonOn));
          }
        }
        if(kind==8.) light=mix(vec3(.16,.95,.95),mix(vec3(1.,.25,.6),vec3(1.,.62,.2),step(.66,seed)),step(.33,seed))*1.9*min(1.5,live(vWorld,neonOn));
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
          float who=hash(id),there=live(vWorld,rooms),on=step(who,chance*min(1.4,rooms+grid)+power*.6)*step(.03,hash(id+floor(time*.12+who*9.)))*(grid>.5?min(there,1.6):1.);
          float tone=hash(id+9.);
          vec3 lampC=tone<.7?vec3(1.,.55,.2):tone<.88?vec3(1.,.8,.52):vec3(.4,.8,.95);
          // A room behind the pane: a bright ceiling lamp, furniture in front of the light, now and then a curtain
          vec2 room=vec2(fract(u)*4.+hash(id)*30.,fy*5.);
          float things=smoothstep(.35,.6,noise(room*vec2(1.6,.9))+fy*.55-.12)*.75+.25;
          float curtain=mix(1.,.45+.3*step(.5,fract(fract(u)*17.)),step(.72,hash(id+2.))*smoothstep(.09,.13,fx));
          vec3 inside=lampC*(.3+.9*hash(id+5.))*(.3+1.1*exp(-4.*length(vec2(fx*1.4,fy-.62))))*things*curtain*(shop?1.9:1.45);
          // Close by the room is really there, with everything in it.
          float dist=distance(vWorld,cameraPosition);
          if(dist<78.&&on*open>.01){
            vec3 size=vec3(span/bays,kind==4.&&!shop?vSize.y-5.:high,shop?5.2:4.2);
            vec3 ray=normalize(vec3(side?vEye.z:vEye.x,vEye.y,abs(side?vEye.x:vEye.z)+.02));
            inside=mix(inside,chamber(vec3(fract(u)*size.x,fy*size.y,0.),ray,size,id,lampC*(.75+.5*hash(id+5.)),shop?1.:0.)*curtain*.8,smoothstep(78.,48.,dist));
          }
          // The pane mirrors the sky, and a low sun flashes in it.
          vec3 view=normalize(vWorld-cameraPosition),back=reflect(view,normalize(n+(hash(id+4.)-.5)*.05));
          vec3 glass=vec3(.012,.018,.03)+flash*.12+mix(skyLow,skyTop,clamp(back.y*2.,0.,1.))*(.06+.5*pow(1.-abs(dot(view,n)),3.))+sunCol*orb*.35*pow(max(dot(back,moon),0.),40.)*sunlit(vWorld);
          vec3 near=mix(c,mix(glass,vec3(0.),0.),open);
          c=mix(near,c*.6,smoothstep(.3,.8,blur));
          vec3 lit=inside*on*open*mix(.25,1.,bars);
          vec3 mean=lampC*.17*(chance*there+power*.6);
          light=mix(lit,mean*step(.35,hash(floor(id*.34))),smoothstep(.3,.8,blur));
        }
        vec3 sky=skyAmb*(.55+.45*n.y);
        vec3 l=sky+sunCol*max(dot(n,moon),0.)*.9*sunlit(vWorld)+flash*vec3(.75,.85,1.05)*(.4+.6*max(n.y,0.));
        l+=lamps(vWorld,n)*3.6;
        // The glow of the streets climbs the walls.
        l+=mix(vec3(.3,.2,.34),lampCol*.5,.6)*exp(-max(vWorld.y,0.)/18.)*.55*smoothstep(-26.,0.,texture2D(plan,spot(vWorld)).r)*min(1.,live(vWorld,lampOn));
        l+=carLights(vWorld,n);
        c=c*l+light;
        gl_FragColor=vec4(haze(c,vWorld),1.);${END}
      }`
  })
}

/**
 * Small things in the street: figures, trees, awnings. White parts take the colour of their copy, colours above 1 shine.
 * With `walks` the parts below the hip swing; every copy then brings its `gait`: phase and how far it reaches.
 */
export function stuffMaterial({walks=false,both=false,leaves=false}={}){
  return new T.ShaderMaterial({
    uniforms:lights,vertexColors:true,side:both?T.DoubleSide:0,
    vertexShader:`${walks?'attribute vec2 gait;':''}varying vec3 vC,vN,vWorld;
      void main(){
        vC=color;vec3 p=position;
        #ifdef USE_INSTANCING_COLOR
          if(min(color.r,min(color.g,color.b))>.99&&max(color.r,color.g)<1.01) vC=instanceColor;
        #endif
        ${walks?`
        float side=sign(p.x),a=sin(gait.x)*gait.y*side;
        if(p.y<.8){float q=p.y-.8;p.z+=sin(a)*-q;p.y=.8+cos(a)*q;}
        else if(abs(p.x)>.2&&p.y<1.45){float q=p.y-1.45;p.z-=sin(a*.8)*-q;p.y=1.45+cos(a*.8)*q;}
        p.y+=abs(cos(gait.x))*.05*gait.y;`:''}
        vN=normalize(mat3(modelMatrix)*mat3(instanceMatrix)*normal);
        vec4 w=modelMatrix*instanceMatrix*vec4(p,1.);vWorld=w.xyz;gl_Position=projectionMatrix*viewMatrix*w;
      }`,
    fragmentShader:`${LIGHTS} varying vec3 vC,vN,vWorld;
      void main(){
        vec3 n=normalize(vN);${both&&!leaves?'if(!gl_FrontFacing) n=-n;':''}
        vec3 c=vC;
        if(max(c.r,max(c.g,c.b))>1.05){
          // What runs on a battery shines in a blackout, too.
          c*=c.b>c.r?1.:min(1.4,live(vWorld,neonOn));
        }else{
          c=mix(c*c,vec3(.55,.6,.7),snow*smoothstep(.3,.6,n.y+.3*(noise(vWorld.xz*4.)-.5))*.9);
          vec3 l=skyAmb*(.62+.38*n.y)+${leaves?'lamps(vWorld,vec3(0.,1.,0.))*2.4+kerbCol*kerb*live(vWorld,neonOn)*.22*max(0.,1.-n.y)*smoothstep(7.,2.,vWorld.y)+':''}sunCol*max(dot(n,moon),0.)*.9*sunlit(vWorld)+flash*vec3(.7,.8,1.)*.6;
          l+=lamps(vWorld,n)*(2.6+1.6*max(n.y,0.))+carLights(vWorld,n);
          // A rim of light from behind lifts the shape off the street.
          vec3 eye=normalize(cameraPosition-vWorld);
          c=c*l+(skyLow*.5+lamps(vWorld,vec3(0.,1.,0.))*.35)*pow(1.-max(dot(n,eye),0.),3.)*.35;
        }
        gl_FragColor=vec4(haze(c,vWorld),1.);${END}
      }`
  })
}

function groundMaterial(mirror,matrix){
  return new T.ShaderMaterial({
    uniforms:{...lights,mirror:{value:mirror},mirrorMatrix:{value:matrix},mirrored:{value:1},taps:{value:5}},
    vertexShader:`uniform mat4 mirrorMatrix; varying vec3 vWorld; varying vec4 vMirror; varying vec3 vN;
      void main(){
        vec4 w=modelMatrix*vec4(position,1.);
        vN=normal;vWorld=w.xyz;vMirror=mirrorMatrix*vec4(w.x,0.,w.z,1.);gl_Position=projectionMatrix*viewMatrix*w;
      }`,
    fragmentShader:`${LIGHTS} uniform sampler2D mirror; uniform float mirrored,taps; varying vec3 vWorld,vN; varying vec4 vMirror;
      float band(float d,float w){float a=fwidth(d)+.01;return smoothstep(w+a,w-a,abs(d));}
      // Rings of rain drops
      vec2 drops(vec2 p){
        vec2 i=floor(p),f=fract(p)-.5;float t=fract(time*1.3+hash(i)*7.);
        f-=(vec2(hash(i+3.),hash(i+8.))-.5)*.5;float d=length(f);
        return f/max(d,.01)*sin((d-t*.45)*42.)*smoothstep(.07,0.,abs(d-t*.45))*(1.-t);
      }
      void main(){
        vec2 w=vWorld.xz,at=spot(vWorld);
        vec4 p=texture2D(plan,at),q=texture2D(soil,at);
        if(q.g>0.) discard;
        float dist=distance(vWorld,cameraPosition),land=step(0.,q.b),edge=p.r,road=step(edge,0.)*land,rest=p.a;
        float grain=noise(w*7.)*.5+noise(w*23.)*.5,patch_=fbm(w*.09);
        vec3 c=vec3(.034,.036,.041)*(.65+.7*grain)*(.8+.5*patch_);
        if(road>.5){
          // Pavement with a kerb
          vec2 s=abs(fract(w/2.2)-.5);float seam=smoothstep(.485,.47,max(s.x,s.y));
          c=vec3(.085,.083,.085)*(.7+.35*hash(floor(w/2.2)))*mix(1.,.55+.45*seam,smoothstep(70.,20.,dist));
          c=mix(c,vec3(.2,.19,.18),band(edge+.2,.16)*step(-1.,rest));
        }else{
          float off=abs(p.g),wide=off+edge,worn=.55+.45*noise(w*2.3);
          float lines=wide>8.?band(off-.22,.075):band(off,.09)*step(.55,fract(q.r/7.));
          c=mix(c,vec3(.62,.36,.06),lines*step(4.5,rest)*worn*.8);
          float dash=(wide>13.?band(off-5.5,.09):band(off-wide*.51,.075)*step(9.5,wide))*step(.5,fract(q.r/9.))*step(5.,rest);
          float zebra=step(.6,rest)*step(rest,3.6)*step(.5,fract(p.g/1.25))*step(.9,edge);
          c=mix(c,vec3(.42),max(dash,max(zebra,band(edge-.5,.07)*step(4.,rest)))*worn*.75);
          // Manholes
          vec2 id=floor(w/31.),mh=(fract(w/31.)-.5)*31.-(vec2(hash(id),hash(id+7.))-.5)*16.;
          c=mix(c,vec3(.02),smoothstep(.56,.53,length(mh))*step(1.5,edge));
        }
        // A line of light runs along the kerb.
        float rim=land*(band(edge-.16,.045)+.16*exp(-abs(edge-.16)*1.9))*step(3.2,rest)*kerb*min(1.5,live(vWorld,neonOn));
        vec3 rimC=mix(kerbCol,kerbCol.zxy,smoothstep(.56,.6,noise(w*.011+7.)));
        float pool=smoothstep(.46,.6,fbm(w*.11+4.)+.1*fbm(w*.9))*(road<.5?1.:.55)*smoothstep(.2,.7,wet);
        // Snow lies on the pavement, and on the street where no wheels run.
        float deep=0.;
        if(snow>0.){
          float off=abs(p.g),wide=off+edge,rut=min(abs(abs(off-wide*.3)-.85),abs(abs(off-wide*.72)-.85));
          float bare=(1.-smoothstep(.25,.75,rut+.35*(noise(w*.8)-.5)))*step(4.,rest)+smoothstep(4.5,1.,rest)*.75;
          deep=snow*(road>.5?.97:clamp(1.-bare*.94,0.,1.)*(.68+.32*smoothstep(.3,.6,fbm(w*.21))));
          c=mix(c,vec3(.6,.65,.74)*(.86+.2*noise(w*3.))*(road>.5?1.:.86),deep);
          pool*=1.-deep;
        }
        vec3 n=vec3(0.,1.,0.);
        vec2 wave=(vec2(noise(w*3.+3.),noise(w*3.+31.))-.5)*mix(.026,.006,pool);
        float close=smoothstep(45.,8.,dist);
        if(wet>.6) wave+=(drops(w*1.7)+drops(w*2.9+5.))*.017*close*(.35+pool);
        if(land<.5&&edge<0.){
          c=vec3(.006,.012,.018);
          vec2 q=w*.09;wave=(vec2(fbm(q+time*.16),fbm(q*1.3-time*.13+9.))-.5)*.2+(vec2(noise(w*.7+time),noise(w*.8-time))-.5)*.05;pool=1.;
          // Ice drifts on the river.
          deep=snow*smoothstep(.5,.54,noise(w*.22+vec2(time*.05,0.))*.7+noise(w*.6)*.3);c=mix(c,vec3(.5,.56,.66),deep);pool*=1.-deep;
        }
        vec3 eye=normalize(cameraPosition-vWorld);
        float graze=pow(1.-max(eye.y,0.),4.);
        float shine=(mix(.17,.46,pool)+mix(.55,.5,pool)*graze)*(land<.5&&edge<0.?1.:wet)*(1.-deep*.94);
        if(road>.5) shine*=.6;
        vec3 l=skyAmb+sunCol*(canyon>.5?max(moon.y,.3)*1.5*sunlit(vWorld):.35)+flash*vec3(.6,.7,.9);
        l+=lamps(vWorld,n)*4.4+carLights(vWorld,n);
        c*=l*mix(1.,.45,pool);
        vec3 r=mix(skyLow,skyTop,.6);
        if(mirrored>.5){
          vec2 uv=vMirror.xy/vMirror.w;
          float rough=mix(.05,.007,pool)*clamp(18./dist,.25,1.);
          r=vec3(0.);
          // Wet asphalt draws lights out towards the eye: soft steps of a small picture, so nothing flickers.
          vec2 at_=uv+wave*vec2(.55,.8)*clamp(14./dist,.12,1.);
          float blurry=mix(2.3,.35,pool),sum=0.,jitter=hash(gl_FragCoord.xy)-.5;
          for(int i=0;i<5;i++){
            if(float(i)>=taps) break;
            float k=(float(i)-1.+jitter*.7)*(taps>4.?.25:.5),much=1.-.16*float(i);
            r+=min(textureLod(mirror,at_+vec2(0.,k*rough*2.4),blurry).rgb,vec3(5.))*much;sum+=much;
          }
          r/=sum;
        }else r+=lamps(vWorld,n)*.35;
        // Highlights of the lanterns when there is no mirror, and a little on top of it otherwise
        c=mix(c,r,clamp(shine,0.,.95))+rimC*rim*1.9*(1.-deep*.5);
        gl_FragColor=vec4(haze(c,vWorld),1.);${END}
      }`
  })
}
// Bridges, ramps and tunnels. what: 0 roadway, 1 concrete, 2 wall below the ground, 3 ceiling, 4 parapet, 5 way through a firewall
function roadMaterial(){
  return new T.ShaderMaterial({
    uniforms:lights,
    vertexShader:`attribute vec4 info;attribute float rest;varying vec3 vWorld,vN;varying vec4 vInfo;varying float vRest;
      void main(){vInfo=info;vRest=rest;vN=normal;vec4 w=modelMatrix*vec4(position,1.);vWorld=w.xyz;gl_Position=projectionMatrix*viewMatrix*w;}`,
    fragmentShader:`${LIGHTS} varying vec3 vWorld,vN;varying vec4 vInfo;varying float vRest;
      float band(float d,float w){float a=fwidth(d)+.01;return smoothstep(w+a,w-a,abs(d));}
      void main(){
        float what=floor(vInfo.w+.5),side=vInfo.x,run=vInfo.y,wide=vInfo.z,deep=what==3.||what==2.&&vRest>50.?1.:smoothstep(-4.6,-6.8,vWorld.y);
        vec3 n=normalize(vN),light=vec3(0.);vec2 w=vWorld.xz;
        vec3 way=vWorld.y<-.5?vec3(.1,.68,1.):vec3(1.,.5,.12);
        vec3 c=vec3(.075,.074,.076)*(.6+.7*fbm(vec2(run*.5,vWorld.y)+w*.2));
        if(what==0.||what==5.){
          c=vec3(.036,.038,.043)*(.65+.7*(noise(w*7.)*.5+noise(w*23.)*.5))*(.8+.5*fbm(w*.09));
          float worn=.6+.4*noise(w*2.3),off=abs(side);
          if(what==0.&&wide>4.){
            c=mix(c,vec3(.62,.36,.06),band(off-.2,.07)*step(0.,vRest)*worn*.8);
            c=mix(c,vec3(.45),max(band(off-wide+.7,.07)*step(0.,vRest),band(off-wide*.5,.07)*step(.5,fract(run/9.))*step(0.,vRest))*worn*.75);
            // Joints of the bridge
            c*=1.-.5*band(abs(fract(run/24.)-.5)*24.,.12)*(1.-deep);
          }
          if(what==5.){
            // Chevrons lead through the gate
            float chevron=fract((run+abs(side)*.8)/6.);
            c=mix(c,way*.5,step(.8,chevron)*step(off,3.2)*.5);
            light+=way*exp(-(wide-off)*1.6)*.35;
          }
        }
        if(what==1.) c*=.6+.4*smoothstep(0.,.06,fract(vWorld.y*.9));
        // Snow on the bridges, with two ruts in every lane
        if(snow>0.&&deep<1.&&n.y>.4){
          float off=abs(side),rut=min(abs(abs(off-wide*.3)-.85),abs(abs(off-wide*.72)-.85)),free_=what==0.?1.-smoothstep(.25,.75,rut+.35*(noise(w*.8)-.5)):0.;
          c=mix(c,vec3(.58,.63,.72),snow*(1.-deep)*(what==5.?.35:what==0.?.85-.8*free_:.95));
        }
        vec3 l=skyAmb*(.6+.4*n.y)*(1.-deep)+sunCol*max(dot(n,moon),0.)*.7*(1.-deep)*sunlit(vWorld)+flash*vec3(.6,.7,.9)*(1.-deep)*max(n.y,0.);
        l+=lamps(vWorld,n)*2.2+carLights(vWorld,n);
        if(what==0.&&wide>4.&&vWorld.y>.3){
          // Lanterns stand on both sides in turn.
          float m=mod(run-14.,56.)-28.,m2=mod(run+14.,56.)-28.;
          vec2 a=vec2(side-wide+1.5,m),b=vec2(side+wide-1.5,m2);
          l+=lampCol*(1./(1.+dot(a,a)*.02)+1./(1.+dot(b,b)*.02))*3.*smoothstep(1.,5.,vWorld.y)*live(vWorld,lampOn);
        }
        if(what==2.){
          // Tiles, a coloured stripe and light from the ceiling
          float tall=vWorld.y,dist=distance(vWorld,cameraPosition);
          vec2 t=vec2(run/1.1,tall/.55);vec2 e=abs(fract(t)-.5);
          c=vec3(.16,.17,.17)*(.75+.35*hash(floor(t)))*mix(1.,.6+.4*smoothstep(.49,.45,max(e.x,e.y)),smoothstep(50.,12.,dist));
          c*=.6+.5*noise(vec2(run*.6,tall*.5));
          light+=vec3(.1,.68,1.)*band(side-1.3,.06)*1.7;
        }
        if(deep>0.){
          float lampAt=abs(fract(run/9.)-.5)*9.,shine=exp(-lampAt*lampAt*.12);
          l+=vec3(1.,.72,.42)*(.35+1.5*shine)*deep*(what==3.?.35:1.);
          if(what==3.){
            c=vec3(.06,.06,.062)*(.7+.5*noise(w));
            light+=vec3(1.,.76,.46)*3.2*step(lampAt,1.3)*step(abs(abs(side)-wide*.42),.22);
          }
        }
        if(what==4.){
          c*=.9;
          float dot_=step(abs(fract(run/4.)-.5)*4.,.32)*step(.72,side);
          light+=way*dot_*2.6;
        }
        c=c*l+light;
        // Wet asphalt catches the light of the lanterns and of the car.
        if((what==0.||what==5.)){
          vec3 eye=normalize(cameraPosition-vWorld);float graze=pow(1.-max(eye.y,0.),3.);
          float pool=smoothstep(.45,.65,fbm(w*.15+4.));
          c+=(l*.05+mix(skyLow,skyTop,.5)*1.3*(1.-deep))*graze*(.4+pool)*wet;
        }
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
        float cloud=smoothstep(.28-cover*.5,.78-cover*.5,c*.65+c2*.5);
        float m=dot(d,moon),near=max(m,0.);
        vec3 col=mix(skyLow,skyTop,smoothstep(0.,mix(.42,.62,orb),up));
        // Clouds take the light of the city from below, or that of the sun.
        vec3 lit=cloudCol*mix(1.,.45+1.5*pow(near,2.5)+.5*c2,orb);
        col=mix(col+cloudCol*cloud*(1.-smoothstep(0.,.7,up))*.9+skyTop*.9*cloud,mix(col,lit,cloud*(.35+.5*pow(near,1.5))*smoothstep(0.,.12,up)),orb);
        // The moon behind the clouds, or the sun above the roofs
        float disc=mix(smoothstep(.9965,.9969,m),smoothstep(.9988,.9993,m),orb);
        float craters=mix(.72+.4*fbm(d.xy*60.),1.,orb);
        col+=halo*pow(near,90.)*(.4+1.1*cloud)+halo*pow(near,12.)*mix(.28,.5,orb);
        col+=disc*mix(vec3(1.05,1.08,1.),vec3(6.,4.4,2.6),orb)*craters*(1.-mix(.75,.35,orb)*cloud)*(1.-smoothstep(.2,.5,cover));
        float bolt=pow(fbm(q*2.+7.),2.)*3.;
        col+=flash*mix(vec3(.45,.55,.85),vec3(.85,.45,.6),grid)*(.25+bolt*cloud);
        gl_FragColor=vec4(col,1.);${END}
      }`
  })
}

/* Building blocks */

/** A pseudo-random order that is the same in every city. */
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
  const map = createMap()
  const rand = seeded(443)
  const pick = list => list[Math.floor(rand()*list.length)]
  const facade = facadeMaterial()
  const unit = new T.BoxGeometry(1,1,1)
  const pyramid = new T.ConeGeometry(Math.SQRT1_2,1,4,1).rotateY(Math.PI/4)
  const place = new T.Object3D()
  /** Masonry as one mesh. Each piece is [x, y of the foot, z, width, height, depth, kind, seed, turn]. */
  function masonry(list,shape=unit){
    const geometry = shape.clone(), style = new Float32Array(list.length*2)
    const mesh = new T.InstancedMesh(geometry,facade,list.length)
    list.forEach(([x,y,z,w,h,d,kind=0,seed=.5,turn=0],i)=>{
      place.position.set(x,y+h/2,z); place.rotation.set(0,turn,0); place.scale.set(w,h,d); place.updateMatrix()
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

  const boxes = [], roofs = [], beacons = [], beasts = []
  /** A house with its middle at a place. Its front lies along the direction `turn`. */
  /** A tower of our time: a glazed shop floor, bands of windows, set-backs, edges of light and a roof full of machines. */
  function highrise(cx,cz,w,d,h,turn){
    const first = boxes.length, lights_ = beacons.length, seed = rand(), base = 5.8, tone = rand()
    boxes.push([0,0,0,w,base,d,7,seed],[0,base,0,w+1.5,.34,d+1.5,0,seed],[0,base+.34,0,w+1.56,.1,d+1.56,8,tone])
    let y = base+.34, tw = w-.6, td = d-.6
    const tiers = h>90?[.5,.3,.2]:h>48?[.64,.36]:[1]
    tiers.forEach((share,k)=>{
      const th = Math.max(7,(h-base)*share)
      boxes.push([0,y,0,tw,th,td,6,(seed+k*.17)%1],[0,y+th,0,tw+.5,.7,td+.5,0,seed])
      if(k===0&&rand()<.5) boxes.push([0,y+th+.7,0,tw+.55,.12,td+.55,8,tone])
      // Fins and a shaft give the front depth.
      const fins = Math.max(1,Math.round(tw/7))
      if(k<2&&rand()<.6) for(let i=0;i<=fins;i++) for(const s of [-1,1]) boxes.push([(i/fins-.5)*tw*.98,y,s*(td/2+.22),.34,th+(k?0:1.1),.6,0,seed])
      else if(k===0){ const side = rand()<.5?-1:1; boxes.push([side*(tw/2-2.4),y,td/2+.5,4.2,th+3,1.4,2,(seed+.4)%1]) }
      y += th+.7
      if(k<tiers.length-1){ const shift = (rand()-.5)*tw*.12; tw *= .74+rand()*.1; td *= .74+rand()*.1; boxes.push([shift,y,0,tw*1.05,1.4,td*1.05,0,seed]) }
    })
    boxes.push([tw*.2,y,-td*.1,tw*.34,3.6,td*.36,0,seed],[-tw*.22,y,td*.2,tw*.22,2.2,td*.26,3,seed])
    if(h>52){ const mast = 9+rand()*16; boxes.push([tw*.2,y+3.6,-td*.1,.34,mast,.34,3,seed]); beacons.push([tw*.2,y+3.6+mast,-td*.1]) }
    const c = Math.cos(turn), s = Math.sin(turn)
    for(const [list,from] of [[boxes,first],[beacons,lights_]]) for(let i=from;i<list.length;i++){ const p = list[i], px = p[0], pz = p[2]; p[0] = cx+px*c+pz*s; p[2] = cz-px*s+pz*c; if(list===boxes) p[8] = turn }
    return y
  }
  function tower(cx,cz,w,d,h,turn,open=true,style=rand()<.62?1:2){
    const marks = [boxes.length,roofs.length,beacons.length,beasts.length], x = 0, z = 0
    const seed = rand(), foot = Math.min(h*.5,9+rand()*4)
    boxes.push([x,0,z,w,foot,d,4,seed],[x,foot,z,w+1.3,.8,d+1.3,0,seed],[x,foot+.8,z,w+.5,.5,d+.5,0,seed])
    const tiers = h>95?[.52,.3,.18]:h>55?[.62,.38]:[1]
    let y = foot+1.3, tw = w-2.4, td = d-2.4
    tiers.forEach((share,k)=>{
      const th = Math.max(Math.min(7.4,h-foot),(h-foot)*share)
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
    // So far everything stands around the origin.
    const c = Math.cos(turn), s = Math.sin(turn)
    ;[boxes,roofs,beacons,beasts].forEach((list,k)=>{
      for(let i=marks[k];i<list.length;i++){
        const p = list[i], px = p[0], pz = p[2]
        p[0] = cx+px*c+pz*s; p[2] = cz-px*s+pz*c
        if(k<2) p[8] = turn
        if(k===3) p[3] += turn
      }
    })
    return y
  }

  /* Where houses stand. All walls are boxes that may be turned. */

  const solids = [], PLOT = 24, plots = new Map()
  const plotKey = (x,z) => Math.floor(x/PLOT)*1000+Math.floor(z/PLOT)
  function solid(x,z,w,d,turn,top,low=-1){
    const o = {x,z,w:w/2,d:d/2,c:Math.cos(turn),s:Math.sin(turn),top,low}, r = Math.hypot(w,d)/2+4
    solids.push(o)
    for(let i=Math.floor((x-r)/PLOT);i<=Math.floor((x+r)/PLOT);i++) for(let j=Math.floor((z-r)/PLOT);j<=Math.floor((z+r)/PLOT);j++){
      const key = i*1000+j
      plots.has(key)?plots.get(key).push(o):plots.set(key,[o])
    }
    return o
  }
  const inside = (o,x,z,room=0) => { const dx = x-o.x, dz = z-o.z; return Math.abs(dx*o.c-dz*o.s)<o.w+room&&Math.abs(dx*o.s+dz*o.c)<o.d+room }
  const built = (x,z,room=0) => (plots.get(plotKey(x,z))||[]).some(o=>inside(o,x,z,room))
  /** Is there room for a house? */
  function fits(x,z,w,d,turn,h,margin=4.6){
    const c = Math.cos(turn), s = Math.sin(turn), nx = Math.ceil(w/4.5), nz = Math.ceil(d/4.5)
    for(let i=0;i<=nx;i++) for(let j=0;j<=nz;j++){
      const lx = (i/nx-.5)*w, lz = (j/nz-.5)*d, px = x+lx*c+lz*s, pz = z-lx*s+lz*c
      if(map.depth(px,pz)<4||built(px,pz,1)||!map.free(px,pz,margin,h)) return false
    }
    return true
  }
  // The great tower in the middle of the roundabout
  tower(10,-20,40,40,235,.4)
  for(const sx of [-1,1]) for(const sz of [-1,1]) tower(10+sx*17,-20+sz*17,12,12,64,0,false)
  solid(10,-20,44,44,.4,240)
  // The firewalls need their places first.
  for(const g of map.gates){
    const turn = -g.h
    for(const [c,w,d,low] of [[-19.6,5,6.5,-1],[19.6,5,6.5,-1],[-5.5,1.7,6,-9],[5.5,1.7,6,-9]]){ const [x,z] = map.beside(g,0,c); solid(x,z,w,d,turn,40,low) }
    for(const s of [-1,1]){ const [x,z] = map.beside(g,0,s*16.6); solid(x,z,1.2,70,turn,2.4); boxes.push([x,0,z,.9,1.1,70,0,.4,turn]) }
  }
  /* Quarters of the city, each with houses of its own kind */

  function quarter(x,z){
    const middle = Math.hypot(x-10,z+20)
    if(x>238) return {name:'docks',high:()=>9+rand()*9,wide:[20,34],signs:.12,style:2}
    if(middle<165) return {name:'centre',high:()=>62+rand()*95,wide:[18,30],signs:.6,modern:.72}
    if(x<-60&&z<30) return {name:'old town',high:()=>15+rand()*20,wide:[11,18],signs:.3,style:1}
    if(x>-40&&z>60) return {name:'neon',high:()=>24+rand()*46,wide:[13,22],signs:1,modern:1}
    return {name:'north',high:()=>30+rand()*52,wide:[15,26],signs:.45,modern:.5}
  }
  const fronts = []
  // A steep roof needs room as well.
  const over = (h,w) => h>14?h+w*2.4+12:h+2
  function house(x,z,w,d,turn,h,area,front){
    let tall = false
    const modern = rand()<(area.modern||0)
    if(modern&&h>14){ highrise(x,z,w,d,h,turn) }
    else if(modern){
      // Low shops with one floor above them
      const seed = rand(), tone = rand()
      boxes.push([x,0,z,w,Math.min(h,5.8),d,7,seed,turn],[x,Math.min(h,5.8),z,w+1.2,.3,d+1.2,0,seed,turn],[x,Math.min(h,5.8)+.3,z,w+1.25,.1,d+1.25,8,tone,turn])
      if(h>7) boxes.push([x,6.1,z,w-.8,h-6.1,d-.8,6,seed,turn],[x,h,z,w-.4,.5,d-.4,0,seed,turn])
    }else if(h<=14&&area.name!=='docks'){
      // Low arcades with a flat roof fit below the bridges.
      const seed = rand()
      boxes.push([x,0,z,w,h,d,4,seed,turn],[x,h,z,w+.8,.8,d+.8,0,seed,turn],[x,h+.8,z,w*.4,1.6,d*.4,0,seed,turn])
    }else if(area.name==='old town'&&rand()<.8){
      // Narrow houses with steep roofs
      const seed = rand()
      boxes.push([x,0,z,w,h,d,h<20?4:1,seed,turn],[x,h,z,w+.8,.7,d+.8,0,seed,turn])
      roofs.push([x,h+.7,z,w,w*(.7+rand()*.8),d,5,seed,turn])
      if(rand()<.5) boxes.push([x+w*.2,h,z+d*.1,1.4,w*.7,1.4,0,seed,turn])
    }else if(area.name==='docks'){
      const seed = rand()
      boxes.push([x,0,z,w,h,d,2,seed,turn],[x,h,z,w+.6,.8,d+.6,0,seed,turn])
      const c = Math.cos(turn), s = Math.sin(turn)
      for(let i=-1;i<=1;i++) roofs.push([x+c*i*w/3.2,h+.8,z-s*i*w/3.2,w/3.4,4,d*.9,5,seed,turn])
      if(rand()<.35){ boxes.push([x+c*w*.35,0,z-s*w*.35,2.6,34+rand()*14,2.6,0,seed,turn]) }
    }else{ tower(x,z,w-1.4,d-1.4,h,turn,true,area.style); tall = true }
    solid(x,z,w,d,turn,h<=14?h+1:h+8)
    if(front!=null) fronts.push({x,z,w,d,h,turn,front,area,modern,...tall?{span:w-1.4,face:d/2-.7}:{span:w,face:d/2}})
  }
  const place_ = {}
  // First along the streets, wall to wall
  for(const edge of map.edges){
    if(edge.strip.kind!=='ground') continue
    for(const side of [-1,1]) for(let s=9;s<edge.long-9;){
      const p = map.pointAt(edge,s,place_), area = quarter(p.x-p.tz*side*26,p.z+p.tx*side*26)
      const w = mix(...area.wide,rand()), h = area.high()
      let done = false
      for(const [fw,d] of [[w,mix(...area.wide,rand())],[w*.75,area.wide[0]],[10,10]]){
        const q = map.pointAt(edge,s+fw/2,place_), nx = -q.tz*side, nz = q.tx*side, off = q.w+5+d/2+.3
        const x = q.x+nx*off, z = q.z+nz*off, turn = Math.atan2(-q.tz,q.tx)
        // An arcade below the skyway and the elevated roads stays low.
        for(const high of [h,12,8]) if(fits(x,z,fw,d,turn,over(high,fw))){ house(x,z,fw,d,turn,high,area,Math.atan2(-nx,-nz)); done = true; break }
        if(done){ s += fw+.8; break }
      }
      if(!done) s += 5
    }
  }
  // A cathedral, then houses in the yards behind
  const chapel = [[-196,-176],[-180,-190],[-60,-212],[-176,60],[-240,110]].find(([x,z])=>fits(x,z,20,38,.5,60,3))
  if(chapel){
    const [x,z] = chapel, turn = .5, c = Math.cos(turn), s = Math.sin(turn), at = (lx,lz) => [x+lx*c+lz*s,z-lx*s+lz*c]
    boxes.push([x,0,z,13,24,36,1,.21,turn])
    roofs.push([x,24,z,13.6,15,37,5,.21,turn])
    for(const k of [-1,1]){
      const [tx,tz] = at(k*7,16)
      boxes.push([tx,0,tz,6.4,44,6.4,1,.33,turn]); roofs.push([tx,44,tz,7,26,7,5,.33,turn])
      for(let i=-2;i<=2;i++){ const [bx,bz] = at(k*9,i*6.4-2); boxes.push([bx,0,bz,1.4,15,1.6,0,.33,turn]); roofs.push([bx,15,bz,1.6,4,1.8,5,.33,turn]) }
    }
    solid(x,z,21,39,turn,60)
  }
  for(let i=0;i<1500;i++){
    const x = (rand()-.5)*760, z = (rand()-.5)*720
    if(map.depth(x,z)<9||built(x,z,4)) continue
    const at = map.locate(x,z), p = map.pointAt(at.edge,at.s,place_), turn = Math.atan2(-p.tz,p.tx), area = quarter(x,z)
    for(const w of [30,22,15,10]) if(fits(x,z,w,w*.9,turn,over(12,w))){
      const h = area.high()
      house(x,z,w,w*.9,turn,fits(x,z,w,w*.9,turn,over(h,w))?h:12,area)
      break
    }
  }

  /* Water: quays, bridges, cranes and the other bank */

  const line = (list,run) => { for(let i=1;i<list.length;i++){ const [ax,az] = list[i-1], [bx,bz] = list[i], l = Math.hypot(bx-ax,bz-az); run((ax+bx)/2,(az+bz)/2,(bx-ax)/l,(bz-az)/l,l) } }
  const thin = (list,far) => list.filter((p,i)=>i%far===0)
  const atRiver = (x,z,r) => map.banks.some(b=>Math.hypot(b[0]-x,b[1]-z)<r)
  {
    const coast = thin(map.coast,2)
    line([...coast,coast[0]],(x,z,tx,tz,l)=>{
      for(const s of [-1,1]){
        const px = x-tz*25.7*s, pz = z+tx*25.7*s
        if(Math.hypot(px,pz)<Math.hypot(x,z)||atRiver(px,pz,15)) continue
        boxes.push([px,0,pz,l*1.16,1.15,1,0,.4,Math.atan2(-tz,tx)],[px,0,pz,1.5,1.9,1.5,0,.4,Math.atan2(-tz,tx)])
        roofs.push([px,1.9,pz,1.6,1,1.6,5,.4,Math.atan2(-tz,tx)])
      }
    })
    line(thin(map.banks,6),(x,z,tx,tz,l)=>{
      for(const s of [-1,1]){
        const px = x-tz*13.6*s, pz = z+tx*13.6*s
        if(map.read(map.fields.road,px,pz)>-2.2||map.depth(px+tz*-1.5*s,pz+tx*1.5*s)<.4) continue
        boxes.push([px,0,pz,l*1.1,1.05,.9,0,.4,Math.atan2(-tz,tx)])
      }
    })
  }
  const cables = []
  for(const edge of map.edges){
    if(edge.strip.kind!=='ground') continue
    const over = edge.strip.pts.filter(p=>atRiver(p.x,p.z,17))
    if(over.length<4) continue
    const [a,b] = [over[0],over.at(-1)], turn = p => Math.atan2(-p.tz,p.tx)
    for(const p of over) for(const s of [-1,1]) boxes.push([p.x-p.tz*s*(p.w+.6),0,p.z+p.tx*s*(p.w+.6),edge.strip.step*1.1,1.2,.7,0,.4,turn(p)])
    // Two gothic portals carry the chains.
    for(const p of [a,b]){
      for(const s of [-1,1]){
        const x = p.x-p.tz*s*(p.w+2.2), z = p.z+p.tx*s*(p.w+2.2)
        boxes.push([x,0,z,3.4,27,3.4,0,.6,turn(p)],[x,12,z,3.9,.8,3.9,0,.6,turn(p)]); roofs.push([x,27,z,3.8,9,3.8,5,.6,turn(p)])
        solid(x,z,3.4,3.4,turn(p),30)
      }
      boxes.push([p.x,19,p.z,2.2,4.4,2*p.w+3,1,.6,turn(p)],[p.x,23.4,p.z,2.6,.8,2*p.w+3,0,.6,turn(p)])
    }
    for(const s of [-1,1]) for(let i=0;i<14;i++){
      const at = q => { const p = over[Math.round(q*(over.length-1))]; return [mix(a.x,b.x,q)-p.tz*s*(p.w+2.2),6+20*(2*q-1)**2,mix(a.z,b.z,q)+p.tx*s*(p.w+2.2)] }
      cables.push([at(i/14),at((i+1)/14)])
      const [x,y,z] = at(i/14)
      if(y>2) boxes.push([x,1,z,.09,y-1,.09,3,.1,0])
    }
  }
  // Cranes on the quay of the docks
  for(const [x,z] of [[366,30],[362,-30],[330,170],[300,-160]]){
    const at = map.locate(x,z), p = map.pointAt(at.edge,at.s,place_), out = Math.sign((x-p.x)*-p.tz+(z-p.z)*p.tx)||1, turn = Math.atan2(-p.tz,p.tx)
    const px = p.x-p.tz*out*(p.w+7), pz = p.z+p.tx*out*(p.w+7)
    if(map.depth(px,pz)<3) continue
    boxes.push([px,0,pz,1.6,36,1.6,3,.1,turn],[px-p.tz*out*9,36,pz+p.tx*out*9,1.4,1.6,44,3,.1,turn],[px,37.6,pz,1,7,1,3,.1,turn],[px-p.tz*out*22,12,pz+p.tx*out*22,.12,24,.12,3,.1,turn],[px+p.tz*out*9,33.5,pz-p.tx*out*9,3,3,4,3,.1,turn])
    beacons.push([px,45,pz])
    solid(px,pz,2.4,2.4,turn,30)
  }
  // The other bank, only a skyline
  for(let i=0;i<230;i++){
    const angle = i/230*Math.PI*2+rand()*.02, far = 640+rand()*330
    const h = 30+rand()*70+(rand()<.16?90:0), w = 24+rand()*30
    boxes.push([Math.cos(angle)*far,-1,Math.sin(angle)*far,w,h,w,rand()<.5?1:2,rand(),rand()*1.5])
    if(rand()<.5) roofs.push([Math.cos(angle)*far,h-1,Math.sin(angle)*far,w*.8,w*(.6+rand()),w*.8,5,rand()])
  }

  /* Pillars below everything that leads over the ground */

  for(const strip of map.strips){
    if(strip.kind!=='high'&&strip.kind!=='rail') continue
    const every = Math.round((strip.kind==='rail'?22:24)/strip.step)
    strip.pts.forEach((p,i)=>{
      if(i%every!==Math.floor(every/2)||p.y<5) return
      const turn = Math.atan2(-p.tz,p.tx), top = p.y-1.1
      const clear = off => { const x = p.x-p.tz*off, z = p.z+p.tx*off; return map.read(map.fields.road,x,z)<-1.8&&map.read(map.fields.hole,x,z)<-1.8&&map.depth(x,z)>-60&&!map.around(x,z).some(q=>{ if(q.strip===strip||q.strip.kind==='ground') return false; const m = map.measure(q,x,z); return m&&m.y>-6&&m.y<p.y-2&&m.d<m.w+1.6 }) }
      const post = (off,size) => {
        const x = p.x-p.tz*off, z = p.z+p.tx*off
        boxes.push([x,-1,z,size,top+1,size,0,.5,turn],[x,-1,z,size+.7,2.4,size+.7,0,.5,turn],[x,top-1.2,z,size+.7,1.2,size+.7,0,.5,turn])
        solid(x,z,size+.5,size+.5,turn,top)
      }
      if(strip.kind==='rail'){ if(clear(0)) post(0,1.3); return }
      if(clear(0)) post(0,2.4)
      else for(const s of [-1,1]) for(const far of [p.w-1,p.w+3,p.w+7]) if(clear(s*far)){
        post(s*far,1.7)
        if(far>p.w) boxes.push([p.x-p.tz*s*far/2,top-1.4,p.z+p.tx*s*far/2,1.3,1.4,far,0,.5,turn])
        break
      }
    })
  }
  /* The city in blocks. What the camera does not see, and small parts far away, cost nothing. */

  const BLOCK = 200, blocks = new Map()
  {
    const blockOf = (x,z) => { const key = Math.floor(x/BLOCK)*100+Math.floor(z/BLOCK); if(!blocks.has(key)) blocks.set(key,{lists:[[],[],[],[]],meshes:[],x:0,z:0,far:0}); return blocks.get(key) }
    // Posts, pinnacles and ledges only count from close by.
    boxes.forEach(p=>blockOf(p[0],p[2]).lists[Math.min(p[3],p[5])<1.8||p[4]<1.4?1:0].push(p))
    roofs.forEach(p=>blockOf(p[0],p[2]).lists[p[3]<3?3:2].push(p))
    for(const block of blocks.values()){
      const all = block.lists.flat()
      block.x = all.reduce((sum,p)=>sum+p[0],0)/all.length; block.z = all.reduce((sum,p)=>sum+p[2],0)/all.length
      block.far = Math.max(...all.map(p=>Math.hypot(p[0]-block.x,p[2]-block.z)))
      block.meshes = block.lists.map((list,k)=>{
        if(!list.length) return null
        const mesh = masonry(list,k>1?pyramid:unit)
        mesh.computeBoundingSphere()
        mesh.frustumCulled = true
        scene.add(mesh)
        return mesh
      })
      delete block.lists
    }
  }
  /** Copies of a shape, spread over the blocks as small parts. They keep their numbers for whoever wants to move one. */
  function spread(shape,material,list){
    const sets = new Map(), at = []
    list.forEach((p,i)=>{
      let near = null, far = 1e9
      for(const block of blocks.values()){ const d = Math.hypot(block.x-p[0],block.z-p[2]); if(d<far){ far = d; near = block } }
      near.far = Math.max(near.far,far)
      if(!sets.has(near)) sets.set(near,[])
      at[i] = [near,sets.get(near).length]
      sets.get(near).push(p)
    })
    for(const [block,own] of sets){
      const mesh = instances(shape,material,own)
      mesh.computeBoundingSphere()
      mesh.frustumCulled = true
      // Odd places hold small parts.
      if(block.meshes.length%2===0) block.meshes.push(null)
      block.meshes.push(mesh)
      sets.set(block,mesh)
      scene.add(mesh)
    }
    return {
      getMatrixAt:(i,matrix)=>sets.get(at[i][0]).getMatrixAt(at[i][1],matrix),
      setMatrixAt(i,matrix){ const mesh = sets.get(at[i][0]); mesh.setMatrixAt(at[i][1],matrix); mesh.instanceMatrix.needsUpdate = true },
      instanceMatrix:{}
    }
  }
  const nearest = (x,z) => { let near = null, far = 1e9; for(const block of blocks.values()){ const d = Math.hypot(block.x-x,block.z-z); if(d<far){ far = d; near = block } } return near }
  let sight = 330
  /** Hides the small parts of blocks that are farther away than `sight`, and for the mirror whole blocks as well. */
  function thinOut(x,z,mirrored){
    for(const {meshes,x:bx,z:bz,far} of blocks.values()){
      const away = Math.hypot(bx-x,bz-z)-far
      // From the front to the back, so what is hidden does not get painted first.
      meshes.forEach((mesh,k)=>{ if(!mesh) return; mesh.renderOrder = -1000+away; mesh.visible = k%2?away<(mirrored?rich?130:60:sight):!mirrored||away<300 })
    }
  }

  /* Bridges, ramps, tunnels and the ways through the firewalls */

  const sunk = []   // what lies below the ground, which the street does not mirror
  {
    const shapes = [0,1].map(()=>({at:[],normals:[],info:[],rest:[]})), u = new T.Vector3(), v = new T.Vector3(), n = new T.Vector3()
    // Four corners [x, y, z, across, along], seen from the side to which `face` points
    function quad(into,corners,face,wide,what,rest){
      u.set(corners[1][0]-corners[0][0],corners[1][1]-corners[0][1],corners[1][2]-corners[0][2])
      v.set(corners[2][0]-corners[0][0],corners[2][1]-corners[0][1],corners[2][2]-corners[0][2])
      n.crossVectors(u,v).normalize()
      const back = n.x*face[0]+n.y*face[1]+n.z*face[2]<0
      if(back) n.negate()
      for(const i of back?[0,2,1,0,3,2]:[0,1,2,0,2,3]){
        const p = corners[i]
        into.at.push(p[0],p[1],p[2]); into.normals.push(n.x,n.y,n.z); into.info.push(p[3],p[4],wide,what); into.rest.push(rest)
      }
    }
    const UP = [0,1,0], DOWN = [0,-1,0]
    for(const strip of map.strips){
      const lane = strip.kind==='lane', rail = strip.kind==='rail'
      if(strip.kind!=='high'&&!lane&&!rail) continue
      const what = lane?5:0
      const joined = (x,z,y) => !lane&&map.around(x,z).some(p=>{ if(p.strip===strip||p.strip.kind!=='high') return false; const m = map.measure(p,x,z); return m.d<m.w-.15&&Math.abs(m.y-y)<1.3 })
      for(let i=1;i<strip.pts.length;i++){
        const a = strip.pts[i-1], b = strip.pts[i], y = (a.y+b.y)/2, open_ = lane||y>-6.4
        if(Math.abs(a.y)<.02&&Math.abs(b.y)<.02) continue
        const into = shapes[y<0?1:0], w = a.w, rest = lane||rail?-1:Math.min(a.s,strip.long-b.s)-(strip.road==='elevated ring'?9:16)
        // A corner beside the line: off metres to the right, up metres above the road
        const at = (p,off,up,across=off) => [p.x-p.tz*off,p.y+up,p.z+p.tx*off,across,p.s]
        const flat = (p,off,high,across=off) => [p.x-p.tz*off,high,p.z+p.tx*off,across,p.s]
        quad(into,[at(a,-w,.02),at(a,w,.02),at(b,w,.02),at(b,-w,.02)],UP,w,what,rest)
        for(const s of [-1,1]){
          const out = [-a.tz*s,0,a.tx*s], in_ = [-out[0],0,-out[2]], e = s*w, thick = s*(w+.35)
          if(y>0){
            const low = p => rail?p.y-1:p.y<4.6?0:p.y-1.2
            const bare = joined(...[(a.x+b.x)/2-a.tz*e,(a.z+b.z)/2+a.tx*e],y)
            if(!bare){
              quad(into,[flat(a,thick,low(a)),flat(b,thick,low(b)),at(b,thick,rail?.5:.9),at(a,thick,rail?.5:.9)],out,w,1,rest)
              if(!rail&&y>.3||rail){
                const high = rail?.5:.9
                quad(into,[at(a,e,0,0),at(b,e,0,0),at(b,e,high,1),at(a,e,high,1)],in_,w,4,rest)
                quad(into,[at(a,e,high,.5),at(b,e,high,.5),at(b,thick,high,.5),at(a,thick,high,.5)],UP,w,4,rest)
              }
            }
          }else{
            const open = open_, top = p => open?.95:p.y+5.8
            quad(into,[at(a,e,0,0),at(b,e,0,0),flat(b,e,top(b),top(b)-b.y),flat(a,e,top(a),top(a)-a.y)],in_,1,2,open?-1:99)
            if(open&&y<-.3){
              quad(shapes[0],[flat(a,e,.95),flat(b,e,.95),flat(b,thick,.95),flat(a,thick,.95)],UP,w,1,rest)
              quad(shapes[0],[flat(a,thick,0,0),flat(b,thick,0,0),flat(b,thick,.95,1),flat(a,thick,.95,1)],out,w,4,rest)
            }
          }
        }
        if(y>0){ if(!rail&&y>4.6||rail) quad(into,[at(a,-w-.35,-1.2),at(a,w+.35,-1.2),at(b,w+.35,-1.2),at(b,-w-.35,-1.2)],DOWN,w,1,rest) }
        else if(!open_) quad(into,[at(a,-w,5.8),at(a,w,5.8),at(b,w,5.8),at(b,-w,5.8)],DOWN,w,3,rest)
        // The portal of a tunnel
        if(y<0&&!lane&&i>1){
          const before = (strip.pts[i-2].y+a.y)/2
          if(y<-2&&map.open(strip,before)!==map.open(strip,y)) solid(a.x,a.z,1,2*w+1,Math.atan2(-a.tz,a.tx),2,0)
          if(y<-2&&map.open(strip,before)!==map.open(strip,y)) for(const s of [-1,1])
            quad(shapes[s>0===map.open(strip,y)?1:0],[at(a,-w-.35,5.8),at(a,w+.35,5.8),flat(a,w+.35,2.2),flat(a,-w-.35,2.2)],[a.tx*s,0,a.tz*s],w,1,rest)
        }
      }
    }
    const material = roadMaterial()
    shapes.forEach((s,k)=>{
      const g = new T.BufferGeometry()
      g.setAttribute('position',new T.BufferAttribute(new Float32Array(s.at),3))
      g.setAttribute('normal',new T.BufferAttribute(new Float32Array(s.normals),3))
      g.setAttribute('info',new T.BufferAttribute(new Float32Array(s.info),4))
      g.setAttribute('rest',new T.BufferAttribute(new Float32Array(s.rest),1))
      const mesh = new T.Mesh(g,material)
      mesh.frustumCulled = false
      if(k) sunk.push(mesh)
      scene.add(mesh)
    })
  }

  /* Lanterns, beasts on the ledges, signs */

  const iron = new T.MeshStandardMaterial({vertexColors:true,roughness:.5,metalness:.6})
  const lit = new T.MeshBasicMaterial({vertexColors:true})
  const posts = []
  const HIGH = 28
  for(const edge of map.edges){
    const high = edge.strip.kind==='high'
    for(let s=HIGH/2,k=0;s<edge.long-4;s+=HIGH,k++) for(const side of high?[k%2?1:-1]:[-1,1]){
      const p = map.pointAt(edge,s+(!high&&side>0?HIGH/2:0),place_), off = p.w+(high?.1:1.5), nx = -p.tz*side, nz = p.tx*side, x = p.x+nx*off, z = p.z+nz*off
      if(high){ if(p.y<5) continue }
      else if(p.w>15||map.read(map.fields.road,x,z)>-.8||map.read(map.fields.hole,x,z)>-1.2||map.depth(x,z)<.8||built(x,z,.4)) continue
      posts.push([x,p.y,z,Math.atan2(-nz,nx)])
      if(!high) map.shed(map.fields.lamp,x-nx*2.5,z-nz*2.5,26,1)
    }
  }
  // Floodlights in front of the firewalls
  for(const g of map.gates) for(const a of [-46,-22,22,46]) for(const c of [-15,0,15]){ const [x,z] = map.beside(g,a,c); map.shed(map.fields.lamp,x,z,30,.55,9) }
  // A slender mast, an arm with a bend, a flat head full of light, and a line of light towards the street
  const lampPost = join([
    [new T.CylinderGeometry(.26,.34,.5,8),'#23272e',0,.25],[new T.CylinderGeometry(.085,.13,6.5,8),'#2c323a',0,3.7],
    [new T.TorusGeometry(.62,.075,6,8,Math.PI/2).rotateY(Math.PI),'#2c323a',-.62,6.9],[cuboid(1.5,.12,.14),'#2c323a',-1.3,7.52],
    [cuboid(1.5,.12,.42),'#23272e',-2.5,7.5,0,0,0,.05],[cuboid(.2,.5,.26),'#23272e',-.05,1.5]
  ])
  const lampHead = join([[cuboid(1.3,.06,.32),{color:'#ffffff',power:5.5},-2.5,7.41,0,0,0,.05],[cuboid(.05,4.1,.07),{color:'#18e0cc',power:1.5},-.14,4.3]])
  const lampPosts = spread(lampPost,iron,posts), lampHeads = instances(lampHead,new T.ShaderMaterial({uniforms:lights,vertexColors:true,
    vertexShader:'varying vec3 vC,vWorld;void main(){vC=color;vec4 w=modelMatrix*instanceMatrix*vec4(position,1.);vWorld=w.xyz;gl_Position=projectionMatrix*viewMatrix*w;}',
    fragmentShader:`${LIGHTS} varying vec3 vC,vWorld;void main(){vec3 c=vC.r>3.?vC*lampCol/max(lampCol.r,max(lampCol.g,lampCol.b)):vC.g>0.?mix(kerbCol,vC,.15)*1.5*kerb:vC;gl_FragColor=vec4(haze(c*(.04+min(1.6,live(vWorld,lampOn))),vWorld),1.);${END}}`}),posts)
  // A winged beast that looks down into the street
  const beast = join([
    [new T.SphereGeometry(.5,8,6),'#23272e',0,.55,-.1],[new T.SphereGeometry(.3,8,6),'#23272e',0,.95,-.75],
    [new T.ConeGeometry(.09,.4,4),'#23272e',-.16,1.3,-.7],[new T.ConeGeometry(.09,.4,4),'#23272e',.16,1.3,-.7],
    [new T.ConeGeometry(.42,1.7,3),'#1d2127',-.7,1.15,.25,.35,0,.75],[new T.ConeGeometry(.42,1.7,3),'#1d2127',.7,1.15,.25,.35,0,-.75],
    [cuboid(.22,.7,.3),'#23272e',-.28,.25,-.55],[cuboid(.22,.7,.3),'#23272e',.28,.25,-.55]
  ])
  const beacon = instances(new T.SphereGeometry(.45,8,6),new T.MeshBasicMaterial({color:new T.Color('#ff2b1c').multiplyScalar(3)}),beacons)
  spread(beast,iron,beasts)
  scene.add(lampHeads,beacon)

  /** Lit boards from one picture with `across` by `down` fields. Each is [x, y, z, turn, width, height, field]. */
  function signs(map_,across,down,list,power){
    const shape = new T.PlaneGeometry(1,1), cell = new Float32Array(list.length*2)
    const mesh = new T.InstancedMesh(shape,new T.ShaderMaterial({
      uniforms:{...lights,map:{value:map_}},
      vertexShader:`attribute vec2 cell;varying vec2 vUv;varying float vSeed;varying vec3 vWorld;
        void main(){float col=mod(cell.x,${across}.),row=floor(cell.x/${across}.);vUv=vec2((uv.x*.996+.002+col)/${across}.,1.-(row+.002+(1.-uv.y)*.996)/${down}.);vSeed=cell.y;
          vec4 w=modelMatrix*instanceMatrix*vec4(position,1.);vWorld=w.xyz;gl_Position=projectionMatrix*viewMatrix*w;}`,
      fragmentShader:`${LIGHTS} uniform sampler2D map;varying vec2 vUv;varying float vSeed;varying vec3 vWorld;
        void main(){
          // A few of them have a loose contact.
          float on=1.-.55*step(.93,vSeed)*step(.62,noise(vec2(time*7.,vSeed*40.)));
          vec3 c=texture2D(map,vUv).rgb;float bright=max(c.r,max(c.g,c.b));
          c=c*(.42+.78*bright)*${power.toFixed(2)}*on*min(1.5,live(vWorld,neonOn))+c*skyAmb*.25;
          gl_FragColor=vec4(haze(c,vWorld),1.);${END}}`
    }),list.length)
    list.forEach(([x,y,z,turn,w,h,name],i)=>{
      place.position.set(x,y,z); place.rotation.set(0,turn,0); place.scale.set(w,h,1); place.updateMatrix()
      mesh.setMatrixAt(i,place.matrix)
      cell[i*2] = name; cell[i*2+1] = rand()
    })
    shape.setAttribute('cell',new T.InstancedBufferAttribute(cell,2))
    mesh.frustumCulled = false
    return mesh
  }
  const flat = [], upright = [], large = [], frames = []
  /** Warm and pink light falls to one side of a scale, cold light to the other. */
  const shade = tone => { const c = new T.Color(tone); return c.r>c.b*1.05?.85:-.85 }
  for(const f of fronts){
    const nx = Math.sin(f.front), nz = Math.cos(f.front), tx = nz, tz = -nx, out = f.d/2, turn = f.front
    const at = (along,far) => [f.x+nx*(out+far)+tx*along,f.z+nz*(out+far)+tz*along]
    const glow = (tone,along,power) => { const [x,z] = at(along,3); map.shed(map.fields.neon,x,z,24,shade(tone)*power,5) }
    const busy = f.area.signs
    if(f.modern){
      // A board above every shop window
      const bays = Math.max(1,Math.floor(f.w/6.2)), wide = f.w/bays
      for(let i=0;i<bays;i++){
        if(rand()>.45+busy*.5) continue
        const along = ((i+.5)/bays-.5)*f.w, name = Math.floor(rand()*16), [x,z] = at(along,.34), w = Math.min(wide-.5,7.4)
        flat.push([x,4.66,z,turn,w,w/5.33,name]); frames.push([x-nx*.17,4.66-w/10.66-.06,z-nz*.17,w+.16,w/5.33+.12,.3,3,.5,turn])
        glow(SHOPTONES[name],along,.5)
      }
    }else if(rand()<busy*.7){
      const name = Math.floor(rand()*16), w = Math.min(7.6,f.w*.72), [x,z] = at(0,.75)
      flat.push([x,Math.min(f.h-1,6.2),z,turn,w,w/5.33,name]); glow(SHOPTONES[name],0,.6)
    }
    // Blades stand out from the houses, above each other and side by side.
    if(f.h>17){
      const many = f.modern?Math.max(1,Math.round(f.w/8.5*busy)):Number(rand()<busy)
      for(let i=0;i<many;i++){
        const along = many===1?(rand()-.5)*f.w*.7:((i+.5)/many-.5)*f.w+(rand()-.5)*2, high = Math.min(f.h-9,7.5+rand()*7), rows = f.h>34&&rand()<busy*.6?2:1
        for(let k=0,y=high;k<rows;k++){
          const name = Math.floor(rand()*12), h = 6.6+rand()*4.4, w = h/6, [x,z] = at(along,w/2+.55)
          if(y+h>f.h-2) break
          for(const s of [-1,1]) upright.push([x+tx*s*.13,y+h/2,z+tz*s*.13,turn+s*Math.PI/2,w,h,name])
          frames.push([x,y-.06,z,.24,h+.12,w+.12,3,.5,turn],[x-nx*(w/2+.3),y+h*.2,z-nz*(w/2+.3),.1,.1,.7,3,.5,turn],[x-nx*(w/2+.3),y+h*.8,z-nz*(w/2+.3),.1,.1,.7,3,.5,turn])
          if(!k) glow(bladeTone(name),along,.9)
          y += h+1.4+rand()*3
        }
      }
    }
    // Large pictures on the walls and on the roofs
    if(f.modern&&f.h>26&&rand()<busy*.42){
      const size = Math.min(9.5,f.w*.5), side = rand()<.5?-1:1, [x,z] = at(side*(f.w/2-size/2-1),.5), y = Math.min(f.h-size/2-2,17+rand()*9)
      large.push([x,y,z,turn,size,size,Math.floor(rand()*8)]); frames.push([x-nx*.2,y-size/2-.15,z-nz*.2,size+.3,size+.3,.3,3,.5,turn])
    }
    if(f.area.name==='neon'&&f.h>26&&f.h<62&&rand()<.3){
      const name = Math.floor(rand()*16), w = Math.min(17,f.w*.9), [x,z] = at(0,-1.2)
      flat.push([x,f.h+3.6,z,turn,w,w/5.33,name]); for(const k of [-.4,0,.4]) frames.push([x+tx*w*k-nx*.5,f.h-1,z+tz*w*k-nz*.5,.18,6,.18,3,.5,turn])
    }
  }
  const neon = [signs(shopBoards(),2,8,flat,1.5),signs(bladeBoards(),12,1,upright,1.55),signs(posterBoards(),4,2,large,1.2)]
  scene.add(...neon)
  for(const block of blocks.values()){
    // The boxes behind the boards join the small parts of their block.
    const own = frames.filter(p=>nearest(p[0],p[2])===block)
    if(!own.length) continue
    const mesh = masonry(own)
    mesh.computeBoundingSphere(); mesh.frustumCulled = true
    if(block.meshes.length%2===0) block.meshes.push(null)
    block.meshes.push(mesh); scene.add(mesh)
  }

  // The map of the ground becomes two pictures for the shaders.
  {
    const {SIZE,fields} = map, half = T.DataUtils.toHalfFloat
    const picture = channels => {
      const data = new Uint16Array(SIZE*SIZE*4)
      channels.forEach((field,k)=>{ for(let i=0;i<field.length;i++) data[i*4+k] = half(field[i]) })
      const texture = new T.DataTexture(data,SIZE,SIZE,undefined,T.HalfFloatType)
      texture.magFilter = texture.minFilter = T.LinearFilter
      texture.needsUpdate = true
      return texture
    }
    lights.plan.value = picture([fields.road,fields.across,fields.lamp,fields.rest])
    lights.soil.value = picture([fields.along,fields.hole,fields.land,fields.neon])
  }

  /* Streets with a mirror */

  const mirror = new T.WebGLRenderTarget(4,4,{type:T.HalfFloatType,generateMipmaps:true,minFilter:1008}), mirrorMatrix = new T.Matrix4()
  const ground = groundMaterial(mirror.texture,mirrorMatrix)
  const plain = new T.Mesh(new T.PlaneGeometry(2600,2600).rotateX(-Math.PI/2),ground)
  plain.frustumCulled = false
  scene.add(plain)
  const double = new T.PerspectiveCamera(), normal = new T.Vector3(0,1,0), look = new T.Vector3(), forward = new T.Vector3()
  /** Draws the city upside down into the mirror. `hide` names what the street does not show. */
  function reflect(renderer,camera,hide,width,height){
    if(!width){ ground.uniforms.mirrored.value = 0; thinOut(camera.position.x,camera.position.z); return }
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
    const hidden = [plain,...sunk,...hide].filter(mesh=>mesh.visible)
    for(const mesh of hidden) mesh.visible = false
    thinOut(double.position.x,double.position.z,true)
    renderer.setRenderTarget(mirror)
    renderer.clear()
    renderer.render(scene,double)
    renderer.setRenderTarget(null)
    thinOut(double.position.x,double.position.z)
    for(const mesh of hidden) mesh.visible = true
  }
  /* Sky, rain, signal */

  const sky = new T.Mesh(new T.SphereGeometry(1000,32,20),skyMaterial())
  sky.frustumCulled = false
  // Behind everything and painted last, so only the open sky costs anything
  sky.renderOrder = 1
  const RAIN = 2600, POURING = 4200, BOX = 46
  const rainShape = new T.BufferGeometry()
  {
    const at = new Float32Array(POURING*6), end = new Float32Array(POURING*2)
    for(let i=0;i<POURING;i++){
      // The additional drops of the ultra quality are the first ones, moved a little.
      const p = i<RAIN?[rand()*BOX,rand()*BOX,rand()*BOX]:[17.3,9.1,29.7].map((by,k)=>(at[(i-RAIN)*6+k]+by)%BOX)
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

  // Snow: big flakes that drift past the camera
  const FLAKES = 3400, flakes = (()=>{
    const at = new Float32Array(FLAKES*3), shape = new T.BufferGeometry()
    for(let i=0;i<at.length;i++) at[i] = rand()*BOX
    shape.setAttribute('position',new T.BufferAttribute(at,3))
    const mesh = new T.Points(shape,new T.ShaderMaterial({
      transparent:true,depthWrite:false,uniforms:{...lights,high:{value:700}},
      vertexShader:`uniform float time,high;varying float vA;varying vec3 vWorld;void main(){
        vec3 p=position+vec3(5.5,-4.2-fract(position.x*7.)*1.8,2.4)*time+vec3(sin(time*1.3+position.y),0.,cos(time*1.1+position.x))*.5;
        p=mod(p-cameraPosition,${BOX}.)-${BOX/2}.+cameraPosition;vWorld=p;vec4 v=viewMatrix*vec4(p,1.);
        vA=step(0.,p.y)*smoothstep(1.,3.5,-v.z)*smoothstep(${BOX/2}.,${BOX/2-8}.,-v.z);
        gl_Position=projectionMatrix*v;gl_PointSize=clamp((.05+.08*fract(position.z*3.))*high/max(-v.z,1.),1.6,22.);}`,
      fragmentShader:`${LIGHTS} varying float vA;varying vec3 vWorld;void main(){float d=length(gl_PointCoord-.5)*2.;
        vec3 l=skyAmb*2.2+vec3(.10,.12,.16)+lamps(vWorld,vec3(0.,1.,0.))*1.6+min(carLights(vWorld,vec3(0.,1.,0.))*.35,vec3(1.6));
        gl_FragColor=vec4(l,smoothstep(1.,.2,d)*vA*.9);${END}}`
    }))
    mesh.frustumCulled = false
    scene.add(mesh)
    return mesh
  })()
  /** Dresses the city for a level. */
  let mood = null, storm = 18, rainy = 1, rich = false
  const pour = () => rainShape.setDrawRange(0,Math.round((rich?POURING:RAIN)*rainy)*2)
  function dress(name){
    if(mood===MOODS[name]) return mood
    mood = MOODS[name]
    const paint = (key,[color,power]) => lights[key].value.set(color).multiplyScalar(power)
    paint('sunCol',mood.sun); paint('skyAmb',mood.sky); paint('hazeLow',mood.low); paint('hazeHigh',mood.high)
    paint('skyTop',mood.top); paint('skyLow',mood.rim); paint('cloudCol',mood.cloud); paint('halo',mood.halo); paint('lampCol',mood.lamp); lights.kerbCol.value.set(mood.kerb[0]); lights.kerb.value = mood.kerb[1]
    for(const [key,value] of Object.entries({dense:mood.dense,cover:mood.cover,orb:mood.orb,lampOn:mood.lamps,neonOn:mood.neon,rooms:mood.rooms,shaft:mood.shaft,wet:mood.wet,snow:mood.snow,canyon:mood.canyon,grid:mood.grid||0})) lights[key].value = value
    lights.moon.value.set(...mood.from).normalize()
    lights.flash.value = 0
    storm = mood.storm
    rainy = mood.rain
    rain.visible = rainy>0
    pour()
    flakes.visible = mood.snow>0
    dark()
    return mood
  }
  /** Takes all power away. relight() brings it back around a place. */
  let charged = 0
  function dark(){ charged = 0; for(const c of lights.cells.value){ c.set(0,0,0); c.goal = 0 } }
  function relight(x,z,reach=210){ const c = lights.cells.value[charged++%6]; c.set(x,z,2); c.goal = reach }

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
  // The train runs over the roofs.
  const cars = 5, rail = map.strips.find(s=>s.kind==='rail'), rails = {strip:rail}
  const train = [
    instances(join([[cuboid(3,3.1,15.4),'#2d333c',0,2.6],[cuboid(2.6,.3,15),'#1b1f25',0,4.3],[cuboid(2.2,.6,14),'#14171b',0,.8]]),iron,Array.from({length:cars},()=>[0,0,0])),
    instances(join([[cuboid(3.06,1,2.1),{color:'#ffd18a',power:1.7},0,3.1,-6],...[-3.6,-1.2,1.2,3.6,6].map(z=>[cuboid(3.06,1,1.7),{color:'#ffd18a',power:1.7},0,3.1,z])]),lit,Array.from({length:cars},()=>[0,0,0]))
  ]
  scene.add(...train)
  function moveTrain(time){
    for(let i=0;i<cars;i++){
      const p = map.pointAt(rails,(time*19+i*16.2)%rail.long,place_)
      place.position.set(p.x,p.y+.2,p.z); place.rotation.set(0,Math.atan2(-p.tx,-p.tz),0); place.scale.setScalar(1); place.updateMatrix()
      for(const mesh of train) mesh.setMatrixAt(i,place.matrix)
    }
    for(const mesh of train) mesh.instanceMatrix.needsUpdate = true
  }

  // A big wheel between the river and the docks
  const wheel = new T.Group()
  {
    const [x,z] = [[292,66],[290,40],[284,100],[296,10]].find(([x,z])=>map.free(x,z,6)&&!built(x,z,3))||[292,66]
    const dark = [], bright = [], R = 27
    for(let i=0;i<16;i++){
      const a = i/16*Math.PI*2, c = Math.cos(a), s = Math.sin(a)
      dark.push([cuboid(.3,R,.3),'#2a3038',-s*R/2,c*R/2,0,0,0,a])
      bright.push([cuboid(.18,R*.9,.12),{color:i%2?'#ff4f9a':'#39d8ff',power:1.3},-s*R/2,c*R/2,.3,0,0,a],[new T.SphereGeometry(1,8,6),{color:i%2?'#ffb03a':'#ff5a3c',power:1.5},-s*R,c*R,0])
    }
    bright.push([new T.TorusGeometry(R,.2,5,64),{color:'#ffd18a',power:2}],[new T.TorusGeometry(R*.6,.12,5,48),{color:'#b18cff',power:1.8}])
    wheel.add(new T.Mesh(join(dark),iron),new T.Mesh(join(bright),lit))
    wheel.position.set(x,R+4,z)
    const stand = new T.Mesh(join([-1,1].flatMap(s=>[-1,1].map(k=>[cuboid(.8,R+7,.8),'#23272e',s*7,(R+4)/2,k*2.4,0,0,s*.24]))),iron)
    stand.position.set(x,0,z)
    scene.add(wheel,stand)
    solid(x,z,18,7,0,20)
  }
  // The chains of the bridges
  if(cables.length){
    const list = new T.InstancedMesh(new T.BoxGeometry(1,1,1),iron,cables.length)
    cables.forEach(([a,b],i)=>{
      place.position.set((a[0]+b[0])/2,(a[1]+b[1])/2,(a[2]+b[2])/2); place.lookAt(...b); place.scale.set(.32,.32,Math.hypot(b[0]-a[0],b[1]-a[1],b[2]-a[2])); place.updateMatrix()
      list.setMatrixAt(i,place.matrix)
    })
    list.geometry.setAttribute('color',new T.BufferAttribute(new Float32Array(72).fill(.03),3))
    list.frustumCulled = false
    scene.add(list)
    place.rotation.set(0,0,0)
  }

  /* Firewalls: three gates side by side, each on its own level. Only one of them opens. */

  /** A board of light whose text can change. */
  function board(w,h,{big=120,back='#0b0d12'}={}){
    const canvas = document.createElement('canvas'), g = canvas.getContext('2d')
    canvas.width = 1024; canvas.height = Math.round(1024*h/w)
    const map_ = new T.CanvasTexture(canvas)
    map_.colorSpace = T.SRGBColorSpace
    map_.anisotropy = 8
    const material = new T.MeshBasicMaterial({map:map_,color:new T.Color(1.5,1.5,1.5),fog:false}), shape = new T.PlaneGeometry(w,h)
    let shown = ''
    return {
      face:()=>new T.Mesh(shape,material),
      draw(text,sub,colour,strike){
        const key = [text,sub,colour,strike].join('|')
        if(key===shown) return
        shown = key
        g.globalAlpha = 1
        g.fillStyle = back; g.fillRect(0,0,1024,canvas.height)
        g.strokeStyle = colour; g.lineWidth = 14; g.strokeRect(13,13,998,canvas.height-26)
        g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillStyle = colour
        g.font = `700 ${big}px ${mono}`
        g.fillText(text,512,canvas.height*(sub?.37:.54),930)
        if(sub){ g.font = `600 ${Math.round(big*.5)}px ${mono}`; g.fillStyle = '#eef1f1'; g.fillText(sub,512,canvas.height*.75,930) }
        if(strike){ g.lineWidth = 22; g.beginPath(); g.moveTo(60,canvas.height-50); g.lineTo(964,50); g.stroke() }
        map_.needsUpdate = true
      }
    }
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
  const TOP = 17, MOUTH = [[6,12.8],[0,7.2],[-5,2.2]]   // foot and lintel of the three gates
  function buildGate(place_){
    const {x,z,h} = place_, group = new T.Group(), below = new T.Group(), seed = .37
    for(const g of [group,below]){ g.position.set(x,0,z); g.rotation.y = -h; scene.add(g) }
    sunk.push(below)
    const stone = [], tips = [], roots = []
    for(const s of [-1,1]){
      stone.push([s*19.6,0,0,5,28,6,1,seed],[s*19.6,0,0,5.8,2,6.8,0,seed],[s*19.6,28,0,6.2,1.2,7.2,0,seed],[s*19.6,29.2,0,4,6,4.4,1,seed])
      for(const a of [-1,1]) for(const b of [-1,1]){ stone.push([s*19.6+a*2.6,2,b*3,.9,29,.9,0,seed]); tips.push([s*19.6+a*2.6,31,b*3,1.2,4,1.2,5,seed]) }
      tips.push([s*19.6,35.2,0,4.6,15,5,5,seed])
      stone.push([s*5.5,0,0,1.7,TOP+7,5.4,0,seed],[s*5.5,0,0,2.1,1.4,6,0,seed],[s*16.4,0,0,1.6,TOP,4,0,seed])
      tips.push([s*5.5,TOP+7,0,2.2,7,3,5,seed])
      roots.push([s>0?5.9:16.3,-5.4,0,1,5.4,5,0,seed])
    }
    // Walls above the gates, and a crown over all of them
    LANES.forEach((c,k)=>{ stone.push([c,MOUTH[k][1],0,9.6,TOP-MOUTH[k][1],3.4,k===2?1:0,seed]) })
    stone.push([-11,0,0,9,LIFT[0]-1,3,0,seed],[0,TOP,0,35,1,4.6,0,seed],[0,TOP+1,0,34,5.2,3.4,0,seed],[0,TOP+6.2,0,35,.8,4.4,0,seed])
    for(let i=-6;i<=6;i++) if(Math.abs(i)!==2){ stone.push([i*2.6,TOP+7,0,1.2,1.6,3.4,0,seed]); tips.push([i*2.6,TOP+8.6,0,1.4,2.2,2,5,seed]) }
    group.add(masonry(stone),masonry(tips,pyramid))
    below.add(masonry(roots))
    // Frames of light in the colour of the way
    const frames = []
    LANES.forEach((c,k)=>{
      const [low,high] = MOUTH[k], foot = Math.max(low,.1), paint = {color:TONE[k],power:2.4}
      for(const s of [-1,1]){
        for(const a of [-1.76,1.76]) frames.push([cuboid(.16,high-foot,.12),paint,c+s*4.62,(foot+high)/2,a])
      }
      for(const a of [-1.76,1.76]) frames.push([cuboid(9.3,.16,.12),paint,c,high,a])
    })
    group.add(new T.Mesh(join(frames),lit))
    const fields = LANES.map((c,k)=>{
      const [low,high] = MOUTH[k], f = fieldOf(9.3,high-low)
      f.position.set(c,(low+high)/2,0)
      f.material.uniforms.color.value.set(TONE[k])
      group.add(f)
      return f
    })
    const title = board(26,4.4,{big:104}), names = LANES.map(()=>board(9,2.7,{big:190}))
    for(const s of [-1,1]){
      const face = (mesh,cx,y,out) => { mesh.position.set(cx,y,s*out); mesh.rotation.y = s>0?0:Math.PI; group.add(mesh) }
      face(title.face(),0,TOP+3.6,2.85)
      LANES.forEach((c,k)=>face(names[k].face(),c,MOUTH[k][1]+1.75,1.95))
    }
    return {...place_,fields,title,names,blocked:[false,false,false]}
  }
  const gates = map.gates.map(buildGate)

  /* Jumps: wooden ramps on the street */

  const JUMP = {long:10,wide:2.6,high:2.3}
  {
    const shape = new T.Shape()
    shape.moveTo(-JUMP.long/2,0); shape.lineTo(JUMP.long/2,0); shape.lineTo(JUMP.long/2,JUMP.high); shape.lineTo(-JUMP.long/2,.02)
    const wedge = new T.ExtrudeGeometry(shape,{depth:JUMP.wide*2,bevelEnabled:false}).translate(0,0,-JUMP.wide).rotateY(Math.PI/2)
    const stripes = []
    for(let i=0;i<4;i++) stripes.push([cuboid(4.6,.06,.5),{color:'#ffb03a',power:1.6},0,.36+i*.56,3.4-i*2.4,Math.atan(JUMP.high/JUMP.long)])
    const list = map.jumps.map(({x,z,h})=>[x,0,z,-h])
    scene.add(instances(join([[wedge,'#4a3a2c']]),new T.MeshStandardMaterial({vertexColors:true,roughness:.85}),list),instances(join(stripes),lit,list))
  }
  /* What a car needs to know */

  const out = {x:0,z:0,nx:0,nz:0,hit:false}
  function pushOut(o,rad){
    const dx = out.x-o.x, dz = out.z-o.z, lx = dx*o.c-dz*o.s, lz = dx*o.s+dz*o.c
    const px = clamp(lx,-o.w,o.w), pz = clamp(lz,-o.d,o.d)
    let ux = lx-px, uz = lz-pz, far = Math.hypot(ux,uz)
    if(far>=rad) return
    if(far>1e-4){ ux /= far; uz /= far; far = rad-far }
    else{
      // Deep inside: the shortest way out
      const ways = [[lx+o.w,-1,0],[o.w-lx,1,0],[lz+o.d,0,-1],[o.d-lz,0,1]].sort((a,b)=>a[0]-b[0])[0]
      ;[far,ux,uz] = ways
      far += rad
    }
    const wx = ux*o.c+uz*o.s, wz = -ux*o.s+uz*o.c
    out.x += wx*far; out.z += wz*far; out.nx += wx; out.nz += wz; out.hit = true
  }
  const bars = gates.map(g=>LANES.map(c=>{ const [x,z] = map.beside(g,0,c); return {x,z,w:5,d:.7,c:Math.cos(-g.h),s:Math.sin(-g.h)} }))
  /** Keeps a circle out of everything solid. Returns its new place and the direction of the push. */
  function collide(x,z,y,rad){
    Object.assign(out,{x,z,nx:0,nz:0,hit:false})
    const list = plots.get(plotKey(x,z))
    if(list) for(const o of list) if(y<o.top&&y>o.low-1.2) pushOut(o,rad)
    // A gate that has turned somebody away is walled up.
    gates.forEach((g,i)=>g.blocked.forEach((on,k)=>{ if(on&&Math.abs(y-LIFT[k])<3) pushOut(bars[i][k],rad) }))
    map.fence(out,y,rad)
    if(y>-1&&y<2) map.quay(out,rad)
    return out
  }
  /** Free space for the camera, so it never looks out of a wall. */
  function clear(x,z,y){
    if((plots.get(plotKey(x,z))||[]).some(o=>y<o.top&&y>o.low&&inside(o,x,z,.6))) return false
    if(y>.2) return true
    // Below the ground only the tunnels are free.
    return map.around(x,z).some(p=>{ if(p.strip.kind!=='high'&&p.strip.kind!=='lane') return false; const m = map.measure(p,x,z); return m&&m.y<y&&m.y>y-5.6&&m.d<m.w-.35 })
  }

  /* Things that move by themselves */

  let bolt = 9
  function animate(dt,camera,still){
    lights.time.value += dt
    const time = lights.time.value
    bolt -= dt
    if(bolt<0){ bolt = Math.max(3,storm*(.6+Math.random()*.9)); if(!still&&storm) lights.flash.value = 1 }
    for(const c of lights.cells.value) if(c.z&&c.z<c.goal) c.z = Math.min(c.goal,c.z+dt*(26+c.z*.9))
    const f = lights.flash
    f.value = f.value<.02?0:f.value*Math.exp(-dt*(f.value>.5?9:3.4))
    if(f.value>.2&&f.value<.32&&Math.random()<.2) f.value = .7
    drift.value.set(0,0,0)
    moveTrain(time)
    wheel.rotation.z = time*.09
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
    map,gates,posts,lampPosts,lampHeads,iron,lampPost,
    lights,heightAt:map.heightAt,collide,spread,solid,built,quarter,animate,reflect,shine,rain,signal,solids,clear,
    fly:drift,fronts,flakes,dress,relight,dark,grip:1,get mood(){return mood},
    /** The strongest computers see more rain, and more small parts in the wet street. */
    set rich(v){ if(v!==rich){ rich = v; pour() } },
    get sight(){return sight},set sight(v){sight = v},
    /** How often the wet ground looks into its mirror: 5 is soft, 3 is quick. */
    set taps(n){ ground.uniforms.taps.value = n }
  }
}
