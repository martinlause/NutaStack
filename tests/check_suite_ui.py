"""Offline UI regression checks. Run with Playwright, CHROME and the smoke-test PYTHONPATH."""
import os
from zipfile import ZipFile
from app.models.snapshot import Snapshot
from pathlib import Path
from tempfile import TemporaryDirectory
import threading, time
import uvicorn
from playwright.sync_api import sync_playwright, expect
from nutaflow_desktop.app import create_app
from nutaflow_desktop.updates import CURRENT_TAG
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
    browser = playwright.chromium.launch(headless=True, executable_path=os.getenv("CHROME"))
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
    shots = Path(os.environ.get("UI_SHOTS",temp))
    shots.mkdir(parents=True, exist_ok=True)
    page=browser.new_context(viewport={"width":1366,"height":890}).new_page()
    page.set_default_timeout(5000)
    errors=[]
    page.on("pageerror",lambda e: errors.append(str(e)))
    page.route("**/*",lambda route:route.continue_() if route.request.url.startswith(base+"/") else route.abort())
    page.goto(base+"/desktop/session?token=browser-check")
    page.wait_for_selector(".side-panel")

    def settings(show=True):
        """Appearance, language and extras sit at the foot of the sidebar, which is a drawer in narrow windows."""
        drawer, menu = page.locator(".side-menu"), page.locator(".stack-more")
        menu.wait_for(state="attached")
        narrow = drawer.is_visible()
        if show and narrow and drawer.get_attribute("aria-expanded") != "true":
            drawer.click()
        if (menu.get_attribute("open") is not None) != show:
            menu.locator("summary").click()
        if not show and narrow:
            page.keyboard.press("Escape")

    def pick(control, value):
        settings()
        page.select_option(control, value)
        settings(False)

    locales = page.evaluate("window.NutaStackLanguage.catalog.map(item=>item[0])")
    assert len(locales)==20
    settings()
    for code in locales:
        page.select_option(".suite-language", code)
        expect(page.locator("html")).to_have_attribute("lang", "de" if code=="hes" else code)
        assert page.locator("h1").inner_text()==page.evaluate("suiteText('Arbeitsbereich','Workspace')")
        assert page.locator("#update-check").inner_text()==page.evaluate("suiteText('Auf Updates prüfen','Check for updates')")
        assert page.locator('#ai-save').text_content() == page.evaluate("suiteText('Für alle Werkzeuge speichern','Save for all tools')"), (code, page.locator('#ai-save').text_content())
    for path in ['/nutallm/', '/nutadoc/', '/nutaflow/', '/nutapi/', '/nutapi/live/']:
        page.goto(base+path)
        settings()
        for code in locales:
            page.select_option('.suite-language',code)
            lang = page.locator('html').get_attribute('lang').split('-')[0]
            assert lang == ('de' if code=='hes' else code), (path, code, lang)
            assert page.locator('.suite-language').get_attribute('aria-label') == page.evaluate("suiteText('Sprache','Language')")
            if path == '/nutadoc/' and code == 'es':
                expect(page.locator('.step-pill')).to_have_text(['Inicio','Conectar','Alcance','Recopilar','Resultado'])
                assert page.evaluate("Alpine.$data(document.querySelector('[x-data]')).reportLanguage") == 'es'
            if code == 'fr':
                expect(page.locator('.side-connection[data-connection=ai] span')).to_have_text('Connexion IA')
                expect(page.locator('#btnSeason')).to_contain_text('Effets saisonniers')
                if path == '/nutaflow/':
                    expect(page.locator('.page-head h1')).to_have_text('Produits')
                    expect(page.locator('.page-next')).to_have_text('Suite : Valeurs réseau')
                if path == '/nutapi/':
                    expect(page.locator('[data-i18n="simulate"]')).to_have_text('Simuler avec des exemples')
                if path == '/nutallm/':
                    assert page.evaluate("NutaStackI18n.t('Senden')") == 'Envoyer'
            assert not errors, (path, code, errors)
    page.select_option(".suite-language","de")
    page.goto(base+"/nutallm/")
    expect(page.locator(".side-tool.is-current>.side-row>a")).to_have_attribute("href","/nutallm/")
    page.wait_for_timeout(1200)
    assert not errors,errors
    expect(page.locator("#meta")).to_contain_text("desktop")
    options = page.locator(".home .available-tools")
    expect(options.locator("ul").first).not_to_be_visible()
    options.locator("summary").press("Enter")
    expect(options.locator("ul").first).to_be_visible()
    options.locator("summary").press("Enter")
    for code in ['en','de']:
        pick('.suite-language',code)
        expect(page.locator('html')).to_have_attribute('lang',code)
    assert page.locator('.ns-actions a[href*="settings=ai"]').count()==0
    page.locator('.side-connection[data-connection=ai]').click()
    page.wait_for_url(base+'/#ai-settings')
    expect(page.locator('#global-ai-form')).to_be_visible()
    page.select_option('#global-ai-form [name=provider]','ollama')
    expect(page.locator('#global-ai-form [name=base_url]')).to_have_value('http://127.0.0.1:11434/v1')
    page.fill('#global-ai-form [name=model]','local-test-model')
    pick('.suite-language','en')
    expect(page.locator('#ai-save')).to_have_text('Save for all tools')
    expect(page.locator('#global-ai-form [name=model]')).to_have_value('local-test-model')
    page.locator('#ai-save').click()
    expect(page.locator('#ai-status')).to_have_text('AI connection saved for all tools.')
    page.reload()
    expect(page.locator('#global-ai-form [name=model]')).to_have_value('local-test-model')
    page.set_viewport_size(dict(width=390,height=890))
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    page.screenshot(path=shots/'global-ai-settings.png')
    page.set_viewport_size(dict(width=1366,height=890))
    page.once('dialog',lambda dialog:dialog.accept())
    page.locator('#ai-delete').click()
    expect(page.locator('#ai-status')).to_have_text('Shared AI connection removed.')
    page.goto(base+'/nutaflow/?settings=ai')
    page.wait_for_url(base+'/#ai-settings')
    expect(page.locator('#global-ai-form')).to_be_visible()
    page.goto(base+'/nutaflow/')
    assert page.locator('.nf-desktop-tools button').count()==0
    assert page.locator('#nfAI').count()==0
    page.goto(base+'/')
    pick('.suite-language','de')
    page.goto(base+'/nutaflow/')
    assert page.locator('#btnMetaMenu').count()==0
    assert page.locator('#metaMenu').count()==0
    for path in ['/nutaflow/','/nutallm/','/nutadoc/','/nutapi/']:
        page.goto(base+path)
        expect(page.locator('.stack-more summary')).to_be_visible()
        page.locator('.stack-more summary').click()
        expect(page.locator('#btnSeason')).to_be_visible()
        expect(page.locator('#btnHelp')).to_be_visible()
        expect(page.locator('.stack-more .grinch-toggle')).to_have_attribute('role','switch')
        page.locator('.stack-more summary').click()
    page.goto(base+'/')
    page.set_viewport_size(dict(width=390,height=890))
    settings()
    box=page.locator('.stack-more-menu').bounding_box()
    assert box['x']>=0 and box['x']+box['width']<=390
    page.screenshot(path=shots/'shared-menu-mobile.png')
    settings(False)
    page.set_viewport_size(dict(width=1366,height=890))
    page.goto(base+'/nutaflow/')
    page.locator('.stack-more summary').click()
    page.locator('#btnGame').click()
    page.wait_for_url(base+'/#minigames')
    expect(page.locator('#gameModal')).to_be_visible()
    assert page.evaluate('Object.keys(StackGames).sort()')==['2048','dino','snake','tetris']
    assert page.locator('[data-game]').count()==4
    page.evaluate("localStorage.setItem('nutaflow_doom_unlocked','1')")
    page.keyboard.type('idkfa')
    assert page.locator('[data-game]').count()==4
    for game,element in [('tetris','#tcv'),('2048','.g2048-grid'),('snake','#scv'),('dino','#dnc')]:
        page.locator('[data-game="'+game+'"]').click()
        expect(page.locator(element)).to_be_visible()
        page.keyboard.press('ArrowLeft')
        page.keyboard.press('Space')
        page.wait_for_timeout(80)
        page.locator('#gameBack').click()
        assert page.locator('[data-game]').count()==4
    page.locator('#gameClose').click()
    pick('.suite-language','en')
    settings()
    page.locator('#btnGame').click()
    page.locator('[data-game="tetris"]').click()
    expect(page.locator('#gameMount .hint').first).to_contain_text('move')
    page.locator('#gameBack').click()
    page.screenshot(path=shots/'shared-games.png')
    page.locator('#gameClose').click()
    pick('.suite-language','de')
    expect(page.locator('#gameModal')).not_to_be_visible()
    page.locator('.stack-more summary').click()
    page.locator('#btnHelp').click()
    expect(page.locator('#stack-technical-details')).to_be_visible()
    expect(page.locator('#stack-technical-version')).to_contain_text(CURRENT_TAG.removeprefix('v'))
    page.keyboard.press('Escape')
    expect(page.locator('#stack-technical-details')).not_to_be_visible()
    page.locator('.stack-more summary').click()
    page.locator('#btnSeason').click()
    assert page.evaluate('localStorage.getItem("nutastack_season")')=='on'
    page.goto(base+'/nutallm/')
    assert page.evaluate('localStorage.getItem("nutastack_season")')=='on'
    page.locator('.stack-more summary').click()
    expect(page.locator('#btnSeason')).to_contain_text('an')
    page.locator('#btnSeason').click()
    assert page.evaluate('localStorage.getItem("nutastack_season")')=='off'
    page.locator('.stack-more summary').click()
    page.locator('#stack-workflow-lab').click()
    page.wait_for_url(base+'/nutaflow/#workflow-lab')
    expect(page.locator('#nfWorkflowLab')).to_be_visible()
    page.keyboard.press('Escape')
    page.goto(base+'/')
    print('Shared extras, four games, season setting, technical details and workflow link OK',flush=True)
    # The desktop app can change its local port between launches. The workspace holds the switch.
    switch = page.locator('.notice .grinch-toggle')
    expect(page.locator('.edition-title')).to_have_text('X-Mas Edition')
    expect(switch).to_have_accessible_name('Grinch-Modus')
    assert page.request.put(base+'/api/desktop/workspace', data={'grinch':'false'}).status == 422
    with page.expect_response(lambda r:r.url.endswith('/api/desktop/workspace') and r.request.method=='PUT') as response:
        switch.press('Space')
    assert response.value.ok
    expect(switch).to_have_attribute('aria-checked','true')
    expect(page.locator('.edition-tree')).to_be_hidden()
    page.evaluate("localStorage.removeItem('nutastack_grinch')")
    page.goto(base+'/nutaflow/')
    page.locator('.stack-more summary').click()
    expect(page.locator('#btnSeason')).to_be_disabled()
    other = page.locator('.stack-more .grinch-toggle')
    expect(other).to_have_attribute('aria-checked','true')
    with page.expect_response(lambda r:r.url.endswith('/api/desktop/workspace') and r.request.method=='PUT') as response:
        other.click()
    assert response.value.ok
    page.goto(base+'/')
    expect(switch).to_have_attribute('aria-checked','false')
    tree = page.locator('.edition-tree')
    expect(tree).to_be_visible()
    expect(tree).to_have_attribute("aria-hidden", "true")
    rows = tree.locator(".branch").all_text_contents()
    assert len(rows) >= 18 and all(row.isascii() and len(row) == 53 for row in rows)
    assert all(tree.locator(".bulb." + tool).count() for tool in ("flow","doc","api","llm"))
    page.emulate_media(reduced_motion="reduce")
    assert tree.evaluate("t => !t.getAnimations({subtree:true}).length")
    # Observe the triggered animations rather than relying on a delay shorter than the effect.
    for preference in ('no-preference', 'reduce'):
        page.emulate_media(reduced_motion=preference)
        effects = page.evaluate('''async () => {
          const menu = document.querySelector('.stack-more')
          const button = menu.querySelector('summary')
          const box = menu.querySelector('.stack-more-menu')
          const toggled = () => new Promise(resolve => menu.addEventListener('toggle', resolve, {once:true}))
          const opened = toggled()
          button.click()
          const pressed = button.getAnimations().some(a => a.effect.getKeyframes().some(k => k.scale))
          await opened
          const shown = box.getAnimations().some(a => a.effect.getKeyframes().some(k => k.translate))
          const closed = toggled()
          menu.open = false
          await closed
          await Promise.all([button,box].flatMap(n => n.getAnimations().map(a => a.finished.catch(()=>{}))))
          return [pressed, shown]
        }''')
        assert effects == [preference=='no-preference']*2, (preference,effects)
    page.emulate_media(reduced_motion='no-preference')
    # The switch at the foot of the sidebar repaints the window from its own place and ends in a clean state.
    look=page.locator('.side-mode')
    before=page.evaluate('document.documentElement.dataset.stackMode')
    page.evaluate("""()=>{const start=document.startViewTransition;window.disc=null;
        if(start)document.startViewTransition=apply=>{const change=start.call(document,apply);
            change.ready.then(()=>Promise.resolve()).then(()=>{const own=document.getAnimations().find(a=>a.effect.pseudoElement==='::view-transition-new(root)');window.disc=own?.effect.getKeyframes()[0].maskPosition||'none'});return change}}""")
    spot=look.bounding_box()
    look.click()
    page.wait_for_function("v=>document.documentElement.dataset.stackMode!==v",arg=before)
    assert look.get_attribute('aria-checked')==str(before=='light').lower()
    page.wait_for_function("()=>window.disc")
    left,top=[float(part.removesuffix('px')) for part in page.evaluate('window.disc').split()]
    assert abs(left-spot['x']-spot['width']/2)<2 and abs(top-spot['y']-spot['height']/2)<2,(left,top,spot)
    page.wait_for_function("()=>!document.documentElement.classList.contains('theme-wipe')")
    page.emulate_media(reduced_motion='reduce')
    look.click()
    page.wait_for_function("v=>document.documentElement.dataset.stackMode===v",arg=before)
    assert not page.evaluate("document.documentElement.classList.contains('theme-wipe')")
    page.emulate_media(reduced_motion='no-preference')
    print('Theme switch and its transition OK',flush=True)
    print('Christmas edition, cross-tool Grinch preference and reduced motion OK',flush=True)
    page.locator("#prism-title").click()
    expect(page.locator("#shared-prism")).to_be_visible()
    for name in ["Alpha","Beta"]:
        data={"app":"NutaFlow","values":{"PE":"192.0.2.1","PC":"192.0.2.2","ADMIN":"192.0.2.3","AHV":"192.0.2.4"},"vlans":{"PE":"110"}}
        assert page.request.post(base+"/api/desktop/projects",data={"name":name,"data":data}).ok
    gamma=page.request.post(base+"/api/desktop/projects",data={"name":"Gamma","data":{"app":"NutaFlow"}}).json()["id"]
    names=lambda:[p["name"] for p in page.request.get(base+"/api/desktop/projects").json()]
    page.goto(base+"/")
    row=page.locator(".stack-activity",has_text="Gamma")
    row.locator(".row-more").click()
    row.get_by_role("button",name="Löschen").click()
    expect(row).not_to_be_visible()
    page.get_by_role("button",name="Rückgängig").click()
    expect(row).to_be_visible()
    assert "Gamma" in names()
    # Drag to the left instead of using the button. Leaving the page confirms the deletion.
    # The row slides back after the undo, so measure it once it rests.
    row.evaluate("row=>Promise.all(row.getAnimations({subtree:true}).map(a=>a.finished.catch(()=>{})))")
    box=row.locator(".row-track").bounding_box()
    page.mouse.move(box["x"]+200,box["y"]+20)
    page.mouse.down()
    page.mouse.move(box["x"]+20,box["y"]+22,steps=5)
    page.mouse.up()
    expect(row.locator(".row-more")).to_have_attribute("aria-expanded","true")
    row.get_by_role("button",name="Löschen").click()
    page.goto(base+"/license")
    page.wait_for_timeout(200)
    assert "Gamma" not in names(),gamma
    page.goto(base+"/")
    order=lambda:page.evaluate("[...document.querySelectorAll('.tool-list>li')].map(li=>li.dataset.tool)")
    page.locator("[data-tool=flow] .unit-grip").press("ArrowDown")
    assert order()==["check","doc","flow","api","llm"]
    # Measure once the open project is drawn above the rack and the moved unit rests.
    page.wait_for_selector(".side-panel")
    page.locator(".tool-list").evaluate("list=>Promise.all(list.getAnimations({subtree:true}).map(a=>a.finished.catch(()=>{})))")
    page.locator(".tool-list>li").last.scroll_into_view_if_needed()
    grip=page.locator("[data-tool=llm] .unit-grip").bounding_box()
    page.mouse.move(grip["x"]+10,grip["y"]+40)
    page.mouse.down()
    page.mouse.move(grip["x"]+10,page.locator(".tool-list>li").first.bounding_box()["y"]+5,steps=5)
    page.mouse.up()
    page.reload()
    assert order()==["llm","check","doc","flow","api"],order()
    page.keyboard.press("Control+k")
    page.locator("#term").fill("alp")
    expect(page.locator("#hits>*")).to_have_count(1)
    page.keyboard.press("Escape")
    expect(page.locator("#finder")).not_to_be_visible()
    with page.expect_download() as backup:
        page.locator("#saveAll").click()
    page.locator("#restoreFile").set_input_files(backup.value.path())
    expect(page.locator(".toast").last).to_contain_text("2 Kopien angelegt.")
    page.wait_for_function("document.querySelectorAll('.stack-open').length===4")
    for project in page.request.get(base+"/api/desktop/projects").json():
        if project["name"].startswith("Import"):
            assert page.request.delete(base+"/api/desktop/projects/"+project["id"]).ok
    print("Start page: undo, delete, tool order, finder and backup OK",flush=True)
    page.goto(base+"/")
    page.locator(".stack-open",has_text="Alpha").click()
    page.wait_for_url(base+"/nutaflow/#products")
    expect(page.locator("#in-PE")).to_have_value("192.0.2.1")
    for width,theme,language in [(1366,"dark","de"),(390,"light","en"),(780,"light","de"),(1024,"dark","de")]:
        page.set_viewport_size(dict(width=width,height=890))
        for slug in ("","nutaflow","nutadoc","nutapi","nutapi/live","nutallm"):
            page.goto(base+"/"+(slug+"/" if slug else ""))
            expect(page.locator(".suite-project option:checked")).to_have_text("Alpha")
            pick(".suite-mode",theme)
            pick(".suite-language",language)
            page.wait_for_function("v=>document.documentElement.dataset.stackMode===v",arg=theme)
            # The start page has no tool of its own; every other page marks its tool or the open function.
            expect(page.locator(".side-tools [aria-current=page]")).to_have_count(1 if slug else 0)
            settings()
            expect(page.locator(".stack-version-number")).to_be_visible()
            settings(False)
            expect(page.locator(".stack-version-number")).not_to_be_visible()
            page.screenshot(path=shots/f'suite-{width}-{slug.replace("/","-") or "home"}.png')
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'),(slug,width)
            if slug=="nutallm" and width==390:
                assert page.locator(".side-menu svg").bounding_box()["width"] >= 16
            if slug=="nutaflow":
                product = page.locator("#productChips .product-toggle").first
                before = product.get_attribute("aria-pressed")
                assert before in ("true", "false")
                product.press("Space")
                expect(product).to_be_focused()
                expect(product).to_have_attribute("aria-pressed", "false" if before == "true" else "true")
                product.press("Enter")
                expect(product).to_have_attribute("aria-pressed", before)
                page.keyboard.press("Tab")
                expect(page.locator("#productChips .prodchip a").first).to_be_focused()
                expect(page.locator("#btnFirewallHandoff")).to_have_text(
                    "Firewall rule package (Excel)" if language=="en" else "Firewall-Regelpaket (Excel)")
                page.locator('#sideNav [data-page="foundation"]').evaluate('button=>button.click()')
                expect(page.locator("#fmProgress")).to_contain_text("Basic settings" if language=="en" else "Basisdaten")
            if slug=="nutadoc":
                with page.expect_file_chooser() as picker:
                    page.locator(".suite-entry section").last.locator("button").first.click()
                picker.value.set_files([])
                page.locator(".suite-entry section").first.locator("button").first.click()
                expect(page.locator(".suite-entry")).not_to_be_visible()
        print(width,theme,language,"navigation, snapshot picker and connection form OK",flush=True)
    page.set_viewport_size(dict(width=1366,height=890))
    # Every function in the list opens from its address and is named on its page.
    page.goto(base+"/")
    listed=page.evaluate("""StackCatalog.flatMap(tool=>tool.groups.flatMap(g=>g.items.map(item=>
      ({tool:tool.key,id:item.id,url:item.url||tool.url+'#'+item.id,name:suiteText(...item.name)}))))""")
    assert len({item["id"] for item in listed})==len(listed)
    assert page.locator(".unit-ports a").count()==len(listed)
    for item in listed:
        page.goto("about:blank")
        page.goto(base+item["url"])
        if item["tool"]!="llm":
            expect(page.locator(".page-head h1")).to_have_text(item["name"])
            expect(page.locator(".side-features [aria-current=page]")).to_have_text(item["name"])
        elif item["id"]=="new":
            expect(page.locator("#messages .home")).to_be_visible()
        else:
            expect(page.locator("#modal:not([hidden]),#banner:not([hidden]),#messages>:not(.home)").first).to_be_visible()
        assert not errors,(item,errors)
    print(len(listed),"functions open from their address",flush=True)
    # A new project saves clicks as well as typed values, and the back button returns to the page before.
    page.goto(base+"/nutadoc/#compare")
    page.locator(".side-new").click()
    page.locator(".side-dialog input").fill("Delta")
    page.locator(".side-dialog .button").first.click()
    page.wait_for_url(base+"/nutaflow/#products")
    expect(page.locator(".suite-project option:checked")).to_have_text("Delta")
    expect(page.locator("#customerName")).to_have_value("Delta")
    product=page.locator("#productChips .product-toggle[aria-pressed=false]").first
    with page.expect_response(lambda r:"/api/desktop/projects/" in r.url and r.request.method=="PUT") as response:
        product.click()
    assert response.value.ok
    expect(page.locator(".side-project .suite-info")).to_have_attribute("data-state","saved")
    page.locator(".page-next").click()
    page.wait_for_url(base+"/nutaflow/#network")
    page.locator("#in-PE").fill("192.0.2.77")
    page.locator(".side-features a[href$='#review']").click()
    expect(page.locator("#reviewList .nf-review-item").first).to_be_visible()
    expect(page.locator(".nf-outputs #btnFirewallHandoff")).to_be_visible()
    page.go_back()
    expect(page.locator(".page-head h1")).to_have_text("Netzwerk-Werte")
    page.locator(".side-brand:visible").click()
    page.wait_for_url(base+"/")
    delta=next(p for p in page.request.get(base+"/api/desktop/projects").json() if p["name"]=="Delta")
    assert page.request.get(base+"/api/desktop/projects/"+delta["id"]).json()["data"]["values"]["PE"]=="192.0.2.77"
    # Opening a project and looking around does not write it. An old project gets its default values only in the page.
    old=page.request.post(base+"/api/desktop/projects",data={"name":"Echo","data":{"app":"NutaFlow","customerName":"Echo"}}).json()["id"]
    assert page.request.put(base+"/api/desktop/workspace",data={"id":old}).ok
    page.goto(base+"/nutaflow/#foundation")
    expect(page.locator(".suite-project option:checked")).to_have_text("Echo")
    expect(page.locator("#customerName")).to_have_value("Echo")
    writes=[]
    watch=lambda r:writes.append(r.url) if r.method=="PUT" and "/api/desktop/projects/" in r.url else None
    page.on("request",watch)
    page.locator(".side-features a[href$='#rack']").click()
    page.locator(".page-head h1").click()
    page.wait_for_timeout(2000)
    page.remove_listener("request",watch)
    assert not writes,writes
    # Nothing typed gets lost: a quick reload saves, a second window cannot overwrite, and leaving without a project asks.
    stored=lambda key:page.request.get(base+"/api/desktop/projects/"+key).json()["data"]["values"]
    def field(tab,role):
        return tab.locator(f'#roleInputs textarea[data-role="{role}"]')
    page.goto(base+"/nutaflow/#network")
    expect(page.locator("#customerName")).to_have_value("Echo")
    field(page,"PE").fill("192.0.2.10")
    page.reload()
    expect(field(page,"PE")).to_have_value("192.0.2.10")
    assert stored(old)["PE"]=="192.0.2.10"
    other=page.context.new_page()
    other.goto(base+"/nutaflow/#network")
    expect(field(other,"PE")).to_have_value("192.0.2.10")
    state,late=page.locator(".side-project .suite-info"),other.locator(".side-project .suite-info")
    for value in ("192.0.2.11","192.0.2.12"):
        with page.expect_response(lambda r:r.request.method=="PUT" and "/api/desktop/projects/" in r.url) as response:
            field(page,"PE").fill(value)
        assert response.value.ok
    expect(state).to_have_attribute("data-state","saved")
    field(other,"DNS").fill("192.0.2.53")
    expect(late).to_have_attribute("data-state","conflict")
    assert stored(old)["PE"]=="192.0.2.12" and stored(old).get("DNS")!="192.0.2.53"
    other.locator(".side-save").first.click()
    expect(other.locator(".suite-project option:checked")).to_have_text("Echo (2)")
    expect(other.locator(".side-save")).to_have_count(0)
    copy=next(p for p in page.request.get(base+"/api/desktop/projects").json() if p["name"]=="Echo (2)")["id"]
    assert stored(copy)["DNS"]=="192.0.2.53" and stored(copy)["PE"]=="192.0.2.10"
    other.close()
    assert page.request.put(base+"/api/desktop/workspace",data={"id":""}).ok
    # The address stays the same, so load the page again to open it without the project.
    page.reload()
    field(page,"PE").fill("192.0.2.99")
    expect(state).to_have_attribute("data-state","open")
    page.goto(base+"/nutaflow/#extract")
    asked=[]
    answer=lambda d:(asked.append(d.type),d.dismiss())
    page.on("dialog",answer)
    page.locator(".nf-ai-missing a").click()
    expect(page).to_have_url(base+"/nutaflow/#extract")
    page.remove_listener("dialog",answer)
    assert asked==["confirm"],asked
    page.once("dialog",lambda d:d.accept())
    page.locator(".nf-ai-missing a").click()
    page.wait_for_url(base+"/#ai-settings")
    print("Quick reload, second window and leaving without a project OK",flush=True)
    for project in (delta["id"],old,copy):
        assert page.request.delete(base+"/api/desktop/projects/"+project).ok
    alpha=next(p for p in page.request.get(base+"/api/desktop/projects").json() if p["name"]=="Alpha")
    assert page.request.put(base+"/api/desktop/workspace",data={"id":alpha["id"]}).ok
    print("New project, saving, next step and back button OK",flush=True)
    page.goto(base+"/nutadoc/")
    example=Snapshot(metadata=dict(pc_version="demo",customer_name="Example",created_by="Test",created_at="2026-12-01T10:00:00Z"))
    page.locator(".suite-entry input[type=file]").set_input_files({
        "name":"demo.json","mimeType":"application/json","buffer":example.model_dump_json().encode()
    })
    with page.expect_download() as inventory:
        page.locator(".suite-inventory button").click()
    assert inventory.value.suggested_filename.startswith("nutaview-")
    with ZipFile(inventory.value.path()) as archive:
        assert "xl/workbook.xml" in archive.namelist()
    print("NutaView snapshot to Excel OK",flush=True)
    # The example opens from its address, shows every chapter and really draws the document.
    page.goto("about:blank")
    page.goto(base+"/nutadoc/#demo")
    for button in ("VMware-Demo öffnen","Nutanix-Demo öffnen"):
        expect(page.locator(".demo-note button")).to_have_text(button,timeout=15000)
        frame=page.frame_locator("#documentPreview iframe")
        expect(frame.locator("main")).to_contain_text("Alle Namen, Adressen und Werte sind erfunden",timeout=15000)
        assert frame.locator("main").evaluate("e=>e.getBoundingClientRect().height")>5000,button
        page.locator(".demo-note button").click()
    assert not errors,errors
    page.locator('.side-features a[href$="#snapshot"]').click()
    expect(page.locator(".demo-note")).not_to_be_visible()
    print("Demo document for Nutanix and VMware OK",flush=True)
    page.goto(base+"/nutapi/")
    page.select_option("#operator","eq")
    page.fill("#name","web")
    page.on("dialog",lambda d:d.accept("Test") if d.type=="prompt" else d.accept())
    page.locator("main .stack-context button").first.click()
    expect(page.locator("main .stack-context select option")).to_have_count(2)
    page.locator("main .stack-context button").last.click()
    page.wait_for_url(base+"/nutapi/live/")
    expect(page.locator("#filters .value")).to_have_value("web")
    expect(page.locator("#url")).to_have_value("")
    page.evaluate("()=>{items=[{name:'example'}];render()}")
    page.locator("#table td").first.click()
    expect(page.locator("#json-path")).to_contain_text("name")
    page.goto(base+"/")
    page.locator(".stack-open",has_text="Beta").click()
    page.wait_for_url(base+"/nutaflow/#products")
    expect(page.locator("#in-PE")).to_have_value("192.0.2.1")
    assert not page.request.get(base+"/api/desktop/workspace").json()["templates"]
    with page.expect_download() as download:
        page.locator("#btnFirewallHandoff").evaluate("button=>button.click()")
    with ZipFile(download.value.path()) as archive:
        sheets=archive.read("xl/workbook.xml").decode()
        for name in ["Anleitung","Regeln","Parameter","Adressen","Services","Offene Punkte","Detailmatrix"]:
            assert name in sheets,name
    assert not errors,errors
    print("Template isolation, query transfer, JSON selection and firewall workbook OK")
    browser.close()
    service.should_exit=True
