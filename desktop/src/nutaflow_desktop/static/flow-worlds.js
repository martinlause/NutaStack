// The worlds of the episodes in the Real Game Mode: what the trench is made of, what hangs in the sky, what blows
// through the air, and the colours of every part of the way. flow-trench.js draws them, flow-levels.js tells the stories.
// zones: [accent, second light, haze, haze from, haze to]
const SPACE = ['#3fe0cf','#ff9a3d','#04070b',900,1600]
export const WORLDS = {
  // A machine as large as a moon. This is where everything began.
  monolith:{
    albedo:['#2b3034',1],albedo2:['#2b3034',1],cap:['#ffffff',0],rock:0,city:0,works:0,wires:1,gloss:.85,
    sun:['#ffe0b7',3],from:[.60,.37,.42],ambient:['#6680a0',1],
    sky:{day:0,top:'#000000',low:'#000000',planet:['#1a4c60','#9eb29e'],at:[-.30,.335,-1],size:.205,ring:1,suns:0,skyline:0},
    air:null,traffic:1,war:1,form:'cluster',
    zones:{start:['#3fe0cf','#ff9a3d','#111a23',90,470],beams:['#6fc3ff','#c6b8fb','#0d1830',90,470],guns:['#ffab45','#ff6b3d','#24160e',80,430],
      bugs:['#3fe0cf','#ff9a3d','#111a23',90,470],tunnel:['#4fd6ff','#ff4fa0','#070b12',60,330],rush:['#8be35a','#3fe0cf','#0e1d14',80,430],core:['#4ee08a','#ffd873','#0a1c18',110,560],space:SPACE}
  },
  // Ice as far as one can see, and machines with four legs that carry backups through the snow
  ice:{
    albedo:['#a9c4d8',.62],albedo2:['#4f7ba3',.6],cap:['#eef5ff',.9],rock:1,city:0,works:0,wires:.25,gloss:.6,
    sun:['#ffe6c4',1.0],from:[.55,.42,.35],ambient:['#86acd6',.78],
    sky:{day:1,top:'#5f86b4',low:'#d3e0ec',planet:['#8fa6bd','#c3d2df'],at:[-.34,.40,-1],size:.13,ring:0,suns:1,skyline:0},
    air:{kind:'snow',color:'#ffffff',size:.11,fall:3.4,drift:7,alpha:.9},traffic:0,war:1,form:'discs',
    zones:{start:['#6fc3ff','#ffb45a','#a9c0d6',60,430],walkers:['#6fc3ff','#ff6b3d','#a3bbd2',60,420],bugs:['#8fd6ff','#c6b8fb','#9db7d0',60,420],
      worm:['#4fd6ff','#ff5a6e','#7d9cbb',50,380],tunnel:['#6fe0ff','#7f8cff','#16283c',50,300],beams:['#8fd6ff','#ffd9a0','#a9c0d6',60,430],core:['#6fe0ff','#ffd873','#93b0ca',90,520],space:SPACE}
  },
  // Red rock below two suns. Whoever is slow eats sand here.
  desert:{
    albedo:['#b8683a',.62],albedo2:['#e0a565',.7],cap:['#e8b878',.85],rock:1,city:0,works:0,wires:.12,gloss:0,
    sun:['#ffd9a0',1.75],from:[.45,.52,.30],ambient:['#c08a78',.72],
    sky:{day:1,top:'#4f86b8',low:'#f3d2a0',planet:['#c98a5e','#e8c49a'],at:[.40,.44,-1],size:.09,ring:0,suns:2,skyline:0},
    air:{kind:'sand',color:'#f0c88e',size:.07,fall:.4,drift:26,alpha:.55},traffic:0,war:0,form:'key',
    zones:{start:['#ffd873','#ff6b3d','#dcae7c',80,520],race:['#3fe0cf','#ffd873','#e2b684',90,560],beams:['#ffb45a','#ff6b3d','#d6a474',80,500],
      guns:['#ff8a4a','#ffd873','#cf9868',70,460],tunnel:['#ffb45a','#ff4fa0','#2a1710',50,300],rush:['#ffd873','#ff6b3d','#dcae7c',80,500],core:['#ffe09a','#ff8a4a','#d9aa78',110,600],space:SPACE}
  },
  // A planet that is one single city, at night in the rain. Everybody looks the same here.
  city:{
    albedo:['#1d2430',1],albedo2:['#1d2430',1],cap:['#ffffff',0],rock:0,city:1,works:0,wires:1.15,gloss:1.15,
    sun:['#8f9fff',.7],from:[-.45,.40,.40],ambient:['#6a5fa8',.8],
    sky:{day:.92,top:'#151230',low:'#5b2f66',planet:['#6a5a86','#a58fb8'],at:[-.32,.42,-1],size:.10,ring:0,suns:0,skyline:1},
    air:{kind:'rain',color:'#a9c0ff',size:.34,fall:46,drift:3,alpha:.34},traffic:2,war:0,form:'globe',
    zones:{start:['#ff4fa0','#39d8ff','#241a38',70,460],clones:['#39d8ff','#ff4fa0','#1e1b3a',70,450],beams:['#b18cff','#ffb03a','#241a38',70,450],
      tunnel:['#39d8ff','#ffb03a','#0b0a18',55,320],guns:['#ffb03a','#ff4fa0','#2a1a30',70,440],rush:['#ff5a6e','#39d8ff','#2a1630',70,440],core:['#b18cff','#ffd873','#221c3c',100,540],space:SPACE}
  },
  // The second station. It is not finished yet, one can see right through it, but its cannons work.
  works:{
    albedo:['#3a3f45',1],albedo2:['#3a3f45',1],cap:['#ffffff',0],rock:0,city:0,works:1,wires:1,gloss:.7,
    sun:['#ffe9cf',3.4],from:[.62,.34,.30],ambient:['#6f93a0',1.05],
    sky:{day:0,top:'#000000',low:'#000000',planet:['#1d5a34','#7fb074'],at:[-.42,.16,-1],size:.46,ring:0,suns:0,skyline:0},
    air:{kind:'ember',color:'#ffb45a',size:.05,fall:2.2,drift:1.6,alpha:.9},traffic:1,war:1,form:'prism',
    zones:{start:['#4ee08a','#ffb45a','#101c1a',100,560],guns:['#ffab45','#ff6b3d','#1f1610',90,520],worm:['#4ee08a','#ff5a6e','#0f1c18',90,500],bugs:['#4ee08a','#ffb45a','#101c1a',100,560],
      beams:['#6fc3ff','#ffb45a','#10192a',100,540],tunnel:['#ffb45a','#ff4d3d','#140b07',55,320],rush:['#ff6b3d','#ffd873','#241109',80,460],core:['#ff8a4a','#ffd873','#1f120b',110,560],space:SPACE}
  }
}
