FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/data PYTHONPATH=/opt/nutastack/desktop/src:/opt/nutastack/live-source:/opt/nutastack/nutadoc
WORKDIR /opt/nutastack
RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core fonts-noto-cjk ca-certificates && rm -rf /var/lib/apt/lists/* && useradd --uid 10001 --home-dir /data nutastack && install -d -o 10001 -g 10001 /data
COPY pyproject.toml ./
RUN python -c "import tomllib; p=tomllib.load(open('pyproject.toml','rb'))['project']; print(*[s for s in p['dependencies']+p['optional-dependencies']['desktop'] if not s.startswith(('pyinstaller','pywebview','keyring'))],sep=chr(10))" >/tmp/deps.txt && python -m pip install --no-cache-dir -r /tmp/deps.txt && python -m pip check
COPY . .
USER 10001:10001
RUN python -m container.check
VOLUME ["/data"]
EXPOSE 8080
HEALTHCHECK --interval=20s --timeout=5s --start-period=30s --retries=3 CMD python -c "import urllib.request,os; urllib.request.build_opener(urllib.request.ProxyHandler({})).open(urllib.request.Request('http://127.0.0.1:8080/healthz',headers={'Host':'127.0.0.1:'+os.getenv('NUTASTACK_PORT','8080')}),timeout=3)"
CMD ["python","-m","uvicorn","container.server:build","--factory","--host","0.0.0.0","--port","8080","--workers","1","--no-proxy-headers","--no-access-log","--ws","none"]
