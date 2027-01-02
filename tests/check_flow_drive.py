"""Checks of Firewall City, the drive in NutaFlow 3D. Run with Playwright, CHROME and the smoke-test PYTHONPATH."""
import os, re
from pathlib import Path
from tempfile import TemporaryDirectory
import threading, time
import uvicorn
from playwright.sync_api import sync_playwright, expect
from nutaflow_desktop.app import create_app
from nutaflow_desktop.config_store import ConfigStore
from nutaflow_desktop.launcher import bound_loopback_socket, load_nutadoc
from nutaflow_desktop.projects import ProjectStore

class MemorySecrets:
    def __init__(self):self.values={}
    def get_password(self,service,account):return self.values.get((service,account))
    def set_password(self,service,account,value):self.values[service,account]=value
    def delete_password(self,service,account):self.values.pop((service,account),None)

root = Path(__file__).resolve().parents[1]
with TemporaryDirectory() as temp, sync_playwright() as playwright:
    browser = playwright.chromium.launch(headless=True, executable_path=os.getenv("CHROME"),
                                         args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
    state = Path(temp)
    def server():
        listener, port = bound_loopback_socket()
        host = f"127.0.0.1:{port}"
        app = create_app(
            config_store=ConfigStore(data_dir=state,secrets=MemorySecrets()),
            project_store=ProjectStore(state / "projects.sqlite3"),
            frontend_path=root / "live-source/static-index.html",
            vendor_path=root / "public-release/nutaflow-standalone/vendor",
            nutapi_path=root / "nutapi-web",
            nutapi_design_css=root / "assets/nutastack-design.css",
            nutapi_live_path=root / "nutapi-live/static",
            nutadoc_app=load_nutadoc(),
            session_token="browser-check",
            allowed_hosts={host},
        )
        service = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        threading.Thread(target=service.run, kwargs={"sockets": [listener]}, daemon=True).start()
        for attempt in range(100):
            if service.started: return f"http://{host}", service
            time.sleep(.05)
        raise RuntimeError("Server did not start")

    base, service = server()
    page=browser.new_page(viewport={"width":1366,"height":890})
    page.set_default_timeout(20000)
    errors=[]
    page.on("pageerror",lambda e: errors.append(str(e)))
    page.route("**/*",lambda route:route.continue_() if route.request.url.startswith(base+"/") else route.abort())
    page.goto(base+"/desktop/session?token=browser-check")
    page.goto(base+"/nutaflow/")
    page.evaluate("""()=>{
      for(const [role,value] of Object.entries({
        PE:'10.0.0.11',PC:'10.0.0.51',Admin:'10.99.0.0/24',AHV:'10.0.0.1'
      })){
        const field=document.querySelector('#in-'+role)
        field.value=value
        for(const name of ['input','change'])field.dispatchEvent(new Event(name,{bubbles:true}))
      }
    }""")
    page.locator('.side-features a[href$="#diagram"]').click()
    page.locator('#nf3d3d').click()
    frame=page.frame_locator('#nf3dFrame')
    frame.locator('[data-mode="walk"]').click()
    expect(frame.locator('body')).to_have_class(re.compile(r'\bgame\b'))
    scene=frame.locator('#scene')
    # Software rendering is slow, so the checks move the world on by themselves. Only the drawing stops.
    scene.evaluate("()=>{tour.frame=()=>{}}")
    # Follows the arrows with the keys of a player.
    autopilot="""(seconds,opt={})=>{
  const p=tour.car,k=tour.keys
  const bend=a=>Math.atan2(Math.sin(a),Math.cos(a))
  for(let i=0;i<seconds*60;i++){
    const m=tour.mission;if(!m||m.phase!=='drive')break
    const g=tour.stops[m.at].gate,o=m.orders[m.at],pick=opt.wrong?o.options.findIndex(n=>n!==o.answer&&!o.denied.has(n)):o.options.indexOf(o.answer)
    const [a]=tour.roads.local(g,p.x,p.z),c=tour.roads.local(g,p.x,p.z)[1],r=tour.route
    let tx,tz,v=30
    if(Math.abs(a)<72&&Math.abs(c)<20&&tour.roads.locate(p.x,p.z,p.y).edge===g.edge){
      const way=window.goal===m.at&&window.way||(window.goal=m.at,window.way=a>0?-1:1),line=(pick-1)*11
      ;[tx,tz]=tour.roads.beside(g,a+way*(Math.abs(a)>40?13:10),line);v=tour.city.grip<.7?12:17
      if(Math.abs(c-line)>2.5&&Math.abs(a)<62&&Math.abs(a)>37)v=7
    }else{
      window.way=0
      const see=7+p.speed*.55;let j=0,far=0
      while(j<r.length-1&&far<see){far+=Math.hypot(r[j+1][0]-r[j][0],r[j+1][2]-r[j][2]);j++}
      const q=r[j]||[g.x,0,g.z],b=r[Math.max(0,j-1)]||q,l=Math.hypot(q[0]-b[0],q[2]-b[2])||1
      tx=q[0]-(q[2]-b[2])/l*3;tz=q[2]+(q[0]-b[0])/l*3
      let n=j;far=0;while(n<r.length-1&&far<p.speed*1.1){far+=Math.hypot(r[n+1][0]-r[n][0],r[n+1][2]-r[n][2]);n++}
      if(r[n]&&n>j){const t=Math.abs(bend(Math.atan2(r[n][0]-q[0],-(r[n][2]-q[2]))-p.h));v=Math.max(10,30-t*20)}
      if(Math.abs(bend(Math.atan2(tx-p.x,-(tz-p.z))-p.h))>1)v=5
    }
    const t=bend(Math.atan2(tx-p.x,-(tz-p.z))-p.h)
    k.clear()
    if(t>.05)k.add('d');if(t<-.05)k.add('a')
    if(Math.abs(t)>1.2&&p.speed>9||p.speed>v+3)k.add('s');else if(p.speed<v)k.add('w')
    window.stuck=p.speed<1.5?(window.stuck||0)+1:0
    if(window.stuck>60){window.back=55;window.stuck=0;window.tries=(window.tries||0)+1}
    if(p.speed>14)window.tries=0
    // Like a player who has lost the way: the button puts the car back on the street.
    if(window.tries>3){window.tries=0;tour.reset()}
    if(window.back>0){window.back--;k.clear();k.add('s');k.add(t>0?'a':'d')}
    tour.advance(1/60)
    if(opt.until&&eval(opt.until))break
  }
  k.clear();const m=tour.mission;return m&&{phase:m.phase,at:m.at,ttl:Math.round(m.ttl),shields:m.shields,first:m.first,score:m.score,elapsed:Math.round(m.elapsed),stars:tour.stars,x:Math.round(p.x),y:+p.y.toFixed(1),z:Math.round(p.z),speed:p.speed.toFixed(1)}
}"""
    def ride(seconds,**options):
        return scene.evaluate("(_,[seconds,options])=>("+autopilot+")(seconds,options)",[seconds,options])

    # The walkthrough stays as it is until somebody asks for the city.
    expect(frame.locator('#city')).to_be_hidden()
    frame.locator('#driveMode').click()
    # Building the city takes a moment without a graphics card.
    expect(frame.locator('body')).to_have_class(re.compile(r'\bdrive\b'),timeout=60000)
    for hidden in ('#world','.portline','#realMode','#products'):
        expect(frame.locator(hidden)).to_be_hidden()
    scene.evaluate("""()=>{
      window.draw=tour.frame.bind(tour)
      tour.frame=()=>{}
      window.go=seconds=>{for(let i=0;i<seconds*60;i++)tour.advance(1/60)}
      // A fixed order of questions and streets keeps the result the same in every run.
      let n=23757
      Math.random=()=>(n=n*16807%2147483647)/2147483647
    }""")
    # The city opens with its five shifts. Behind them it waits for a free ride.
    expect(frame.locator('#drive .level')).to_have_count(5)
    frame.locator('#drive .levels').get_by_role('button',name='Frei fahren').click()
    expect(frame.locator('#drive .levels')).to_be_hidden()
    # Free ride: every firewall opens, and Ziggy explains it. Over the ramp, straight on and through the underpass.
    heights=scene.evaluate("""()=>[0,1,2].map(k=>{
      const {gate}=tour.stops[k],s=Math.sin(gate.h),c=Math.cos(gate.h),[x,z]=tour.roads.beside(gate,-40,(k-1)*11)
      Object.assign(tour.car,{x,z,y:0,h:gate.h,vx:s*18,vz:-c*18,vy:0,spin:0})
      tour.keys.add('w')
      let height=0
      for(let i=0;i<240;i++){
        tour.advance(1/60)
        const [a]=tour.roads.local(gate,tour.car.x,tour.car.z)
        if(Math.abs(a)<2)height=tour.car.y
        if(a>38)break
      }
      tour.keys.clear()
      return Math.round(height)
    })""")
    assert heights==[6,0,-5], heights
    expect(frame.locator('.drive-ask')).to_contain_text('3 von')
    expect(frame.locator('#driveRadio p')).to_contain_text('eine Verbindung zu')
    # Nobody drives through a house, into the water or off a bridge, and a kerb does not throw the car into the air.
    inside=scene.evaluate("""()=>{
      // A corner may touch a wall for one picture before the car is pushed out.
      let bad=0,high=0,wet=0,before=false
      const {roads,city,car}=tour
      for(const edge of roads.edges){
        const p=roads.pointAt(edge,edge.long*.5)
        for(const turn of [.5,-.7]){
          const h=Math.atan2(p.tx,-p.tz)+turn
          Object.assign(car,{x:p.x,y:p.y,z:p.z,h,vx:Math.sin(h)*32,vz:-Math.cos(h)*32,vy:0,spin:0})
          tour.keys.add('w')
          for(let i=0;i<70;i++){
            tour.advance(1/60)
            const touch=!city.clear(car.x,car.z,car.y+1)
            if(touch&&before)bad++
            before=touch
            if(roads.depth(car.x,car.z)<0&&Math.abs(car.y)<1)wet++
            if(edge.strip.kind==='high')high=Math.max(high,car.y-city.heightAt(car.x,car.z,car.y))
          }
        }
      }
      tour.keys.clear()
      return [bad,wet,high<2.5]
    }""")
    assert inside==[0,0,True], inside
    # Traffic keeps to the streets of every level.
    levels=scene.evaluate("""()=>{
      const seen=new Set();let off=0
      for(let k=0;k<40;k++){go(.5);for(const o of tour.others)if(!o.free){seen.add(o.y>4?'above':o.y<-4?'below':'street');if(tour.roads.locate(o.x,o.z,o.y).off>14)off++}}
      return [seen.size,off]
    }""")
    assert levels[0]>1 and levels[1]==0, levels

    # The orders: an opening that any key skips, then three gates with one allowed port.
    frame.locator('#driveStart').click()
    expect(frame.locator('#drive .level')).to_have_count(5)
    frame.locator('#drive .level[data-level=blackout]').click()
    expect(frame.locator('#drive .levels')).to_be_hidden()
    expect(frame.locator('#driveTitle h2')).to_have_text('Blackout')
    expect(frame.locator('#driveTitle')).to_be_visible()
    # In a blackout only the firewalls that are done give light.
    assert scene.evaluate("()=>[tour.city.mood.grid,tour.lights.cells.value.some(c=>c.goal)].join()")=='1,false'
    scene.press('x')
    expect(frame.locator('#driveTitle')).to_be_hidden()
    expect(frame.locator('#driveWagons div')).to_have_count(3)
    wrong=scene.evaluate("""()=>tour.mission.orders.filter(o=>{
      const allowed=rows.filter(r=>endpoint(r,'Source').id===o.link.a.id&&endpoint(r,'Destination').id===o.link.b.id).flatMap(channels)
      return o.options.length!==3||o.options.some(name=>allowed.includes(name)!==(name===o.answer))
    }).length""")
    assert wrong==0, wrong
    # A hint names the service, never the port.
    ttl=scene.evaluate("()=>tour.mission.ttl")
    scene.press('i')
    expect(frame.locator('#driveRadio p')).to_contain_text('Gesucht ist')
    assert scene.evaluate("()=>tour.mission.ttl")==ttl-5
    # A wrong gate dents the car. The game explains the rule, and the same car goes on.
    result=ride(80,wrong=True)
    assert result['phase']=='wreck' and result['shields']==4, result
    assert scene.evaluate("()=>[tour.car.total,tour.damage].join()")=='false,1'
    scene.evaluate("()=>go(4)")
    expect(frame.locator('#drivePanel h2')).to_contain_text('DENY')
    expect(frame.locator('.drive-rule')).to_contain_text('keine Regel')
    expect(frame.locator('#drivePanel>p button')).to_have_count(1)
    frame.locator('#drivePanel>p button').first.click()
    expect(frame.locator('#drivePanel')).to_be_hidden()
    assert scene.evaluate("()=>[tour.mission.phase,tour.stars].join()")=='drive,1'
    # The wrong gate is walled up now.
    wall=scene.evaluate("""()=>{
      const m=tour.mission,{gate}=tour.stops[m.at],k=tour.names.findIndex(n=>m.orders[m.at].denied.has(n)),[x,z]=tour.roads.beside(gate,-12,(k-1)*11)
      const at={...tour.car},s=Math.sin(gate.h),c=Math.cos(gate.h)
      Object.assign(tour.car,{x,z,y:[6,0,-5][k],h:gate.h,vx:s*16,vz:-c*16,vy:0,spin:0})
      tour.keys.add('w');go(2);tour.keys.clear()
      const [a]=tour.roads.local(gate,tour.car.x,tour.car.z)
      Object.assign(tour.car,at)
      return [a<0,m.shields,m.phase]
    }""")
    assert wall==[True,4,'drive'], wall
    # The patrol comes, and whoever stands still ends up in quarantine.
    # Now and then no car gets through and the search ends by itself, so there is more than one try.
    for attempt in range(5):
        caught=scene.evaluate("""()=>{
          tour.alarm(1)
          const ttl=tour.mission.ttl
          tour.keys.add(' ')
          let time=0
          while(tour.stars&&time<40){go(.5);time+=.5}
          tour.keys.clear()
          return [tour.stars,Math.round(ttl-tour.mission.ttl-time)]
        }""")
        if caught[1]:break
    assert caught[0]==0 and 11<=caught[1]<=13, caught
    # A patch takes one dent out of the car.
    patched=scene.evaluate("""()=>{
      const p=tour.patches[0]
      Object.assign(tour.car,{x:p.x,y:p.y,z:p.z,vx:0,vz:0})
      go(.1)
      return [tour.mission.shields,tour.damage,p.taken].join()
    }""")
    assert patched=='5,0,true', patched
    # Whoever dawdles is attacked, but nobody shoots in front of a firewall.
    slow=scene.evaluate("""()=>{
      const {car,roads,threats,mission:m}=tour,e=roads.edges.find(e=>e.strip.road==='elevated ring'),p=roads.pointAt(e,e.long*.5)
      const stay=q=>Object.assign(car,{x:q.x,y:q.y,z:q.z,vx:0,vz:0,vy:0,spin:0})
      m.rest=0
      let time=0
      while(!threats.active&&time<20){stay(p);go(.25);time+=.25}
      const kind=threats.list.find(o=>o.on)?.kind
      let hits=0
      for(let i=0;i<80;i++){stay(p);go(.25);if(threats.state.flooded)hits++}
      const [x,z]=roads.beside(tour.stops[m.at].gate,-60,0)
      for(let i=0;i<8;i++){stay({x,y:0,z});go(.25)}
      let calm=0
      for(let i=0;i<40;i++){stay({x,y:0,z});go(.25);calm+=threats.shots.length}
      return [time>3&&time<12,kind,hits>3,calm]
    }""")
    assert slow==[True,'flood',True,0], slow
    # The player fires back: a rocket finds its target behind the car, a wall stops whoever drives into it.
    back=scene.evaluate("""()=>{
      const {car,roads,threats}=tour,e=roads.edges.find(e=>e.strip.road==='elevated ring'),out=[]
      for(const use of ['fire','build']){
        threats.clear();threats.reload(true)
        const p=roads.pointAt(e,e.long*.5),h=Math.atan2(p.tx,-p.tz)
        Object.assign(car,{x:p.x,y:p.y,z:p.z,h,vx:p.tx*14,vz:p.tz*14,vy:0,spin:0})
        tour.keys.add('w')
        threats.call('flood')
        const [a,...rest]=threats.list.filter(o=>o.on)
        for(const o of rest)o.on=false
        Object.assign(a,{x:p.x-p.tx*24,y:p.y,z:p.z-p.tz*24,h,vx:p.tx*14,vz:p.tz*14,wait:99})
        tour.arm(use)
        go(use==='fire'?1:2.5)
        tour.keys.clear()
        out.push(a.on)
      }
      return out
    }""")
    assert back==[False,False], back
    # A man in the middle forges the display, never the gates.
    forged=scene.evaluate("""()=>{
      tour.threats.clear();tour.threats.state.forged=1;go(.05)
      const shown=[...document.querySelectorAll('#driveWagons b')].map(b=>b.textContent)
      const wrong=shown.filter((name,k)=>name!==tour.names[k]&&name!==tour.names[2-k]).length
      go(1.2)
      const after=[...document.querySelectorAll('#driveWagons b')].map(b=>b.textContent)
      return [wrong>0,[...after].sort().join()===[...tour.names].sort().join(),after[1]===tour.names[1]]
    }""")
    assert forged==[True,True,True], forged
    # A zero-day charges a pulse. A wall in between keeps it away.
    pulse=scene.evaluate("""()=>{
      const {car,roads,threats}=tour,e=roads.edges.find(e=>e.strip.road==='elevated ring'),out=[]
      for(const wall of [false,true]){
        threats.clear();threats.reload(true);threats.state.cut=0
        const p=roads.pointAt(e,e.long*.5),h=Math.atan2(p.tx,-p.tz)
        const hold=()=>Object.assign(car,{x:p.x,y:p.y,z:p.z,h,vx:0,vz:0,vy:0,spin:0})
        hold();threats.call('zero')
        const boss=threats.list.find(o=>o.on&&o.kind==='zero')
        const near=()=>Object.assign(boss,{x:p.x-p.tx*20,y:p.y,z:p.z-p.tz*20,h,vx:0,vz:0,vy:0})
        near();boss.wait=0
        let cut=0
        if(wall)tour.arm('build')
        for(let i=0;i<150;i++){hold();if(boss.on&&boss.pulse<0)near();tour.advance(1/60);cut=Math.max(cut,threats.state.cut)}
        out.push(cut>0)
      }
      threats.clear()
      return out
    }""")
    assert pulse==[True,False], pulse
    # A boost strip makes the car faster, and tricks in quick succession count more.
    fast=scene.evaluate("""()=>{
      const {car,show,mission:m}=tour,s=show.strips[0],p=tour.roads.pointAt(s.edge,s.edge.long*.5)
      const flow=m.flow
      const h=Math.atan2(p.tx,-p.tz),before=m.score
      let best=0
      for(const off of s.off){
        s.back=0
        const x=s.x-p.tz*off,z=s.z+p.tx*off
        Object.assign(car,{x:x-p.tx*9,y:s.y,z:z-p.tz*9,h,vx:p.tx*20,vz:p.tz*20,vy:0,spin:0})
        for(let i=0;i<50;i++){tour.advance(1/60);best=Math.max(best,car.speed)}
      }
      return [best>25,m.score>before,m.bestFlow>=2]
    }""")
    assert fast==[True,True,True], fast
    # Pause stops the clock.
    scene.press('Escape')
    expect(frame.locator('#drivePanel h2')).to_have_text('Pause')
    assert scene.evaluate("()=>{const t=tour.mission.ttl;go(1);return t-tour.mission.ttl}")==0
    frame.locator('#drivePanel').get_by_role('button',name='Weiter').click()

    # All orders with the real physics.
    scene.evaluate("()=>{tour.startMission()}")
    result=ride(260)
    print(result)
    assert result['phase']=='finale' and result['first']==6 and result['shields']==5, result
    scene.evaluate("()=>go(11)")
    expect(frame.locator('#drivePanel h2')).to_have_text('Alle Pakete zugestellt')
    expect(frame.locator('#drivePanel li')).to_have_count(6)
    expect(frame.locator('.drive-rank')).to_have_text(re.compile('^[SAB]$'))
    assert scene.evaluate("()=>tour.lights.cells.value.filter(c=>c.goal).length")==6
    # The stars stay with their shift.
    frame.locator('#drivePanel').get_by_role('button',name='Schichten').click()
    expect(frame.locator('#drive .level[data-level=blackout] .on')).to_have_count(frame.locator('#drivePanel .on').count())
    expect(frame.locator('#drive .level[data-level=night] .on')).to_have_count(0)
    # Every shift has its own weather. Snow gives less grip, and the way can be driven all the same.
    frame.locator('#drive .level[data-level=snow]').click()
    scene.press('x')
    assert scene.evaluate("()=>[tour.city.grip<.7,tour.city.flakes.visible,tour.city.rain.visible].join()")=='true,true,false'
    assert scene.evaluate("()=>tour.mission.orders.filter(o=>/AHV/.test(rows.find(r=>endpoint(r,'Source').id===o.link.a.id&&endpoint(r,'Destination').id===o.link.b.id&&channels(r).includes(o.answer)).Product)).length")>=4
    result=ride(300)
    print(result)
    assert result['phase']=='finale' and result['first']==5, result
    scene.evaluate("()=>go(11)")
    expect(frame.locator('#drivePanel').get_by_role('button',name='Weiter: Blackout')).to_be_visible()
    # The choice of the picture quality reaches the city.
    button=frame.locator('#quality')
    expect(button).to_contain_text('Auto')
    levels=[]
    for name in ('Ultra','Hoch','Sparsam','Auto'):
        button.evaluate('el=>el.click()')
        expect(button).to_contain_text(name)
        levels.append(scene.evaluate("()=>[tour.pace.level,tour.pace.ultra,tour.pace.ratio(1000,600)]"))
    assert levels[0]==[0,True,2] and levels[1]==[0,False,1] and levels[2][0]>1 and not levels[3][1], levels
    scene.evaluate("()=>draw(performance.now())")
    page.set_viewport_size({'width':390,'height':808})
    assert frame.locator('body').evaluate('el=>el.scrollWidth<=el.clientWidth')
    page.set_viewport_size({'width':1366,'height':890})
    # The fifth DENY turns the car into scrap.
    result=scene.evaluate("""()=>{
      tour.startMission('blackout')
      tour.mission.shields=1
      return tour.mission.phase
    }""")
    result=ride(80,wrong=True)
    assert result['phase']=='wreck' and result['shields']==0 and scene.evaluate("()=>tour.car.total"), result
    scene.evaluate("()=>go(4)")
    expect(frame.locator('#drivePanel h2')).to_contain_text('Totalschaden')
    scene.evaluate("()=>{tour.startMission()}")
    ride(260)
    scene.evaluate("()=>go(11)")
    # A result leads back to its rule in the walkthrough.
    port=frame.locator('#drivePanel li b').nth(2).text_content()
    frame.locator('#drivePanel li button').nth(2).click()
    expect(frame.locator('body')).not_to_have_class(re.compile(r'\b(drive|mission)\b'))
    expect(frame.locator('#world')).to_be_visible()
    expect(frame.locator('#ports [aria-pressed=true]')).to_have_text(port)
    # A filter during a mission ends it cleanly, and Escape leaves the city.
    scene.evaluate("()=>{tour.frame=()=>{}}")
    frame.locator('#driveMode').click()
    expect(frame.locator('body')).to_have_class(re.compile(r'\bdrive\b'))
    frame.locator('#drive .level').first.click()
    scene.evaluate("()=>{$('query').value='443';filter()}")
    expect(frame.locator('body')).not_to_have_class(re.compile(r'\bmission\b'))
    scene.press('Escape')
    expect(frame.locator('#city')).to_be_hidden()
    assert not errors, errors
    service.should_exit=True
    print('Firewall City checks passed')
