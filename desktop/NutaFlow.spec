# ruff: noqa: F821
import base64
import json
import os
from pathlib import Path

from PyInstaller import compat
from PyInstaller.utils.hooks import collect_all

root = Path(SPECPATH).parent
browser = os.environ.get("NUTASTACK_BROWSER") == "1"
name = "NutaStack-Browser" if browser else "NutaStack"
entrypoint = "nutastack_browser.py" if browser else "nutaflow_app.py"
nutadoc_root = root / "nutadoc"
nutapi_root = root / "nutapi-web"
nutapi_design = nutapi_root.parent / "assets" / "nutastack-design.css"
datas = [
    (str(root / "desktop/src/nutallm/static"), "nutallm/static"),
    (str(root / "live-source" / "static-index.html"), "nutaflow_ui"),
    (str(root / "live-source" / "nutaflow-logo-full.webp"), "nutaflow_ui"),
    (str(root / "desktop" / "src" / "nutaflow_desktop" / "static"), "nutaflow_desktop_assets"),
    (str(root / "public-release" / "nutaflow-standalone" / "vendor"), "nutaflow_vendor"),
    (str(nutadoc_root / "app"), "app"),
    (str(nutapi_root), "nutapi_source"),
    (str(root / "nutapi-live/static"), "nutapi_live"),
    (str(nutapi_design), "nutapi_assets"),
    (str(root / "LICENSE"), "licenses"),
    (str(root / "licenses"), "licenses"),
    (str(root / "THIRD_PARTY_NOTICES.md"), "licenses"),
]
public_key = os.environ.get("NUTASTACK_UPDATE_PUBLIC_KEY", "")
if public_key and not browser:
    if len(base64.b64decode(public_key, validate=True)) != 32:
        raise ValueError("NUTASTACK_UPDATE_PUBLIC_KEY must be a raw Ed25519 public key in Base64")
    config = Path(workpath) / "desktop-update-config.json"
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text(json.dumps({"public_key": public_key}), encoding="utf-8")
    datas.append((str(config), "."))

binaries = []
hiddenimports = ["ai_extract", "app.main", "nutallm.main", "nutallm.mcp_server"]
packages = (
    "keyring", "jinja2", "docx", "PIL", "resvg_py",
    "asyncssh", "pyVmomi", "structlog", "pydantic_settings", "reportlab", "mcp", "src",
)
for package in packages + (() if browser else ("webview",)):
    # The command line of the mcp package needs typer, which NutaStack does not use, and ends the build without it.
    package_datas, package_binaries, package_hidden = collect_all(
        package, filter_submodules=lambda module: not module.startswith("mcp.cli")
    )
    datas += package_datas
    binaries += package_binaries
    hiddenimports += package_hidden

a = Analysis(
    [str(root / "desktop" / entrypoint)],
    pathex=[str(root / "desktop" / "src"), str(root / "live-source"), str(nutadoc_root)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=["pytest", "ruff"] + (["webview"] if browser else []),
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=name,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=browser,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=True, name=name)
if compat.is_darwin and not browser:
    app = BUNDLE(
        coll,
        name="NutaStack.app",
        bundle_identifier="de.nutastack.live-preview",
        info_plist={
            "NSHighResolutionCapable": True,
            "LSMinimumSystemVersion": "13.0",
            "CFBundleShortVersionString": "0.7.0",
            "CFBundleVersion": "20261227.10",
        },
    )
