from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from fastapi.testclient import TestClient
from nutaflow_desktop.app import create_app
from nutaflow_desktop.config_store import ConfigStore
from nutaflow_desktop.projects import ProjectStore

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
