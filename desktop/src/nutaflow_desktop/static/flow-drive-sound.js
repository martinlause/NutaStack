// Sound and music of the drive through the city. Made on the spot with Web Audio, so there are no sound files.

// Eight bars of a dark march. Numbers are semitones above the low D.
const ROOTS = [0,0,-4,-4,5,5,-5,-5], THIRD = [3,3,4,4,3,3,4,4]
const PULSE = [0,0,12,0,7,0,12,0,0,0,12,0,7,12,10,7]
const HORNS = [[24,8],[27,4],[26,4],[24,12],[20,4],[29,8],[27,4],[24,4],[23,16],[24,8],[31,8],[32,12],[31,4],[29,8],[27,8],[26,16]]
const STEP = 60/112/4
const pitch = n => 73.42*2**(n/12)

export function createDriveSound(){
  let context, out, tune, noise, motor, on = true, level = 0, step = 0, due = 0
  try { on = localStorage.getItem('nutaflow_walk_sound')!=='off' } catch { /* Storage can be disabled. */ }
  // Browsers allow sound only after a key or a click, so this is called from there.
  function wake(){
    if(!on) return
    try {
      if(!context){
        context = new AudioContext()
        out = context.createGain()
        out.gain.value = .24
        const limit = context.createDynamicsCompressor()
        limit.threshold.value = -14
        limit.ratio.value = 6
        out.connect(limit).connect(context.destination)
        tune = context.createGain()
        tune.gain.value = .5
        tune.connect(out)
        noise = context.createBuffer(1,context.sampleRate*2,context.sampleRate)
        const data = noise.getChannelData(0)
        for(let i=0;i<data.length;i++) data[i] = Math.random()*2-1
      }
      if(context.state==='suspended') context.resume()
    } catch { on = false }
  }
  const live = () => on&&context?.state==='running'
  function envelope(at,duration,volume,target,attack){
    const gain = context.createGain()
    gain.gain.setValueAtTime(0,at)
    gain.gain.linearRampToValueAtTime(volume,at+attack)
    gain.gain.exponentialRampToValueAtTime(.001,at+duration)
    gain.connect(target)
    return gain
  }
  function note(from,to,duration,type='triangle',volume=1,delay=0,target=out,attack=.008){
    if(!live()) return
    const at = context.currentTime+delay, wave = context.createOscillator()
    wave.type = type
    wave.frequency.setValueAtTime(from,at)
    wave.frequency.exponentialRampToValueAtTime(to,at+duration)
    wave.connect(envelope(at,duration,volume,target,attack))
    wave.start(at)
    wave.stop(at+duration+.02)
  }
  function hiss(from,to,duration,volume=1,delay=0,target=out,type='lowpass'){
    if(!live()) return
    const at = context.currentTime+delay, source = context.createBufferSource(), filter = context.createBiquadFilter()
    source.buffer = noise
    source.loop = true
    filter.type = type
    filter.frequency.setValueAtTime(from,at)
    filter.frequency.exponentialRampToValueAtTime(to,at+duration)
    source.connect(filter).connect(envelope(at,duration,volume,target,.006))
    source.start(at,Math.random())
    source.stop(at+duration+.02)
  }
  // A saw behind a filter, for strings and horns
  function bow(n,duration,volume,bright,delay){
    if(!live()) return
    const at = context.currentTime+delay, filter = context.createBiquadFilter()
    filter.type = 'lowpass'
    filter.frequency.setValueAtTime(bright*.4,at)
    filter.frequency.linearRampToValueAtTime(bright,at+duration*.35)
    filter.connect(envelope(at,duration,volume,tune,duration*.12))
    for(const off of [.996,1.004]){
      const wave = context.createOscillator()
      wave.type = 'sawtooth'
      wave.frequency.value = pitch(n)*off
      wave.connect(filter)
      wave.start(at)
      wave.stop(at+duration+.02)
    }
  }
  const horns = (()=>{ let at = 0; return new Map(HORNS.map(([n,long])=>{ const entry = [at,[n,long]]; at += long; return entry })) })()
  function playStep(delay){
    const bar = Math.floor(step/16)%8, k = step%16, root = ROOTS[bar], round = Math.floor(step/128)
    // Strings drive the march.
    const n = PULSE[k]===12?12:PULSE[k]===7?7:PULSE[k]===10?THIRD[bar]:0
    bow(root+n+(level>1&&k%4===2?12:0),STEP*1.5,.3,level>1?1500:900,delay)
    if(k===0){ note(pitch(root-12),pitch(root-12),STEP*15,'sine',.8,delay,tune,.05); for(const tone of [0,THIRD[bar],7]) bow(root+tone+12,STEP*17,.07,700,delay) }
    // Drums
    if(k===0||k===6||level>1&&k%4===0){ note(110,38,.34,'sine',1.7,delay,tune); hiss(420,90,.16,.5,delay,tune) }
    if(level>1&&(k===4||k===12)) hiss(2400,700,.2,.75,delay,tune,'bandpass')
    if(level>1&&k%2===0||level===1&&k%8===4) hiss(9000,7000,.035,.22,delay,tune,'highpass')
    // A chase gets a rolling bass.
    if(level===2&&k%4!==0) bow(root-12+(k%8===7?12:0),STEP*.9,.5,k%4===2?620:380,delay)
    if(level>1&&bar%2===1&&k>11) note(190-k*6,70,.16,'sine',1,delay,tune)
    // Horns come in after the first round.
    const call = horns.get(step%128)
    if(call&&(round%2===1||level>2)) bow(call[0]-(level>2?0:12),STEP*call[1]*1.05,.34,level>2?2300:1300,delay)
    step++
  }
  const chord = (notes,gap,length) => notes.forEach((f,i)=>note(f,f,length,'triangle',.8,i*gap))
  function startMotor(){
    const low = context.createOscillator(), high = context.createOscillator(), filter = context.createBiquadFilter(), gain = context.createGain()
    low.type = 'sawtooth'; high.type = 'square'
    filter.type = 'lowpass'; filter.Q.value = 3
    gain.gain.value = 0
    const half = context.createGain()
    half.gain.value = .35
    low.connect(filter); high.connect(half).connect(filter)
    filter.connect(gain).connect(out)
    const loop = (type,frequency,q) => {
      const source = context.createBufferSource(), f = context.createBiquadFilter(), g = context.createGain()
      source.buffer = noise; source.loop = true
      f.type = type; f.frequency.value = frequency; f.Q.value = q
      g.gain.value = 0
      source.connect(f).connect(g).connect(out)
      source.start()
      return g
    }
    const siren = context.createOscillator(), sirenGain = context.createGain()
    siren.type = 'triangle'; sirenGain.gain.value = 0
    siren.connect(sirenGain).connect(out)
    low.start(); high.start(); siren.start()
    motor = {low,high,filter,gain,skid:loop('bandpass',950,5),rain:loop('highpass',2600,.4),wind:loop('lowpass',420,.5),siren,sirenGain}
  }
  return {
    wake,
    get on(){return on},
    toggle(){
      on = !on
      try { localStorage.setItem('nutaflow_walk_sound',on?'on':'off') } catch { /* Storage can be disabled. */ }
      if(on) wake()
      else this.quiet()
    },
    // Called with every picture. 0 is silence, 1 cruising, 2 a chase, 3 the finale.
    music(want){
      if(!live()||!want){ level = 0; due = 0; return }
      if(!level) step = 0
      level = want
      due = Math.max(due,context.currentTime+.03)
      while(due<context.currentTime+.18){ playStep(due-context.currentTime); due += STEP }
    },
    /** Engine, tyres, rain and the siren of the nearest patrol. */
    ride({speed,throttle,boost,skid,siren,active}){
      if(!context||!motor&&!live()) return
      if(!motor) startMotor()
      const at = context.currentTime, live_ = on&&active?1:0
      const gears = [0,9,17,26,36,48,70], gear = Math.max(1,gears.findIndex(v=>speed<v))
      const q = (speed-gears[gear-1])/(gears[gear]-gears[gear-1]), turns = (speed<.5?.28:.42+q*.5)+(boost?.12:0)+throttle*.06
      motor.low.frequency.setTargetAtTime(38+turns*88,at,.05)
      motor.high.frequency.setTargetAtTime((38+turns*88)*.5,at,.05)
      motor.filter.frequency.setTargetAtTime(170+turns*520+throttle*380+(boost?700:0),at,.06)
      motor.gain.gain.setTargetAtTime(live_*(.13+.13*throttle),at,.08)
      motor.skid.gain.setTargetAtTime(live_*Math.min(.5,skid*.5),at,.05)
      motor.rain.gain.setTargetAtTime(live_*.035,at,.4)
      motor.wind.gain.setTargetAtTime(live_*Math.min(.6,(speed/60)**2*.6),at,.2)
      motor.sirenGain.gain.setTargetAtTime(live_*siren*.2,at,.1)
      motor.siren.frequency.setTargetAtTime(700+260*Math.sin(at*(siren>.6?9:4.4)),at,.04)
    },
    quiet(){ if(motor) for(const g of [motor.gain,motor.skid,motor.rain,motor.wind,motor.sirenGain]) g.gain.setTargetAtTime(0,context.currentTime,.05) },
    bump:hard=>{hiss(1400,120,.22,.5+hard*.8);note(120,46,.2,'sine',.5+hard*.7)},
    lamp:()=>{hiss(5200,1800,.25,.6,0,out,'highpass');note(900,300,.12,'square',.2)},
    swap:()=>{note(180,720,.2,'sawtooth',.3);hiss(600,4200,.25,.5);note(720,720,.12,'triangle',.5,.16)},
    pick:()=>chord([660,990],.05,.14),
    allow:()=>{chord([294,440,587,740,880],.055,.7);hiss(300,5000,.7,.5)},
    level:()=>{note(240,110,.25,'square',.4);note(240,110,.25,'square',.4,.13)},
    boom:()=>{hiss(2400,40,2.2,2.2);note(96,26,1.9,'sine',2);note(311,293,1.6,'sawtooth',.25,.1);note(220,207,1.6,'sawtooth',.25,.1)},
    thunder:()=>{hiss(260,40,3.4,1.1,.5);hiss(700,60,1.1,.5,.4)},
    radio:()=>{hiss(3000,2400,.09,.25,0,out,'bandpass');note(1250,1250,.05,'square',.12,.08)},
    alarm:()=>[0,.18,.36].forEach(d=>note(880,660,.15,'square',.22,d)),
    boost:()=>{note(110,820,.6,'sawtooth',.3);hiss(300,5200,.9,.9);note(62,40,.5,'sine',1)},
    shot:()=>{note(1500,420,.09,'square',.16);hiss(5000,1800,.05,.18,0,out,'highpass')},
    lock:()=>{[0,.13,.26].forEach(d=>note(1250,1250,.07,'square',.18,d));hiss(700,2600,.6,.5,.3)},
    rocket:()=>{hiss(900,4200,.7,.9);note(300,90,.5,'sawtooth',.35)},
    wall:()=>[0,.05,.1,.15].forEach((d,i)=>{hiss(1100,220,.09,.7,d);note(170-i*14,90,.09,'square',.35,d)}),
    blast:()=>{hiss(3000,60,1.1,1.5);note(130,34,.9,'sine',1.6)},
    charge:()=>{note(80,900,1.1,'sawtooth',.28);hiss(300,5000,1.1,.4,0,out,'bandpass')},
    pulse:()=>{hiss(5000,80,.9,1.3);note(210,28,1,'sine',1.9);note(1400,90,.35,'square',.16)},
    strip:()=>{note(260,1500,.45,'sawtooth',.22);hiss(800,7000,.6,.7)},
    flow:n=>chord([523,659,784].map(f=>f*2**(Math.min(n,8)/12)),.045,.2),
    empty:()=>note(240,200,.09,'square',.25),
    close:()=>{hiss(700,2600,.22,.6,0,out,'bandpass');note(880,1320,.12,'triangle',.4,.08)},
    jump:()=>hiss(300,1400,.5,.5,0,out,'bandpass'),
    tick:()=>note(880,880,.08,'sine',.5),
    win:()=>chord([294,440,587,740,880,1175],.13,1.4),
    lose:()=>chord([392,330,262,196],.16,.5)
  }
}
