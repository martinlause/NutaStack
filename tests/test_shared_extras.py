import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from fastapi.testclient import TestClient
from nutaflow_desktop.app import create_app
from nutaflow_desktop.config_store import ConfigStore
from nutaflow_desktop.launcher import load_nutadoc
from nutaflow_desktop.projects import DEFAULT_PRODUCTS, ProjectConflict, ProjectStore, project_progress

class ExtrasTests(TestCase):
    def test_project_connections_close_after_each_operation(self):
        class TrackedStore(ProjectStore):
            def __init__(self,path):
                self.connections=[]
                super().__init__(path)
            def connect(self):
                connection=super().connect()
                self.connections.append(connection)
                return connection
        import sqlite3
        with TemporaryDirectory() as directory:
            store=TrackedStore(Path(directory)/'projects.db')
            project=store.create('Test',{'app':'NutaFlow'})
            store.get(project['id'])
            store.update(project['id'],name='Renamed')
            store.duplicate(project['id'])
            store.list()
            store.delete(project['id'])
            self.assertGreater(len(store.connections),5)
            for connection in store.connections:
                with self.assertRaises(sqlite3.ProgrammingError):
                    connection.execute('SELECT 1')

    def test_saving_never_replaces_a_newer_version(self):
        with TemporaryDirectory() as directory:
            store=ProjectStore(Path(directory)/'projects.db')
            first=store.create('Test',{'values':{'PE':'192.0.2.1'}})
            # A new name is no new content, so an open window can still save.
            store.update(first['id'],name='Renamed')
            second=store.update(first['id'],data={'values':{'PE':'192.0.2.2'}},base=first['revision'])
            with self.assertRaises(ProjectConflict):
                store.update(first['id'],data={'values':{'PE':'192.0.2.3'}},base=first['revision'])
            self.assertEqual(store.get(first['id'])['data'],second['data'])
            app=create_app(config_store=ConfigStore(data_dir=Path(directory)),project_store=store)
            with TestClient(app) as client:
                client.get('/desktop/session?token=development')
                url='/api/desktop/projects/'+first['id']
                self.assertEqual(client.put(url,json={'data':{},'base':first['revision']}).status_code,409)
                self.assertEqual(client.put(url,json={'data':{},'base':second['revision']}).status_code,200)

    def test_start_page_counts_the_products_nutaflow_preselects(self):
        root=Path(__file__).resolve().parents[1]
        flow=(root/'live-source/static-index.html').read_text(encoding='utf-8')
        self.assertEqual(tuple(re.findall(r"id:'([^']+)', name:'[^']*', color:'[^']*', on:true",flow)),DEFAULT_PRODUCTS)
        self.assertEqual(project_progress({'app':'NutaFlow'})['products'],len(DEFAULT_PRODUCTS))
        self.assertEqual(project_progress({'productsOn':{'aos':True,'ahv':False}})['products'],1)

    def test_removed_game_code_and_shared_asset_routes(self):
        root=Path(__file__).resolve().parents[1]
        flow=(root/'live-source/static-index.html').read_text(encoding='utf-8')
        for forbidden in ('startDoom','doom/index.html','DOOM_UNLOCK_KEY','idkfa','id="btnMetaMenu"','id="gameModal"'):
            self.assertFalse(forbidden in flow,forbidden)
        for path in (root/'desktop/src/nutaflow_desktop/static').glob('stack-games*.js'):
            for forbidden in ('startDoom','doom/index.html','DOOM_UNLOCK_KEY','idkfa'):
                self.assertFalse(forbidden in path.read_text(encoding='utf-8'),str(path)+": "+forbidden)
        with TemporaryDirectory() as directory:
            app=create_app(config_store=ConfigStore(data_dir=Path(directory)),project_store=ProjectStore(Path(directory)/'projects.db'))
            with TestClient(app) as client:
                client.get('/desktop/session?token=development')
                for name in ('stack-extras.js','stack-extras.css','stack-games.js','stack-games-core.js','stack-season.js'):
                    response=client.get('/'+name)
                    self.assertEqual(response.status_code,200)
                    self.assertGreater(len(response.content),100)
                self.assertIn('Schließen',client.get('/stack-extras.js').text)
                self.assertIn('Schlüssel',client.get('/ai-settings.js').text)
                self.assertIn('/stack-games-core.js',client.get('/').text)
                self.assertEqual(client.get('/nutaflow/doom/index.html').status_code,404)

    def test_project_state_is_only_sent_within_a_session(self):
        root=Path(__file__).resolve().parents[1]
        with TemporaryDirectory() as directory:
            projects=ProjectStore(Path(directory)/'projects.db')
            projects.create('Kunde </script> Nord',{'app':'NutaFlow'})
            app=create_app(config_store=ConfigStore(data_dir=Path(directory)),project_store=projects,session_token='state-test',
                frontend_path=root/'live-source/static-index.html',nutapi_path=root/'nutapi-web',nutapi_live_path=root/'nutapi-live/static',
                nutapi_design_css=root/'assets/nutastack-design.css',nutadoc_app=load_nutadoc())
            with TestClient(app) as client:
                client.cookies.set('nutaflow_desktop','wrong')
                self.assertNotIn('Kunde',client.get('/').text)
                client.cookies.clear()
                self.assertNotIn('Kunde',client.get('/').text)
                client.get('/desktop/session?token=state-test')
                for address in ('/','/nutaflow/','/nutadoc/','/nutapi/','/nutallm/'):
                    page=client.get(address)
                    self.assertEqual(page.status_code,200,address)
                    state=page.text.split('id="stack-state">')[1].split('</script>')[0]
                    self.assertIn('Nord',json.loads(state)['projects'][0]['name'],address)
                    self.assertIn('no-store',page.headers['cache-control'],address)
