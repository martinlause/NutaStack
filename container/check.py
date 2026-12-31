from pathlib import Path
import tempfile, os
from fastapi.testclient import TestClient
from container.server import build

for name in ["NUTASTACK_HOSTS","NUTASTACK_PORT"]:
    os.environ.pop(name,None)
with tempfile.TemporaryDirectory() as d:
    os.environ["NUTASTACK_DATA"]=d
    os.environ["HOME"]=d
    url="http://127.0.0.1:8080"
    for i in range(2):
        app=build()
        with TestClient(app,base_url=url) as c:
            assert c.get("/healthz").status_code==200
            assert c.get("/").url.path=="/login"
            assert c.get("/api/desktop/projects").status_code==401
            assert c.get("/nutadoc/").status_code==401
            assert c.get("/desktop/session?token=development").status_code==404
            assert c.get("/",headers={"host":"example.org"}).status_code==403
            if i==0:
                key=Path(d,"access-key").read_text().strip()
            assert c.post("/login",data={"key":"wrong"},headers={"Origin":url}).status_code==401
            assert c.post("/login",data={"key":key},headers={"Origin":url}).status_code==200
            for path in ["/","/nutadoc/","/nutaflow/","/nutapi/","/nutapi/live/","/nutallm/","/license"]:
                r=c.get(path,headers={"accept":"text/html"})
                assert r.status_code==200 and r.url.path==path,(path,r.status_code)
            if i==0:
                fixture={"app":"NutaFlow","customerName":"Demo","environments":[]}
                res=c.post("/api/desktop/projects",json={"name":"Demo","data":fixture})
                assert res.status_code==201
                app.state.config_store.secrets.set_password("test","one","temporary")
            else:
                assert "Demo" in c.get("/api/desktop/projects").text
                assert not app.state.config_store.secrets.get_password("test","one")

# In the network: HTTPS only, listed names and IP addresses only, and a cookie that never travels in clear text.
with tempfile.TemporaryDirectory() as d:
    os.environ.update(NUTASTACK_DATA=d,HOME=d,NUTASTACK_HOSTS="nutastack, NutaStack.local",NUTASTACK_PORT="443")
    app=build()
    key=Path(d,"access-key").read_text().strip()
    for url in ["https://192.0.2.10","https://nutastack","https://nutastack.local"]:
        with TestClient(app,base_url=url) as c:
            assert c.get("/healthz").status_code==200
            assert c.get("/api/desktop/projects").status_code==401
            assert c.post("/login",data={"key":key},headers={"Origin":url.replace("https","http")}).status_code==403
            r=c.post("/login",data={"key":key},headers={"Origin":url},follow_redirects=False)
            assert r.status_code==303 and "secure" in r.headers["set-cookie"].lower()
            assert c.get("/api/desktop/projects").status_code==200
            for host in ["example.org","nutastack.example.org","192.0.2.10:8080","nutastack@example.org","192.0.2.10/x",""]:
                assert c.get("/healthz",headers={"host":host}).status_code==403,host
print("Standalone smoke OK")
