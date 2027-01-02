"""Checks of Dæmon, the dungeon in NutaFlow 3D. Run with Playwright, CHROME and the smoke-test PYTHONPATH."""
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

    # A player who strikes everybody without a rule and lets the others pass
    player=r"""()=>{
      const {mission:m,hero:h,dungeon:d,power}=tour
      if(!m||m.phase!=='play')return
      const far=o=>Math.hypot(o.x-h.x,o.z-h.z),near=tour.foes.filter(f=>!f.dead&&f.rise<.5).sort((a,b)=>far(a)-far(b))[0]
      tour.mouse.inside=tour.mouse.down=false
      if(h.life<power.most*.45)tour.key({key:'q',code:'KeyQ',preventDefault(){}})
      if(h.offer)tour.wear(h.offer)
      if(near&&far(near)<8){
        Object.assign(tour.mouse,{wx:near.x,wz:near.z})
        if(h.level>1&&far(near)<3&&!h.cool.slam&&h.mana>40)tour.cast.slam()
        else if(!h.cool.wall&&h.mana>60)tour.cast.wall()
      }
      if(h.hit>0)return
      const bad=tour.services.filter(s=>!s.good&&s.mode==='walk').sort((a,b)=>far(a)-far(b))[0],thing=tour.things.find(o=>o.kind==='scroll'||o.kind==='item')
      h.target=null
      if(near&&far(near)<2.6)h.target=near
      else if(bad)h.target=bad
      else if(thing)h.goal={x:thing.x,z:thing.z}
      else if(near)h.target=near
      else if(m.rooms[m.at].mode==='done')h.goal={x:d.rooms[m.at+1].x,z:d.rooms[m.at+1].z}
    }"""

    expect(frame.locator('#crypt')).to_be_hidden()
    frame.locator('#cryptMode').click()
    # Digging the dungeon takes a moment without a graphics card.
    expect(frame.locator('body')).to_have_class(re.compile(r'\bcrypt\b'),timeout=60000)
    for hidden in ('#world','#city','.portline','#realMode','#driveMode','#products'):
        expect(frame.locator(hidden)).to_be_hidden()
    expect(frame.locator('#cryptHud .level')).to_have_count(5)
    scene.evaluate("""(_,text)=>{
      window.draw=tour.frame.bind(tour)
      tour.frame=()=>{}
      // A fixed order of chances keeps the result the same in every run.
      let n=23757
      Math.random=()=>(n=n*16807%2147483647)/2147483647
      window.player=eval(text)
      window.go=(seconds,play)=>{for(let i=0;i<seconds*30;i++){if(play)player();tour.advance(1/30)}}
      // Where a point of the dungeon is on the page
      window.at=o=>{const v=tour.lens.position.clone().set(o.x,1,o.z).project(tour.lens),r=document.querySelector('#crypt').getBoundingClientRect();return {x:(v.x*.5+.5)*r.width,y:(.5-v.y*.5)*r.height}}
    }""",player)
    frame.locator('#cryptHud .level').first.click()
    expect(frame.locator('#cryptTitle')).to_be_visible()
    # A click skips the title.
    frame.locator('#crypt').click(position={'x':500,'y':300})
    expect(frame.locator('#cryptTitle')).to_be_hidden()
    expect(frame.locator('#cryptMode')).to_be_hidden()
    assert frame.locator('#cryptCodex li').count()>0

    # The codex says what the matrix says: whoever may pass has a rule, everybody else has none.
    assert scene.evaluate("""()=>{
      const split=name=>{const m=name.match(/^(TCP|UDP) (\\d+)(?:-(\\d+))?$/);return m&&[m[1],+m[2],+(m[3]||m[2])]}
      const allows=(rule,port)=>{const a=split(rule),b=split(port);return Boolean(a&&b&&a[0]===b[0]&&a[1]<=b[1]&&a[2]>=b[2])}
      return tour.mission.rooms.every(r=>{
        const rules=rows.filter(row=>endpoint(row,'Source').id===r.codex.link.a.id&&endpoint(row,'Destination').id===r.codex.link.b.id).flatMap(channels)
        return rules.length&&r.codex.lines.every(l=>rules.includes(l.channel))&&r.codex.allowed.every(p=>rules.includes(p))&&!r.codex.wrong.some(p=>rules.some(rule=>allows(rule,p)))
      })
    }""")

    # Two services walk to the altar. A wall of fire on their way burns only the one without a rule.
    def walkers():
        scene.evaluate("""()=>{
          const m=tour.mission,r=m.rooms[0],room=tour.dungeon.rooms[0],h=tour.hero
          tour.foes.length=tour.services.length=tour.walls.length=0
          r.queue=[{good:true,channel:r.codex.allowed[0]},{good:false,channel:r.codex.wrong[0]}];r.next=0;r.waves=[];r.clock=0
          go(1/30);r.next=0;go(1/30)
          tour.services.forEach((s,i)=>Object.assign(s,{x:h.x+2.2+i*1.6,z:h.z-.6-i*.9,gone:0}))
          go(1/30)
        }""")
        return scene.evaluate("()=>tour.services.map(s=>s.good)")
    assert walkers()==[True,False]
    target=scene.evaluate("()=>{const [a,b]=tour.services;return at({x:(a.x+b.x)/2,z:(a.z+b.z)/2})}")
    frame.locator('#crypt').click(position=target,button='right')
    result=scene.evaluate("""()=>{
      const w=tour.walls[0],[good,bad]=tour.services
      for(const s of [good,bad])Object.assign(s,{x:w.x+(s===bad?w.ux*.8:0),z:w.z+(s===bad?w.uz*.8:0)})
      go(.1)
      return [tour.walls.length,tour.services.includes(good),good.passed,good.mode,tour.services.includes(bad),tour.foes[0]?.kind,tour.mission.right,tour.mission.wrong]
    }""")
    assert result==[1,True,True,'walk',False,'daemon',1,0], result

    # The sword: a click on somebody without a rule takes the cloak away, a click on somebody with a rule is a false positive.
    walkers()
    scene.evaluate("()=>{tour.mission.right=0}")
    for who,answer in ((1,'DENY'),(0,'FALSE')):
        spot=scene.evaluate("(_,i)=>{const s=tour.services.find(s=>s.good===!i);Object.assign(s,{x:tour.hero.x+1.6,z:tour.hero.z+(i?.3:-.3)});for(const o of tour.services)if(o!==s)Object.assign(o,{x:tour.hero.x-5,z:tour.hero.z});tour.foes.length=0;tour.view.x=tour.hero.x;go(1/30);return at(s)}",who)
        frame.locator('#crypt').click(position=spot)
        state_=scene.evaluate("()=>{go(.9);const m=tour.mission;return [m.right,m.wrong,tour.foes.filter(f=>f.kind==='daemon').length]}")
        assert state_==([1,0,1] if who else [1,1,0]), (answer,state_)
    expect(frame.locator('#cryptRadio p')).to_contain_text('steht im Codex')

    # A click on the floor walks there, and the knight stays out of walls.
    spot=scene.evaluate("()=>{tour.foes.length=tour.services.length=0;const r=tour.dungeon.rooms[0];window.goal={x:r.x-2,z:r.z+4};Object.assign(tour.hero,{x:r.x+2,z:r.z+2,target:null,hit:0});tour.mission.rooms[0].queue=[{good:true,channel:'TCP 1'}];tour.mission.rooms[0].next=99;go(1);return at(goal)}")
    frame.locator('#crypt').click(position=spot)
    assert scene.evaluate("()=>{go(2);return Math.hypot(tour.hero.x-goal.x,tour.hero.z-goal.z)<1.2}")
    assert scene.evaluate("()=>{const d=tour.dungeon;tour.keys.add('a');go(6);tour.keys.clear();return d.distance(tour.hero.x,tour.hero.z)>.2&&d.roomAt(tour.hero.x,tour.hero.z)===0}")

    # Keys: bag, pause, and Escape closes one after the other.
    page.keyboard.press('i')
    expect(frame.locator('#cryptBag')).to_be_visible()
    page.keyboard.press('Escape')
    expect(frame.locator('#cryptBag')).to_be_hidden()
    page.keyboard.press('Escape')
    expect(frame.locator('#cryptPanel')).to_contain_text('Pause')
    page.keyboard.press('Escape')
    expect(frame.locator('#cryptPanel')).to_be_hidden()

    # Who stands still strikes back, a click beside an enemy means the enemy, and the last coffee saves the knight.
    fight=scene.evaluate("""()=>{
      const h=tour.hero,m=tour.mission,r=tour.dungeon.rooms[0]
      const put=(x,z)=>{tour.foes.length=0;m.rooms[0].waves=[{at:m.rooms[0].clock,list:['zombie']}];go(1);const f=tour.foes[0];Object.assign(f,{x:h.x+x,z:h.z+z,rise:0,stun:99});return f}
      Object.assign(h,{x:r.x,z:r.z+3,target:null,goal:null,hit:0,safe:0,drinks:1})
      let f=put(1.3,0);go(.8);const back=f.life<f.most
      f=put(6,0);const aimed=tour.nearby(f.x+1.2,f.z)===f&&!tour.nearby(f.x+4,f.z)
      f=put(1,0);Object.assign(f,{stun:0,wait:0,life:1e6,most:1e6,harm:1e6});h.safe=0;for(let i=0;i<60&&h.drinks;i++)go(.1)
      const saved=[h.life>0,m.phase,h.drinks];tour.foes.length=0;m.rooms[0].waves=[]
      return [back,aimed,...saved]
    }""")
    assert fight==[True,True,True,'play',0], fight

    # A few pictures at full speed, with sound
    scene.evaluate("()=>{tour.frame=draw}")
    page.wait_for_timeout(1500)
    scene.evaluate("()=>{tour.frame=()=>{}}")
    assert not errors, errors

    # Somebody who knows the rules gets through the first floor, and the last of them waits for an entrance.
    scene.evaluate("()=>{tour.startMission('crypt');tour.begin()}")
    for _ in range(12):
        end=scene.evaluate("()=>{go(30,true);const m=tour.mission;window.met||=Boolean(m.boss)||m.bossed;return {phase:m.phase,reason:m.reason,right:m.right,wrong:m.wrong,met:Boolean(met),level:tour.hero.level,worn:Object.keys(tour.hero.gear).length,at:m.at}}")
        if end['phase']=='over': break
    assert end['reason']=='won' and end['met'] and end['wrong']==0 and end['right']>=16 and end['level']>1 and end['worn']>1, end
    expect(frame.locator('#cryptPanel h2')).to_contain_text('beendet')
    assert frame.locator('#cryptPanel li').count()>5
    # The knight and the stars stay in this browser.
    assert scene.evaluate("()=>JSON.parse(localStorage.getItem('nutaflow_daemon_hero')).level===tour.hero.level&&JSON.parse(localStorage.getItem('nutaflow_daemon')).crypt.stars>0")

    # The difficulty can be changed on the page with the floors, and stays.
    scene.evaluate("()=>tour.chooseDepth()")
    frame.locator('#cryptHud .levels').get_by_role('button',name='Schwierigkeit: Normal').click()
    expect(frame.locator('#cryptHud .levels').get_by_role('button',name='Schwierigkeit: Schwer')).to_be_visible()
    assert scene.evaluate("()=>tour.mode==='hard'&&localStorage.getItem('nutaflow_daemon_mode')==='hard'")
    frame.locator('#cryptHud .levels').get_by_role('button',name='Schwierigkeit: Schwer').click()

    # The next floors start and draw, the last boss loses his privileges when allowed services reach the altar.
    guard=scene.evaluate("""()=>{
      for(const key of ['frost','cables','forge','abyss']){tour.startMission(key);tour.begin();go(2);tour.render()}
      const d=tour.dungeon,n=d.rooms.length-1;Object.assign(tour.hero,{x:d.rooms[n].x,z:d.rooms[n].z+6});tour.openRoom(n);go(4)
      const b=tour.mission.boss;b.life=b.most*.6;go(.2)
      const first=b.guard,life=b.life;tour.hero.target=b;tour.hero.life=1e6;go(1);const kept=b.life===life
      for(let i=0;i<60&&b.guard>0;i++){for(const s of [...tour.services])if(s.good)Object.assign(s,{x:d.rooms[n].altar.x+1.7,z:d.rooms[n].altar.z+1.5});else tour.expose(s);tour.hero.life=1e6;go(.5)}
      return [first,kept,b.guard]
    }""")
    assert guard==[2,True,0], guard

    # A port of the result opens its rule in the walkthrough, and Firewall City still opens afterwards.
    scene.evaluate("()=>{tour.mission.log.push({...tour.mission.log[0]});tour.finish('won')}")
    frame.locator('#cryptPanel li button').first.click()
    expect(frame.locator('#crypt')).to_be_hidden()
    expect(frame.locator('#world')).to_be_visible()
    expect(frame.locator('#cryptMode')).to_be_visible()
    assert scene.evaluate("()=>Boolean(selected)&&!document.body.classList.contains('mission')")

    # On a narrow screen everything stays inside the picture.
    frame.locator('#cryptMode').click()
    scene.evaluate("()=>{tour.frame=()=>{};tour.startMission('crypt');tour.begin();go(1)}")
    page.set_viewport_size({"width":700,"height":800})
    page.wait_for_timeout(300)
    inside=scene.evaluate("()=>{const box=document.querySelector('main').getBoundingClientRect();return ['#cryptBar','#cryptCodex','#cryptMap'].map(id=>{const r=document.querySelector(id).getBoundingClientRect();return r.left>=box.left-1&&r.right<=box.right+1&&r.bottom<=box.bottom+1})}")
    assert inside==[True,True,True], inside
    assert not errors, errors
    browser.close()
    service.should_exit=True
print("Dæmon checks passed")
