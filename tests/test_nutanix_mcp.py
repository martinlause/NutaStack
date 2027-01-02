"""Run the real Nutanix MCP server as a child process against a local stand-in for Prism Central."""
import asyncio
import datetime
import json
import ssl
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from nutallm.nutanix_mcp_client import NutanixMcpBridge
from nutallm.tools import ToolError

SPEC = """
openapi: 3.0.1
info: {title: VMM, version: v4.0}
paths:
  /vmm/v4.0/ahv/config/vms:
    get:
      operationId: listVms
      summary: List VMs
      tags: [Vm]
      parameters:
        - {name: $limit, in: query, schema: {type: integer}}
      responses: {"200": {description: ok}}
    post:
      operationId: createVm
      summary: Create a VM
      tags: [Vm]
      responses: {"202": {description: ok}}
"""
seen = []


class Prism(BaseHTTPRequestHandler):
    def reply(self):
        seen.append((self.command, self.path, self.headers.get("Authorization")))
        body = json.dumps({"data": [{"name": "web-01", "extId": "1"}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    do_GET = do_POST = do_OPTIONS = reply

    def log_message(self, *args):
        pass


def certificate(folder):
    key, name = ec.generate_private_key(ec.SECP256R1()), x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    now = datetime.datetime.now(datetime.UTC)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(1).not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=1)).sign(key, hashes.SHA256()))
    path = Path(folder, "cert.pem")
    path.write_bytes(cert.public_bytes(serialization.Encoding.PEM) + key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    return path


async def check():
    bridge = NutanixMcpBridge(SimpleNamespace(_mcp_auth={
        "PC_HOST": "127.0.0.1:9440", "PC_USERNAME": "reader", "PC_PASSWORD": "fixture", "PC_INSECURE": "true"}))
    artifacts = Path(bridge._tmp.name, "artifacts")
    artifacts.mkdir()
    (artifacts / "vmm-v4.0-all-documentation.yaml").write_text(SPEC, encoding="utf-8")

    async def prepared():
        bridge._summary = {"success": 1}
    bridge._prepare = prepared  # The download needs developers.nutanix.com.
    try:
        found = await bridge.call("search", search="vm")
        operations = json.loads(found.split("\n", 1)[1])
        assert [o["method"].upper() for o in operations] == ["GET"], found
        operation = operations[0].get("operation") or operations[0].get("operation_id") or operations[0].get("operationId")
        assert operation, operations
        assert "GET" in (await bridge.call("schema", operation=operation)).upper()
        result = await bridge.call("execute", namespace="vmm", operation=operation, parameters={"_limit": 1})
        assert "web-01" in result, result
        try:
            await bridge.call("execute", namespace="vmm", operation=operation.replace("listVms", "createVm"))
        except ToolError:
            pass
        else:
            raise AssertionError("A write operation was accepted")
    finally:
        await bridge.aclose()
    assert any(m == "GET" and p.startswith("/api/vmm/v4.0/ahv/config/vms") and a for m, p, a in seen), seen
    assert not any(m == "POST" for m, _, _ in seen)


with TemporaryDirectory() as folder:
    server = ThreadingHTTPServer(("127.0.0.1", 9440), Prism)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(certificate(folder))
    server.socket = context.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    asyncio.run(check())
    server.shutdown()
print("Nutanix MCP: start, search, schema, read and write protection passed.")
