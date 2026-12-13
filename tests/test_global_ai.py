from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import AsyncMock,patch
from fastapi.testclient import TestClient
from nutaflow_desktop.app import create_app
from nutaflow_desktop.config_store import ConfigStore,AIConnection
from nutaflow_desktop.projects import ProjectStore

class MemorySecrets:
    def __init__(self):self.values={}
    def get_password(self,service,account):return self.values.get((service,account))
    def set_password(self,service,account,value):self.values[service,account]=value
    def delete_password(self,service,account):self.values.pop((service,account),None)

class GlobalAITests(TestCase):
    def test_existing_settings_stay_shared_and_key_is_never_returned(self):
        with TemporaryDirectory() as directory:
            store=ConfigStore(data_dir=Path(directory)/'settings',secrets=MemorySecrets())
            store.save_ai(AIConnection(provider='openai',base_url='https://model.example/v1',model='existing-model'),'secret-test-token')
            app=create_app(config_store=store,project_store=ProjectStore(Path(directory)/'p.db'))
            with TestClient(app) as client:
                self.assertEqual(client.get('/api/desktop/ai').status_code,403)
                client.get('/desktop/session?token=development')
                before=client.get('/api/desktop/ai');self.assertNotIn('secret-test-token',before.text)
                self.assertEqual(before.json()['model'],'existing-model')
                payload={'provider':'openai','base_url':'https://model.example/v1','model':'new-model','api_key':'','save_secret':True}
                self.assertEqual(client.put('/api/desktop/ai',json=payload).status_code,200)
                self.assertEqual(store.ai_secret(),'secret-test-token')
                self.assertEqual(client.get('/nutallm/api/me').json()['model'],'new-model')
                legacy=client.get('/nutaflow/?settings=ai',follow_redirects=False)
                self.assertEqual(legacy.status_code,303);self.assertEqual(legacy.headers['location'],'/#ai-settings')
                root=client.get('/').text
                self.assertIn('id="global-ai-form"',root)
                self.assertNotIn('/nutaflow/?settings=ai',root)
                self.assertEqual(client.delete('/api/desktop/ai').status_code,204)
                self.assertFalse(client.get('/api/desktop/ai').json()['configured'])
                self.assertIsNone(store.ai_secret())

    def test_ollama_test_does_not_read_keychain(self):
        with TemporaryDirectory() as directory:
            store=ConfigStore(data_dir=Path(directory),secrets=MemorySecrets())
            app=create_app(config_store=store,project_store=ProjectStore(Path(directory)/'p.db'))
            with TestClient(app) as client:
                client.get('/desktop/session?token=development')
                payload={'provider':'ollama','base_url':'http://127.0.0.1:11434/v1','model':'local','api_key':'','save_secret':True}
                with patch.object(store,'ai_secret',side_effect=RuntimeError('Locked')),patch('nutaflow_desktop.app.test_provider',new_callable=AsyncMock) as provider:
                    response=client.post('/api/desktop/ai/test',json=payload)
                self.assertEqual(response.status_code,200)
                self.assertEqual(provider.call_args.args[0].api_key,'')
