"""Offline UI regression checks. Run with Playwright, CHROME and the smoke-test PYTHONPATH."""
import os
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
    # Without WebGL the walkthrough falls back to the canvas version, which is checked here.
    # check_flow_game.py covers the game.
    browser = playwright.chromium.launch(headless=True, executable_path=os.getenv("CHROME"),
                                         args=["--disable-3d-apis"])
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
    page.set_default_timeout(5000)
    errors=[]
    page.on("pageerror",lambda e: errors.append(str(e)))
    page.route("**/*",lambda route:route.continue_() if route.request.url.startswith(base+"/") else route.abort())
    page.goto(base+"/desktop/session?token=browser-check")
    page.wait_for_selector(".suite-project")
    page.goto(base+'/nutaflow/')
    # Let the real matrix generate both local and vendor paths.
    def pick(control, value):
        """Appearance and language are in the settings menu of the sidebar."""
        menu = page.locator('.stack-more')
        menu.evaluate('menu=>{menu.open=true}')
        page.select_option(control, value)
        menu.evaluate('menu=>{menu.open=false}')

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
    for mode in ('dark','light'):
        pick('.suite-mode',mode)
        page.wait_for_function('m=>document.documentElement.dataset.stackMode===m',arg=mode)
        expect(page.locator('#nfDiagSearch')).to_be_visible()
        expect(page.locator('#nf3d2d')).to_have_attribute('aria-pressed','true')
        page.locator('[data-nf-view="vlan"]').click()
        expect(page.locator('#diagView')).to_have_value('vlan')
        page.locator('[data-nf-view="overview"]').click()
        assert page.locator('#diagramWrap').evaluate('n=>getComputedStyle(n).backgroundImage')=='none'
    page.locator('.side-features a[href$="#rules"]').click()
    row=page.locator('#preview tbody tr').filter(has_text='download.nutanix.com').filter(has_text='80,443').first
    row.click()
    page.locator('#nf3dFromMatrix').click()
    frame=page.frame_locator('#nf3dFrame')
    expect(frame.locator('html')).to_have_attribute('data-stack-mode','light')
    pick('.suite-mode','dark')
    expect(frame.locator('html')).to_have_attribute('data-stack-mode','dark')
    expect(frame.locator('#dst')).to_have_attribute('data-zone','internet')
    expect(frame.locator('#src')).to_have_attribute('data-zone','internal')
    expect(frame.locator('#port')).to_have_text('TCP 80')
    frame.get_by_role('button',name='TCP 443',exact=True).click()
    expect(frame.locator('#port')).to_have_text('TCP 443')
    scene=frame.locator('#scene')
    def pixels():
        return scene.evaluate("node=>node.toDataURL()")
    before=pixels()
    page.wait_for_function("""(before)=>document.querySelector('#nf3dFrame').contentDocument
                           .querySelector('canvas').toDataURL()!==before""",arg=before)
    frame.locator('#motion').click()
    scene.evaluate("()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)))")
    before=pixels()
    scene.press("ArrowRight")
    scene.evaluate("()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)))")
    assert before!=pixels()
    frame.locator('#reset').click()
    frame.locator('#open').click()
    expect(page.locator('#previewFilter')).to_have_value('80,443')
    expect(row).to_be_visible()
    row.click()
    page.locator('#nf3dFromMatrix').click()
    expect(frame.locator('#port')).to_have_text('TCP 80')
    frame.locator('#scope').select_option('internal')
    expect(frame.locator('#dst')).to_have_attribute('data-zone','internal')
    frame.locator('#scope').select_option('internet')
    frame.locator('#query').fill('download.nutanix.com 443')
    expect(frame.locator('#port')).to_have_text('TCP 443')
    frame.locator('#query').fill('not-in-matrix')
    expect(frame.locator('#open')).to_be_disabled()
    expect(frame.locator('#badge')).to_be_hidden()
    frame.locator('#clear').click()
    page.evaluate("""()=>{
      const f=document.querySelector('#nf3dFrame').contentWindow
      const base={Source:'192.168.10.8',Destination:'dns.example.org',Protocol:'TCP/UDP',Port:'53'}
      const rows=[base,{...base,Port:'10000-20000',Protocol:'TCP'},
        {...base,Protocol:'ICMP',Port:''},{...base,Destination:'8.8.8.8'},
        {...base,Source:'download.nutanix.com',Destination:'172.22.1.1'}]
      f.postMessage({type:'nutaflow:matrix',version:1,project:{ruleRows:rows}},location.origin)
    }""")
    expect(frame.locator('#dst')).to_have_attribute('data-zone','unknown')
    frame.locator('[data-mode="single"]').click()
    frame.locator('#dst select').select_option('internal')
    frame.get_by_role('button',name='UDP 53',exact=True).click()
    expect(frame.locator('#port')).to_have_text('UDP 53')
    frame.get_by_role('button',name='TCP 10000-20000',exact=True).click()
    expect(frame.locator('#port')).to_have_text('TCP 10000-20000')
    frame.get_by_role('button',name='ICMP',exact=True).click()
    expect(frame.locator('#port')).to_have_text('ICMP')
    expect(frame.locator('#dst')).to_have_attribute('data-zone','internal')
    frame.locator('#next').click()
    expect(frame.locator('#dst')).to_have_attribute('data-zone','internet')
    frame.locator('#next').click()
    expect(frame.locator('#src')).to_have_attribute('data-zone','internet')
    expect(frame.locator('#dst')).to_have_attribute('data-zone','internal')
    # Switching from the 2D diagram carries the selected product and grouping.
    page.locator('#nf3d2d').click()
    page.locator('#nfDiagProduct').select_option('aos')
    if page.locator('#diagView').is_visible():
        page.locator('#diagView').select_option('vlan')
    else:
        page.locator('[data-nf-view="vlan"]').click()
    page.locator('#nf3d3d').click()
    expect(frame.locator('[data-product="aos"]')).to_have_attribute('aria-pressed','true')
    expect(frame.locator('[data-mode="vlan"]')).to_have_attribute('aria-pressed','true')
    assert all('AOS' in option for option in frame.locator('#rule option').all_text_contents())
    # Select products before aggregating. A duplicate endpoint and port from
    # another product must remain selectable without exposing its other ports.
    page.evaluate("""()=>{
      const f=document.querySelector('#nf3dFrame').contentWindow
      const r={Source:'10.0.0.1',SourceType:'CVM',SrcVLAN:'110',
        Destination:'10.1.1.53',DestinationType:'DNS',DstVLAN:'VLAN 220',
        Protocol:'TCP',Port:'53',ProductId:'aos',Product:'AOS'}
      const p={Product:'Prism Central',ProductId:'pc'}
      const ruleRows=[r,{...r,...p},{...r,...p,Port:'9440'},
        {...r,Source:'10.0.0.2'},
        {...r,Destination:'10.1.1.123',DestinationType:'NTP',Port:'123',Protocol:'UDP'},
        {...r,Destination:'download.nutanix.com',DestinationType:'Download',DstVLAN:'',Port:'443'}]
      f.postMessage({type:'nutaflow:matrix',version:1,project:{ruleRows,view:'overview',product:'aos'}},location.origin)
    }""")
    expect(frame.locator('[data-product="aos"]')).to_have_attribute('aria-pressed','true')
    expect(frame.locator('#summary')).to_have_text('3 Pfade · 4 Regeln')
    expect(frame.locator('#ports')).not_to_contain_text('9440')
    frame.locator('[data-product="pc"]').click()
    expect(frame.locator('#summary')).to_have_text('3 Pfade · 6 Regeln')
    expect(frame.locator('#bundle')).to_contain_text('AOS · Prism Central')
    frame.locator('[data-mode="detail"]').click()
    expect(frame.locator('#summary')).to_have_text('4 Pfade · 6 Regeln')
    frame.locator('[data-mode="vlan"]').click()
    expect(frame.locator('#summary')).to_have_text('2 Pfade · 6 Regeln')
    expect(frame.locator('#ports')).to_contain_text('UDP 123')
    frame.locator('[data-product="aos"]').click()
    expect(frame.locator('#summary')).to_have_text('1 Pfad · 2 Regeln')
    expect(frame.locator('#ports')).not_to_contain_text('123')
    frame.locator('[data-product=""]').click()
    frame.locator('[data-mode="overview"]').click()
    expect(frame.locator('#fit')).to_have_text('100%')
    scene.hover()
    page.mouse.wheel(0,-180)
    expect(frame.locator('#fit')).not_to_have_text('100%')
    frame.locator('#fitAll').click()
    expect(frame.locator('#fit')).to_have_text('100%')
    scene.press('+')
    expect(frame.locator('#fit')).to_have_text('125%')
    frame.locator('#reset').click()
    expect(frame.locator('#fit')).to_have_text('100%')
    box=scene.bounding_box()
    scene.click(position={'x':box['width']*.54,'y':box['height']*.5})
    expect(frame.locator('#port')).to_have_text('UDP 123')
    expect(frame.locator('#fit')).not_to_have_text('100%')
    # The walk shares directed bundles and rule selection with the existing modes.
    frame.locator('[data-mode="walk"]').click()
    page.wait_for_function("()=>document.querySelector('#nf3dFrame').contentWindow.eval('gameState')==='failed'")
    expect(frame.locator('#world')).to_be_hidden()
    expect(frame.locator('#position')).to_have_text('2 / 3')
    expect(frame.locator('#service')).to_contain_text('UDP 123')
    expect(frame.locator('#zoom')).to_be_hidden()
    scene.press("m")
    expect(frame.locator("#mapDialog")).to_be_visible()
    expect(frame.locator("#mapStops button")).to_have_count(3)
    expect(frame.locator("#mapStops [aria-current]")).to_contain_text("UDP 123")
    frame.locator("#mapStops button").first.click()
    expect(frame.locator("#position")).to_have_text("1 / 3")
    # Paused simulation updates the selected deck immediately. Different
    # protocols on the same numeric port have identical elevation.
    assert scene.evaluate('''() => portHeight("TCP 53")===portHeight("UDP 53") &&
        portHeight("TCP 53-90")===portHeight("TCP 53") &&
        portHeight("ICMP")===0 && portHeight("TCP 65536")===0 &&
        portHeight("TCP 53")<portHeight("UDP 123") &&
        portHeight("UDP 123")<portHeight("TCP 9440") &&
        portHeight("TCP 9440")<portHeight("TCP 65535")''')
    assert scene.evaluate('() => new Set(bundles.map(b=>b.level)).size===3')
    profile=frame.locator('#profile')
    before=profile.evaluate('el=>el.toDataURL()')
    frame.locator('#ports').get_by_text('TCP 9440',exact=True).click()
    expect(frame.locator('#heightKey strong')).to_have_text('TCP 9440')
    assert profile.evaluate('el=>el.toDataURL()')!=before
    assert scene.evaluate('() => !tour.lift && activeBundle.level===portHeight("TCP 9440")')
    frame.locator("#nextStop").click()
    scene.press('ArrowUp')
    expect(frame.locator('#position')).to_have_text('2 / 3')
    frame.locator('#backStop').click()
    expect(frame.locator('#port')).to_have_text('TCP 9440')
    frame.locator('#ports').get_by_text('TCP 53',exact=True).click()
    frame.locator("#nextStop").click()
    scene.focus()
    page.keyboard.down('w')
    try:
        expect(frame.locator('#position')).to_have_text('3 / 3', timeout=6000)
    finally:
        page.keyboard.up('w')
    expect(frame.locator('#route')).to_contain_text('download.nutanix.com')
    expect(frame.locator('#nextStop')).to_be_disabled()
    frame.locator('#backStop').click()
    expect(frame.locator('#position')).to_have_text('2 / 3')
    scene.press('PageUp')
    expect(frame.locator('#ports')).to_contain_text('TCP 9440')
    frame.locator('[data-product="aos"]').click()
    expect(frame.locator('#ports')).not_to_contain_text('TCP 9440')
    frame.locator('#query').fill('443')
    expect(frame.locator('#position')).to_have_text('1 / 1')
    expect(frame.locator('#route')).to_contain_text('download.nutanix.com')
    frame.locator('#query').fill('not-in-matrix')
    expect(frame.locator('#tour')).to_be_hidden()
    frame.locator('#clear').click()
    expect(frame.locator('#position')).to_have_text('1 / 3')
    scene.focus()
    scene.press('Escape')
    expect(frame.locator('[data-mode="overview"]')).to_have_attribute('aria-pressed','true')
    expect(frame.locator('#tour')).to_be_hidden()
    page.set_viewport_size({'width':390,'height':808})
    frame.locator('#fit').click()
    expect(frame.locator('#fit')).to_have_text('100%')
    session=page.context.new_cdp_session(page)
    session.send('Emulation.setTouchEmulationEnabled',{'enabled':True})
    scene.scroll_into_view_if_needed()
    box=scene.bounding_box()
    def pinch(kind,distance):
        points=[{'x':box['x']+box['width']/2+dx,'y':box['y']+box['height']/2,
                 'id':i} for i,dx in enumerate([-distance,distance],1)] if distance else []
        session.send('Input.dispatchTouchEvent',{'type':kind,'touchPoints':points})
    pinch('touchStart',30)
    pinch('touchMove',60)
    pinch('touchEnd',0)
    expect(frame.locator('#fit')).to_have_text('200%')
    assert frame.locator('body').evaluate('el=>el.scrollWidth<=el.clientWidth')
    frame.locator('[data-mode="walk"]').click()
    expect(frame.locator('#tour')).to_be_visible()
    next_stop=frame.locator('#nextStop')
    next_stop.scroll_into_view_if_needed()
    box=next_stop.bounding_box()
    session.send('Input.dispatchTouchEvent',{'type':'touchStart','touchPoints':[
        {'x':box['x']+box['width']/2,'y':box['y']+box['height']/2,'id':1}]})
    session.send('Input.dispatchTouchEvent',{'type':'touchEnd','touchPoints':[]})
    expect(frame.locator('#position')).to_have_text('2 / 3')
    assert frame.locator('body').evaluate('el=>el.scrollWidth<=el.clientWidth')
    frame.locator('[data-mode="single"]').click()
    expect(frame.locator('#port')).to_have_text('UDP 123')
    assert not errors, errors
    service.should_exit=True
    print('3D flow checks passed')
