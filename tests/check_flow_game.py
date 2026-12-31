"""Checks of the walkthrough game in NutaFlow 3D. Run with Playwright, CHROME and the smoke-test PYTHONPATH."""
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
    scene.evaluate("""()=>{
      window.draw=tour.frame.bind(tour)
      tour.frame=()=>{}
      window.go=seconds=>{for(let i=0;i<seconds*60;i++)tour.advance(1/60)}
    }""")

    # Runs until the end of the mission, or until the packet boards the glider.
    whole_mission="""()=>{
      for(let i=0;i<120*150&&tour.mission.phase!=='over'&&!tour.player.fly;i++){
        const p=tour.player,k=tour.keys,near=clamp(Math.round(p.s/44),0,tour.stops.length-1),stop=tour.stops[near]
        const u=stop.kind==='foot'&&p.s>near*44-12&&p.s<near*44+3?stop.doors.find(d=>d.right).u:0
        k.add('w');k.delete('a');k.delete('d')
        if(u-p.u>.25)k.add('d')
        else if(u-p.u<-.25)k.add('a')
        const ramp=tour.stops[Math.floor(p.s/44)]?.ramp
        const jump=ramp?.kind==='gap'?p.s>ramp.at-3.4&&p.s<ramp.at:
          ['beams','bugs','spin'].includes(ramp?.kind)&&ramp.spots.some(s=>Math.abs(p.s-s+2.3)<.45)
        if(jump&&p.grounded)tour.jump()
        tour.advance(1/120)
      }
      tour.keys.clear()
      const {reason,first,shields,ttl,elapsed}=tour.mission
      return {reason,first,shields,ttl,elapsed,gates:tour.stops.length}
    }"""

    # Flies through the trench with the keys of a player. Looks two seconds ahead and picks the closest place that
    # no obstacle touches, then steers for the right port.
    flight="""seconds=>{
      const F=tour.flight,p=tour.player,k=tour.keys
      let goal=[0,11]
      for(let i=0;i<120*seconds&&tour.mission.phase!=='over';i++){
        const stop=tour.stops.find(s=>!s.solved)
        if(i%6===0&&stop){
          const left=stop.at-p.s,speed=Math.max(p.vs,20),port=stop.doors.find(d=>d.right)
          const want=left<130||stop.kind==='core'&&left<255?[port.u,port.h]:[0,11]
          const [thing]=stop.things.filter(t=>t.s>p.s-3&&t.s<p.s+speed*1.9).sort((a,b)=>a.s-b.s)
          let best=Infinity
          goal=want
          if(thing)for(let u=-11.4;u<=11.5;u+=1.9)for(let h=2;h<=20.5;h+=1.85){
            const time=Math.max(0,(thing.s-p.s)/speed)
            if([-.06,0,.06].some(d=>F.touches(thing,u,h,F.clock+time+d,2,1.2)))continue
            const late=Math.max(Math.abs(u-p.u)/22,Math.abs(h-p.h)/18)>time
            const cost=Math.hypot(u-p.u,h-p.h)+late*40+.3*Math.hypot(u-want[0],h-want[1])
            if(cost<best){best=cost;goal=[u,h]}
          }
        }
        const du=goal[0]-p.u-p.vu*.12,dh=goal[1]-p.h-F.state.vh*.12
        for(const [key,on] of [['d',du>.35],['a',du<-.35],['w',dh>.35],['s',dh<-.35],[' ',!(stop?.kind==='core'&&stop.at-p.s<252)]])
          on?k.add(key):k.delete(key)
        if(F.state.lock?.q===1&&stop.doors[F.state.lock.k].right)F.trigger()
        tour.advance(1/120)
      }
      k.clear()
      const {reason,first,shields,ttl}=tour.mission
      return {reason,first,shields,ttl}
    }"""

    # Exploring: gates open, every passed path counts, buttons and map lead to a path.
    total=scene.evaluate("()=>bundles.length")
    assert total>5
    expect(frame.locator('#position')).to_have_text(f'1 / {total}')
    expect(frame.locator('.game-ask')).to_contain_text('0 von')
    scene.evaluate("()=>{tour.keys.add('w');go(4.6);tour.keys.clear()}")
    assert scene.evaluate("()=>tour.player.s")>30
    expect(frame.locator('#position')).to_have_text(f'2 / {total}')
    expect(frame.locator('.game-ask')).to_contain_text('1 von')
    scene.evaluate("()=>{go(1);tour.jump();go(.2)}")
    assert not scene.evaluate("()=>tour.player.grounded")
    # The calm tour has no second jump in the air.
    assert scene.evaluate("()=>{tour.jump();tour.dash();tour.slam();go(.1);return tour.player.vy}")<3
    scene.evaluate("()=>go(1)")
    assert scene.evaluate("()=>tour.player.grounded")
    # Height still follows the port, and choosing another port moves the ground under the player.
    scene.press('m')
    expect(frame.locator('#mapStops .seen')).to_have_count(1)
    frame.locator('#mapStops button').first.click()
    expect(frame.locator('#position')).to_have_text(f'1 / {total}')
    frame.locator('#ports').get_by_text('TCP 22',exact=True).click()
    assert scene.evaluate("()=>activeBundle.level===portHeight('TCP 22')")
    scene.evaluate("()=>go(.1)")
    assert scene.evaluate("()=>Math.abs(tour.player.y-portHeight('TCP 22'))<.01")
    # Without a run-up nobody walks through bricks.
    scene.evaluate("()=>{tour.player.s=-3;tour.player.u=4;tour.keys.add('w');go(1);tour.keys.clear()}")
    assert scene.evaluate("()=>tour.player.s")<-.9

    # A mission asks only for ports that decide something, and never shows the answer.
    frame.locator('#missionStart').click()
    expect(frame.locator('body')).to_have_class(re.compile(r'\bmission\b'))
    for hidden in ('.portline','#panel','#products','#heightKey','#stops'):
        expect(frame.locator(hidden)).to_be_hidden()
    wrong=scene.evaluate("""()=>tour.stops.filter(stop=>{
      const {a,b}=stop.link
      const allowed=rows.filter(r=>endpoint(r,'Source').id===a.id&&endpoint(r,'Destination').id===b.id).flatMap(channels)
      return stop.doors.length!==3||stop.doors.filter(d=>d.right).length!==1||
        stop.doors.some(d=>allowed.includes(d.label)!==d.right)
    }).length""")
    assert wrong==0, wrong
    # A wrong port costs a shield and throws the player back, the right one opens.
    scene.evaluate("""()=>{
      go(2.6)
      window.enter=right=>{
        const i=tour.stops.findIndex(s=>!s.solved)
        const door=tour.stops[i].doors.find(d=>d.right===right&&!d.denied)
        Object.assign(tour.player,{s:i*44-3,u:door.u,hurt:0})
        tour.keys.add('w');go(.5);tour.keys.clear();go(1)
      }
      enter(false)
    }""")
    assert scene.evaluate("()=>[tour.mission.shields,tour.stops[0].solved].join()")=='2,false'
    assert scene.evaluate("()=>tour.player.s")<-3
    expect(frame.locator('.game-ports .denied')).to_have_count(1)
    scene.evaluate("()=>enter(true)")
    assert scene.evaluate("()=>tour.stops[0].solved&&tour.mission.score>=100&&tour.mission.first===0")
    # Pause stops the clock.
    scene.press('Escape')
    expect(frame.locator('#gamePanel')).to_be_visible()
    before=scene.evaluate("()=>{const t=tour.mission.ttl;go(1);return t-tour.mission.ttl}")
    assert before==0
    frame.locator('#gamePanel').get_by_role('button',name='Weiter').click()
    expect(frame.locator('#gamePanel')).to_be_hidden()
    # A gap without a jump costs time and puts the player back on the ramp.
    fell=scene.evaluate("""()=>{
      const i=tour.stops.findIndex(s=>s.ramp.kind==='gap'),ttl=tour.mission.ttl
      Object.assign(tour.player,{s:tour.stops[i].ramp.at,u:0,vs:0})
      go(2)
      return [ttl-tour.mission.ttl,tour.player.grounded,tour.player.s<tour.stops[i].ramp.at]
    }""")
    assert 6.9<fell[0]<7.1 and fell[1] and fell[2], fell
    # Three wrong ports end the run.
    scene.evaluate("()=>{enter(false);enter(false)}")
    expect(frame.locator('#gamePanel h2')).to_have_text('Paket verworfen')

    # A whole mission with the real physics: it can be won at walking pace.
    # A fixed order of questions and obstacles keeps the result the same in every run.
    scene.evaluate("()=>{let n=7;Math.random=()=>(n=n*16807%2147483647)/2147483647}")
    frame.locator('#gamePanel').get_by_role('button',name='Nochmal').click()
    result=scene.evaluate(whole_mission)
    print(result)
    assert result['reason']=='delivered' and result['first']==result['gates']==10 and result['shields']==3, result
    expect(frame.locator('#gamePanel h2')).to_have_text('Paket zugestellt')
    expect(frame.locator('#gamePanel li')).to_have_count(10)
    expect(frame.locator('.game-rank')).to_have_text('S')
    # A result leads back to its rule.
    port=frame.locator('#gamePanel li b').nth(3).text_content()
    frame.locator('#gamePanel li button').nth(3).click()
    expect(frame.locator('body')).not_to_have_class(re.compile(r'\bmission\b'))
    expect(frame.locator('#ports [aria-pressed=true]')).to_have_text(port)

    # Real Game Mode. The calm tour above has none of this.
    assert scene.evaluate("()=>!tour.stops[0].blocks&&!tour.stops[0].bugs")
    expect(frame.locator('#guideOpen')).to_be_hidden()
    scene.evaluate("()=>{tour.player.u=0;tour.player.s=18;tour.keys.add('d');go(1);tour.keys.clear()}")
    assert scene.evaluate("()=>tour.player.grounded"), 'The calm tour has no edge to fall from'
    frame.locator('#realMode').click()
    expect(frame.locator('#realMode')).to_have_attribute('aria-pressed','true')
    scene.evaluate("""()=>{
      const b=bundles.find(b=>b.ports.size>2)
      show(b.row,b.channel)
      window.gate=b.slot
      Object.assign(tour.player,{s:gate*44-9,u:-1})
      go(.1)
    }""")
    expect(frame.locator('#gameGuide')).to_be_visible()
    count=scene.evaluate("()=>bundles[gate].ports.size")
    expect(frame.locator('#guideText details')).to_have_count(count)
    frame.locator('#guideText summary').nth(1).click()
    expect(frame.locator('#guideText details').nth(1).locator('.note')).to_contain_text('In der Regel steht')
    # The keyboard still runs the game after a click into the explanation.
    page.keyboard.press('Escape')
    expect(frame.locator('#gameGuide')).to_be_hidden()
    # A block hit from below opens its port.
    hit=scene.evaluate("""()=>{
      const block=tour.stops[gate].blocks[1]
      Object.assign(tour.player,{s:gate*44-4.2,u:block.u,vs:0,vu:0})
      tour.jump();go(.5)
      return block.port
    }""")
    expect(frame.locator('#guideText details[open] b')).to_have_text(hit)
    # A short press is enough to reach a block, and a second jump in the air leads on top of it.
    top=scene.evaluate("""()=>{
      const stop=tour.stops[gate],block=stop.blocks[1],p=tour.player,step=n=>{for(let i=0;i<n;i++)tour.advance(1/120)}
      const stand=s=>{tour.keys.clear();Object.assign(p,{s,u:block.u,y:stop.level,vs:0,vu:0,vy:0,grounded:true});step(2)}
      const press=()=>{tour.keys.delete(' ');scene.focus();tour.key(new KeyboardEvent('keydown',{key:' '}))}
      stand(stop.at-4.2)
      press();step(8);tour.keys.clear();step(24)
      const bumped=block.bump>0
      stand(stop.at-12)
      p.vs=10;tour.keys.add('w')
      press();step(30);press()
      for(let i=0;i<200&&!p.grounded;i++){step(1);if(p.s>stop.at-4.4)tour.keys.delete('w')}
      tour.keys.clear();step(30)
      return [bumped,p.grounded,p.y-stop.level]
    }""")
    assert top[0] and top[1] and abs(top[2]-3.45)<.01, top
    # The second jump also saves whoever has just run past the edge.
    saved=scene.evaluate("""()=>{
      const p=tour.player
      Object.assign(p,{s:gate*44+18,u:0,y:99,vs:0,vu:0})
      while(!p.grounded||p.y>98)tour.advance(1/120)
      const deck=p.y
      p.u=3.8
      go(.3)
      const below=p.y<deck-.8
      tour.keys.add('a');tour.jump();go(.9);tour.keys.clear();go(.3)
      return [below,p.grounded&&Math.abs(p.y-deck)<.01,Math.abs(p.u)<3]
    }""")
    assert saved==[True,True,True], saved
    # Past the edge the player falls and comes back.
    fall=scene.evaluate("""()=>{
      Object.assign(tour.player,{s:gate*44+14.5,u:0,vs:0,vu:0})
      tour.keys.add('d');go(1.3);tour.keys.clear()
      const falling=tour.player.falling
      go(1.5)
      return [falling,tour.player.grounded,Math.abs(tour.player.u)<.01]
    }""")
    assert fall==[True,True,True], fall
    # A jump on a bug squashes it.
    stomp=scene.evaluate("""()=>{
      const stop=tour.stops.find(s=>s.bugs?.length),bug=stop.bugs[0]
      // The bug walks from side to side, so the player drops until it is below.
      for(let k=0;k<12&&!bug.flat;k++){
        Object.assign(tour.player,{s:bug.s,u:0,y:tour.player.y+3,vy:-1,vs:0,vu:0,hurt:0,grounded:false})
        if(!k)tour.player.y=stop.level+4
        for(let i=0;i<70&&!bug.flat;i++)tour.advance(1/120)
      }
      return Boolean(bug.flat)
    }""")
    assert stomp
    # A spring throws the packet over the ramp, onto the ground again and along a chain of coins.
    moves=scene.evaluate("""()=>{
      const p=tour.player,step=n=>{for(let i=0;i<n;i++)tour.advance(1/120)}
      const stand=s=>{tour.keys.clear();Object.assign(p,{s,u:0,y:99,vs:0,vu:0,vy:0,hurt:0,grounded:false});while(!p.grounded||p.y>90)step(1)}
      const spring=tour.stops.find(s=>s.ramp.kind==='spring')
      stand(spring.ramp.at-4)
      tour.keys.add('w')
      let top=0
      const from=p.y
      for(let i=0;i<300;i++){step(1);top=Math.max(top,p.y-from)}
      const landed=p.grounded&&p.s>spring.ramp.at+9&&spring.bits.filter(b=>b.taken).length>4
      // The turning bar throws back whoever walks into it, and a jump clears it.
      const spin=tour.stops.find(s=>s.ramp.kind==='spin'),pass=jump=>{
        stand(spring.ramp.at-6);stand(spin.ramp.at-9)
        tour.keys.add('w')
        let hurt=0
        for(let i=0;i<200;i++){if(jump&&p.grounded&&Math.abs(p.s-spin.ramp.spots[0]+2.3)<.45)tour.jump();step(1);hurt=Math.max(hurt,p.hurt)}
        return hurt>0
      }
      const bar=[pass(false),pass(true)]
      // A dash runs through a bug, a dive shakes the ground around it.
      const bugs=tour.stops.filter(s=>s.bugs?.some(b=>!b.flat)).slice(0,2),out=[]
      for(const [k,stop] of bugs.entries()){
        const bug=stop.bugs.find(b=>!b.flat)
        stand(bug.s-3)
        if(k){tour.jump();step(30);tour.slam();step(60)}
        else for(let i=0;i<40&&!bug.flat;i++){p.rest=0;stand(bug.s-2.4);p.heading=0;tour.dash();step(30)}
        out.push(Boolean(bug.flat))
      }
      tour.keys.clear()
      return [top>3,landed,...bar,...out]
    }""")
    assert moves==[True,True,True,False,True,True], moves
    # R takes off and lands. The glider passes over the walls, and the gates below open.
    scene.press('r')
    flown=scene.evaluate("""()=>{
      const from=tour.player.s
      go(1);tour.keys.add('shift');go(6);tour.keys.clear()
      return [tour.player.fly,tour.player.s-from,tour.stops.filter(s=>s.doors[0].wanted).length]
    }""")
    assert flown[0] and flown[1]>120 and flown[2]>3, flown
    expect(frame.locator('#flyButton')).to_have_text('Landen (R)')
    scene.press('r')
    assert scene.evaluate("()=>{go(1.5);return !tour.player.fly&&tour.player.grounded}")

    # The trench run: a story first, any key skips it. Three firewalls on foot, six in flight, the core at the end.
    frame.locator('#missionStart').click()
    expect(frame.locator('#game .level')).to_have_count(5)
    expect(frame.locator('#game .level-next')).to_have_count(1)
    frame.locator('#game .level[data-level=route]').click()
    expect(frame.locator('#gameStory')).to_contain_text('Eine neue Route')
    assert scene.evaluate("()=>{const ttl=tour.mission.ttl;go(2);return tour.mission.ttl===ttl}")
    scene.press('x')
    expect(frame.locator('#gameStory')).to_be_hidden()
    assert scene.evaluate("()=>tour.stops.map(s=>s.kind).join()")=='foot,foot,foot'+',fly'*6+',core'
    # Hints name the service, never a port, and cost time.
    scene.evaluate("()=>go(2.6)")
    ttl=scene.evaluate("()=>tour.mission.ttl")
    assert 63<ttl<=64, ttl
    scene.press('i')
    expect(frame.locator('#guideText')).to_contain_text('Gesucht ist')
    assert scene.evaluate("()=>tour.mission.ttl")==ttl-5
    assert not re.search(r'\d{3,}',frame.locator('#guideText').text_content())
    scene.press('i')
    result=scene.evaluate(whole_mission)
    assert result['first']==3 and result['ttl']==255 and scene.evaluate("()=>tour.player.fly"), result
    expect(frame.locator('#gameComputer')).to_be_visible()
    # A wrong port throws the glider back far enough to choose again.
    wrong=scene.evaluate("""()=>{
      go(2)
      const stop=tour.stops[3],port=stop.doors.find(d=>!d.right)
      stop.things=[]
      Object.assign(tour.player,{s:stop.at-24,u:port.u,h:port.h,vu:0})
      let back=0
      for(let i=0;i<150;i++){tour.advance(1/120);back=Math.max(back,stop.at-tour.player.s)}
      return [tour.mission.shields,stop.solved,port.denied,back>24]
    }""")
    assert wrong==[2,False,True,True], wrong
    # In flight the hint comes over the radio.
    scene.press('i')
    expect(frame.locator('#gameRadio')).to_contain_text('Gesucht ist')
    result=scene.evaluate("(_,seconds)=>("+flight+")(seconds)",260)
    print('trench',result)
    assert result['reason']=='delivered' and result['first']==9 and result['shields']==2, result
    expect(frame.locator('#gamePanel')).to_contain_text('ein Cluster geworden')
    # The result keeps its stars and leads to the next episode. Every episode can be flown to its end.
    assert scene.evaluate("()=>JSON.parse(localStorage.getItem('nutaflow_walk_levels')).route.stars")>=2
    frame.locator('#gamePanel').get_by_role('button',name='Weiter: iSCSI schlägt zurück').click()
    expect(frame.locator('#gameStory')).to_contain_text('Episode 3260')
    scene.press('x')
    for name,special,world in (('iscsi','walkers','ice'),('ssh','race','desert'),('dns','clones','city'),('prism','worm','works')):
        scene.evaluate("(_,name)=>tour.episode.key===name||tour.startMission(name)",name)
        legs=scene.evaluate("()=>tour.stops.map(s=>s.leg).filter(Boolean)")
        assert special in legs and len(legs)==7 and legs[-1]=='core', legs
        result=scene.evaluate(whole_mission)
        assert result['first']==3, result
        result=scene.evaluate("(_,seconds)=>("+flight+")(seconds)",300)
        print(name,result,round(scene.evaluate('()=>tour.mission.elapsed')))
        assert result['reason']=='delivered' and result['first']>=9 and result['shields']>=2, result
    expect(frame.locator('#gamePanel')).to_contain_text('leuchtet ein Prisma')
    frame.locator('#gamePanel').get_by_role('button',name='Episoden').click()
    expect(frame.locator('.levels-sum')).to_contain_text('/ 15')
    assert scene.evaluate("()=>!tour.mission&&tour.choosing")
    page.keyboard.press('Escape')
    assert scene.evaluate("()=>!tour.choosing")
    scene.evaluate("()=>{tour.startMission('route');tour.leave()}")
    # At the core a wrong port costs a shield, and whoever does not fire flies around once more.
    core=scene.evaluate("""()=>{
      tour.startMission();go(2.6)
      for(const stop of tour.stops.slice(0,9))stop.solved=stop.passed=true
      const stop=tour.stops[9],port=stop.doors.find(d=>!d.right),p=tour.player
      Object.assign(p,{s:3*44-3,u:0});go(2.4)
      Object.assign(p,{s:stop.at-200,u:port.u,h:port.h,vu:0,hurt:0});go(.8)
      const locked=tour.flight.state.lock?.q
      tour.flight.trigger();go(1.5)
      const shields=tour.mission.shields
      go(1.2)
      const back=stop.at-p.s
      Object.assign(p,{s:stop.at-54,u:0,h:13});go(.3)
      return [locked,shields,port.denied,back>200,stop.at-p.s>200,tour.mission.phase]
    }""")
    assert core==[1,2,True,True,True,'run'], core
    # Without thrust there is time to read the ports in front of a firewall. T brings the pro speed.
    approach="""()=>[[],['shift']].map(keys=>{
      const stop=tour.stops[3],p=tour.player
      Object.assign(p,{s:stop.at-125,u:0,h:11,vs:20,vu:0,hurt:0,boost:0})
      keys.forEach(k=>tour.keys.add(k))
      let steps=0
      while(stop.at-p.s>12&&steps<3000){tour.advance(1/120);steps++}
      tour.keys.clear()
      return steps/120
    })"""
    scene.evaluate("()=>{tour.startMission();go(2.6);for(const s of tour.stops.slice(0,3))s.solved=s.passed=true;tour.player.s=3*44-3;go(2.4)}")
    expect(frame.locator('#proSpeed')).to_have_attribute('aria-pressed','false')
    calm,thrust=scene.evaluate(approach)
    scene.press('t')
    expect(frame.locator('#proSpeed')).to_have_attribute('aria-pressed','true')
    pro,full=scene.evaluate(approach)
    print('time to read',[round(x,1) for x in (calm,thrust,pro,full)])
    assert calm>10 and thrust<6 and pro<6 and full<pro, (calm,thrust,pro,full)
    scene.press('t')
    scene.evaluate("()=>tour.leave()")
    assert scene.evaluate("()=>!tour.player.fly&&!tour.mission")
    frame.locator('#realMode').click()
    assert scene.evaluate("()=>!tour.stops[0].blocks")
    # Something is drawn, and a filter during a mission ends it cleanly.
    scene.evaluate("()=>{tour.draw();draw(performance.now(),true)}")
    frame.locator('#missionStart').click()
    scene.evaluate("()=>{$('query').value='443';filter()}")
    expect(frame.locator('body')).not_to_have_class(re.compile(r'\bmission\b'))
    expect(frame.locator('.game-ports .on')).to_contain_text('443')
    page.set_viewport_size({'width':390,'height':808})
    assert frame.locator('body').evaluate('el=>el.scrollWidth<=el.clientWidth')
    expect(frame.locator('#walkJump')).to_be_visible()
    scene.focus()
    scene.press('Escape')
    expect(frame.locator('#world')).to_be_hidden()
    expect(frame.locator('[data-mode="overview"]')).to_have_attribute('aria-pressed','true')
    assert not errors, errors
    service.should_exit=True
    print('Walkthrough game checks passed')
