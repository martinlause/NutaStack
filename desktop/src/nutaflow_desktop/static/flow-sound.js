// Sound and music of the walkthrough game. Everything is made on the spot with Web Audio, so there are no sound files.

// Music of the Real Game Mode: four bars that repeat, sixteen steps each. Numbers are semitones above the low D.
const ROOTS = [0,-4,3,-2], CHORDS = [[0,3,7,12],[0,4,7,12],[0,4,7,12],[0,4,7,12]]
const BASS = [0,null,0,12,null,0,12,null,0,null,0,12,null,7,12,7]
const LEAD = [
  [24,,,,,,31,,29,,,27,,,,],[27,,,,,,24,,,,20,,,,22,],[27,,,,,,34,,31,,,29,,,,],[26,,,,,,29,,,,,,,,,]
]
const STEP = 60/126/4
const pitch = n => 73.42*2**(n/12)

export function createSound(){
  let context, out, tune, engine, noise, on = true
  let level = 0, step = 0, due = 0
  try { on = localStorage.getItem('nutaflow_walk_sound')!=='off' } catch { /* Storage can be disabled. */ }
  // Browsers allow sound only after a key or a click, so this is called from there.
  function wake(){
    if(!on) return
    try {
      if(!context){
        context = new AudioContext()
        out = context.createGain()
        out.gain.value = .22
        // Several explosions at once must not clip.
        const limit = context.createDynamicsCompressor()
        limit.threshold.value = -14
        limit.ratio.value = 6
        out.connect(limit).connect(context.destination)
        tune = context.createGain()
        tune.gain.value = .55
        tune.connect(out)
        noise = context.createBuffer(1,context.sampleRate,context.sampleRate)
        const data = noise.getChannelData(0)
        for(let i=0;i<data.length;i++) data[i] = Math.random()*2-1
      }
      if(context.state==='suspended') context.resume()
    } catch { on = false }
  }
  const live = () => on&&context?.state==='running'
  function envelope(at,duration,volume,target=out){
    const gain = context.createGain()
    gain.gain.setValueAtTime(0,at)
    gain.gain.linearRampToValueAtTime(volume,at+.008)
    gain.gain.exponentialRampToValueAtTime(.001,at+duration)
    gain.connect(target)
    return gain
  }
  function note(from,to,duration,type='triangle',volume=1,delay=0,target=out){
    if(!live()) return
    const at = context.currentTime+delay, wave = context.createOscillator()
    wave.type = type
    wave.frequency.setValueAtTime(from,at)
    wave.frequency.exponentialRampToValueAtTime(to,at+duration)
    wave.connect(envelope(at,duration,volume,target))
    wave.start(at)
    wave.stop(at+duration+.02)
  }
  // Filtered noise: explosions, wind and drums
  function hiss(from,to,duration,volume=1,delay=0,target=out,type='lowpass'){
    if(!live()) return
    const at = context.currentTime+delay, source = context.createBufferSource(), filter = context.createBiquadFilter()
    source.buffer = noise
    source.loop = true
    filter.type = type
    filter.frequency.setValueAtTime(from,at)
    filter.frequency.exponentialRampToValueAtTime(to,at+duration)
    source.connect(filter).connect(envelope(at,duration,volume,target))
    source.start(at,Math.random()*.8)
    source.stop(at+duration+.02)
  }
  const chord = (notes,gap,length) => notes.forEach((f,i)=>note(f,f,length,'triangle',.8,i*gap))
  function playStep(delay){
    const bar = Math.floor(step/16)%4, k = step%16, round = Math.floor(step/64)
    const root = ROOTS[bar]
    if(BASS[k]!=null) note(pitch(root+BASS[k]),pitch(root+BASS[k]),STEP*1.7,'sawtooth',.5,delay,tune)
    if(k%4===2) hiss(9000,7000,.04,.35,delay,tune,'highpass')
    if(level>1){
      if(k%4===0||level>2&&k%4===3) note(130,42,.16,'sine',1.6,delay,tune)
      if(k%8===4) hiss(2600,900,.16,.8,delay,tune,'bandpass')
      const tone = CHORDS[bar][(k*(round%2?3:1))%4]+root+(k%8>3?36:24)
      note(pitch(tone),pitch(tone),STEP*1.2,'square',.13,delay,tune)
      const lead = LEAD[bar][k]
      if(lead!=null&&round%4!==0){
        note(pitch(lead),pitch(lead),STEP*5,'sawtooth',.2,delay,tune)
        note(pitch(lead)*1.006,pitch(lead)*1.006,STEP*5,'sawtooth',.2,delay,tune)
      }
    }
    if(k===0) for(const tone of CHORDS[bar].slice(0,3)) note(pitch(root+tone+12),pitch(root+tone+12),STEP*17,'triangle',.22,delay,tune)
    step++
  }
  return {
    wake,
    get on(){return on},
    toggle(){
      on = !on
      try { localStorage.setItem('nutaflow_walk_sound',on?'on':'off') } catch { /* Storage can be disabled. */ }
      if(on) wake()
      else this.engine(0)
    },
    // Called with every picture. 0 is silence, 1 bass, 2 the whole band, 3 the finale.
    music(want){
      if(!live()||!want){ level = 0; due = 0; return }
      if(!level) step = 0
      level = want
      due = Math.max(due,context.currentTime+.03)
      while(due<context.currentTime+.18){ playStep(due-context.currentTime); due += STEP }
    },
    // The hum of the glider, 0 is off, 1 cruising speed
    engine(power){
      if(!context) return
      if(!engine){
        if(!power) return
        const low = context.createOscillator(), high = context.createOscillator(), filter = context.createBiquadFilter(), gain = context.createGain()
        low.type = high.type = 'sawtooth'
        filter.type = 'lowpass'
        gain.gain.value = 0
        low.connect(filter); high.connect(filter)
        filter.connect(gain).connect(out)
        low.start(); high.start()
        engine = {low,high,filter,gain}
      }
      const at = context.currentTime, quiet = on?power:0
      engine.gain.gain.setTargetAtTime(quiet?.12+.05*power:0,at,.12)
      engine.low.frequency.setTargetAtTime(46+power*26,at,.1)
      engine.high.frequency.setTargetAtTime(70+power*39,at,.1)
      engine.filter.frequency.setTargetAtTime(180+power*330,at,.1)
    },
    jump:again=>again?note(420,840,.18):note(260,520,.16),
    land:()=>note(140,70,.09,'sine',.8),
    bit:n=>note(660*2**((n%8)/12*2),660*2**((n%8)/12*2)*1.5,.1,'sine',.7),
    open:()=>chord([523,659,784],.06,.22),
    seen:()=>chord([523,784],.07,.16),
    deny:()=>{note(190,90,.3,'sawtooth',.6);note(95,60,.35,'square',.35)},
    hit:()=>note(320,80,.2,'square',.45),
    boost:()=>{note(180,900,.4,'sawtooth',.3);hiss(400,3000,.5,.4)},
    fall:()=>note(900,90,.9,'sine',.9),
    spring:()=>{note(180,1100,.32,'triangle',.9);note(90,420,.2,'square',.25)},
    dash:()=>{hiss(500,6500,.28,.7,0,out,'bandpass');note(300,1200,.18,'sawtooth',.2)},
    dive:()=>note(1100,160,.25,'triangle',.7),
    quake:()=>{hiss(1600,60,.45,1.3);note(130,36,.45,'sine',1.5)},
    block:()=>{note(330,330,.06,'square',.4);note(660,990,.14,'square',.35,.06)},
    stomp:()=>{note(420,140,.1,'square',.5);note(300,700,.12,'triangle',.7,.07)},
    talk:()=>[0,.07,.15].forEach((d,i)=>note([420,520,460][i],[480,470,540][i],.06,'square',.22,d)),
    radio:()=>{hiss(3000,2400,.09,.25,0,out,'bandpass');note(1250,1250,.05,'square',.12,.08)},
    tick:last=>note(last?880:440,last?880:440,last?.35:.12,'sine',.9),
    shoot:()=>note(1500,260,.13,'square',.2),
    spam:()=>note(520,130,.2,'sawtooth',.16),
    pass:()=>hiss(300,1500,.22,.45,0,out,'bandpass'),
    blast:(loud=1)=>{hiss(1800,70,.55,1.4*loud);note(150,38,.4,'sine',1.1*loud)},
    crash:()=>{hiss(900,60,.7,1.7);note(110,34,.5,'square',.6)},
    roll:()=>hiss(500,2600,.35,.5,0,out,'bandpass'),
    lock:full=>note(full?1320:880,full?1320:880,full?.12:.05,'square',.2),
    torpedo:()=>{note(220,1400,.9,'sawtooth',.3);hiss(300,4000,1,.6)},
    click:()=>{hiss(5000,2500,.03,1.5,0,out,'highpass');note(1900,1200,.03,'square',.6);note(700,500,.05,'square',.6,.05);chord([784,1047,1568],.09,.5)},
    boom:()=>{hiss(2400,40,2.6,2.4);note(90,24,2.2,'sine',2);note(60,30,1.6,'triangle',1.4,.1)},
    win:()=>chord([523,659,784,1047,1319],.1,.4),
    lose:()=>chord([392,330,262,196],.14,.35)
  }
}
