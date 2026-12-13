import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import httpx
from fastapi.testclient import TestClient
from nutaflow_desktop.app import create_app
from nutaflow_desktop.config_store import ConfigStore, AIConnection
from nutaflow_desktop.projects import ProjectStore
from nutaflow_desktop.llm_bridge import SharedModel
from nutallm.llm import LLMError

class Secrets:
    def get_password(self,*args): return 'test-secret'
    def set_password(self,*args): pass
    def delete_password(self,*args): pass

class BridgeTests(unittest.IsolatedAsyncioTestCase):
    async def test_shared_provider_and_ollama_change_without_restart(self):
        with TemporaryDirectory() as d:
            store=ConfigStore(data_dir=Path(d),secrets=Secrets())
            requests=[]
            def answer(req):
                requests.append(req)
                payload=json.loads(req.content)
                assert payload['tools'][0]['function']['name']=='clusters'
                return httpx.Response(200,headers={'content-type':'text/event-stream'},text='data: '+json.dumps({'choices':[{'delta':{'content':'ready'},'finish_reason':None}]})+'\n\ndata: '+json.dumps({'choices':[{'delta':{},'finish_reason':'stop'}]})+'\n\ndata: [DONE]\n\n')
            adapter=SharedModel(store,httpx.MockTransport(answer))
            with self.assertRaises(LLMError):
                _=[ev async for ev in adapter.stream([])]
            tools=[{'type':'function','function':{'name':'clusters','parameters':{'type':'object'}}}]
            for provider,url,model in [('openai','https://model.example/v1','remote'),('ollama','http://127.0.0.1:11434/v1','qwen3:8b')]:
                cfg=store.load();cfg.ai=AIConnection(provider=provider,base_url=url,model=model);store.save(cfg)
                result=[ev async for ev in adapter.stream([{'role':'user','content':'hello'}],tools)]
                self.assertEqual(next(x['text'] for x in result if x['type']=='content'),'ready')
                self.assertEqual(str(requests[-1].url),url+'/chat/completions')
                self.assertEqual(json.loads(requests[-1].content)['model'],model)
                if provider=='ollama': self.assertNotIn('test-secret',requests[-1].headers.get('authorization',''))

    async def test_desktop_session_and_local_conversation(self):
        with TemporaryDirectory() as d:
            store=ConfigStore(data_dir=Path(d)/'new'/'shared',secrets=Secrets())
            app=create_app(config_store=store,project_store=ProjectStore(Path(d)/'projects.db'))
            with TestClient(app) as c:
                self.assertEqual(c.get('/nutallm/api/me',headers={'x-forwarded-user':'forged'}).status_code,403)
                c.get('/desktop/session?token=development')
                me=c.get('/nutallm/api/me').json()
                self.assertEqual(me['user'],'desktop')
                self.assertTrue(me['actions_enabled'])
                self.assertNotIn('DemoLab',json.dumps(me))
                self.assertEqual(me['model'],'KI-Anbindung einrichten')
                r=c.post('/nutallm/api/chat',json={'message':'Hello'})
                self.assertEqual(r.status_code,200)
                self.assertIn('Configure the AI connection',r.text)
                self.assertEqual(c.post('/nutallm/api/chat',json={'message':'hello'},headers={'origin':'https://external.example'}).status_code,403)
                self.assertTrue((Path(d)/'new/shared/nutallm.sqlite3').exists())
                cfg=store.load();cfg.ai=AIConnection(provider='ollama',base_url='http://127.0.0.1:11434/v1',model='test');store.save(cfg)
                def answer(request):
                    event={'choices':[{'delta':{'content':'Local answer'},'finish_reason':None}]}
                    finish={'choices':[{'delta':{},'finish_reason':'stop'}]}
                    return httpx.Response(200,text='data: '+json.dumps(event)+'\n\ndata: '+json.dumps(finish)+'\n\ndata: [DONE]\n\n')
                mounted=next(route.app for route in app.routes if getattr(route,'path',None)=='/nutallm')
                mounted.state.agent.llm.transport=httpx.MockTransport(answer)
                response=c.post('/nutallm/api/chat',json={'message':'Say hello','lang':'en'})
                self.assertIn('Local answer',response.text)
                self.assertNotIn('"type": "error"',response.text)


if __name__=='__main__': unittest.main()
