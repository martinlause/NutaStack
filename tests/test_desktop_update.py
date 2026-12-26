import base64
import hashlib
import io
import stat
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import Mock, patch
from pathlib import Path

import httpx
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from nutaflow_desktop.desktop_update import DesktopUpdate, executable, launch_update, newer_executable, signature_message, stage
from nutaflow_desktop.updates import CURRENT_TAG, version_key

MAJOR, MINOR, PATCH, BUILD = version_key(CURRENT_TAG)
TAG = f"v{MAJOR}.{MINOR}.{PATCH}-desktop.{max(BUILD, 0) + 1}"
DOWNLOAD = "https://example.com/update.zip"
SIGNATURE = DOWNLOAD + ".sig"


class DesktopUpdateTests(unittest.TestCase):
    def setUp(self):
        self.key = Ed25519PrivateKey.generate()

    def install(self, cache, target, *, invalid_signature=False, link=None):
        output = io.BytesIO()
        binary = executable(target).as_posix()
        with zipfile.ZipFile(output, "w") as archive:
            entry = zipfile.ZipInfo(binary)
            entry.external_attr = (stat.S_IFREG | 0o755) << 16
            archive.writestr(entry, b"app binary")
            if link:
                entry = zipfile.ZipInfo("NutaStack.app/Contents/relative-link")
                entry.external_attr = (stat.S_IFLNK | 0o777) << 16
                archive.writestr(entry, link)
        payload = output.getvalue()
        checksum = hashlib.sha256(payload).hexdigest()
        signature_target = "other-platform" if invalid_signature else target
        signed = self.key.sign(signature_message(TAG, signature_target, checksum))
        files = {DOWNLOAD: payload, SIGNATURE: base64.b64encode(signed)}

        def handler(request):
            return httpx.Response(200, content=files[str(request.url)])

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            stage(
                client, cache,
                {"latest": TAG, "download_url": DOWNLOAD, "signature_url": SIGNATURE},
                self.key.public_key().public_bytes_raw(), target,
            )

    def test_selects_signed_updates_for_both_platforms(self):
        for target in ("Windows-x64", "macOS-arm64", "macOS-x64"):
            with self.subTest(target=target), tempfile.TemporaryDirectory() as temp:
                cache = Path(temp).resolve()
                old = cache / CURRENT_TAG / executable(target)
                old.parent.mkdir(parents=True)
                old.touch()
                self.assertIsNone(newer_executable(cache, target))
                self.install(cache, target)
                self.assertEqual(newer_executable(cache, target), cache / TAG / executable(target))

    def test_signature_for_other_target_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            cache = Path(temp).resolve()
            with self.assertRaises(InvalidSignature):
                self.install(cache, "Windows-x64", invalid_signature=True)
            self.assertEqual(list(cache.iterdir()), [])

    @unittest.skipUnless(sys.platform == "darwin", "macOS framework bundle")
    def test_macos_keeps_internal_links_and_rejects_escape(self):
        with tempfile.TemporaryDirectory() as temp:
            cache = Path(temp).resolve()
            with self.assertRaises(ValueError):
                self.install(cache, "macOS-arm64", link="../../outside")
            self.assertEqual(list(cache.iterdir()), [])
            actual = cache / "real-cache"
            actual.mkdir()
            alias = cache / "alias"
            alias.symlink_to(actual, target_is_directory=True)
            self.install(alias, "macOS-arm64", link="MacOS/NutaStack")
            cache = actual
            link = cache / TAG / "NutaStack.app/Contents/relative-link"
            self.assertEqual(link.read_bytes(), b"app binary")


class InAppUpdateTests(unittest.TestCase):
    def test_install_requires_session_and_restarts_only_after_staging(self):
        from fastapi.testclient import TestClient

        from nutaflow_desktop.app import create_app
        from nutaflow_desktop.config_store import ConfigStore
        from nutaflow_desktop.projects import ProjectStore

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            manager = Mock(spec=DesktopUpdate)
            callback = Mock()
            manager.ready_version.return_value = TAG
            manager.prepare.return_value = None
            app = create_app(
                config_store=ConfigStore(data_dir=path),
                project_store=ProjectStore(path / "projects.sqlite3"),
                session_token="update-test",
                desktop_update=manager,
                request_update_restart=callback,
            )
            with TestClient(app) as client:
                route = "/api/desktop/updates/install"
                self.assertEqual(client.post(route).status_code, 403)
                client.get("/desktop/session?token=update-test")
                self.assertEqual(client.post(route, headers={"Origin": "https://example.com"}).status_code, 403)
                self.assertEqual(client.post(route).status_code, 409)
                manager.prepare.side_effect = ValueError("unverified archive")
                self.assertEqual(client.post(route).status_code, 502)
                callback.assert_not_called()
                staged = path / TAG / executable("macOS-arm64")
                manager.prepare.side_effect = None
                manager.prepare.return_value = staged
                manager.ready.return_value = staged
                ready = client.get("/api/desktop/updates")
                self.assertEqual(ready.json()["status"], "ready")
                self.assertEqual(ready.json()["latest"], TAG)
                self.assertTrue(ready.json()["can_install"])
                response = client.post(route, json={"download_url": "https://example.com/untrusted.zip"})
                self.assertEqual(response.status_code, 202)
                self.assertEqual(response.json(), {"latest": TAG})
                manager.prepare.assert_called_with()
                callback.assert_called_once_with(staged)

    def test_launch_can_start_new_process_without_waiting(self):
        target = Path("cached-app")
        with patch("sys.platform", "darwin"), patch("nutaflow_desktop.desktop_update.subprocess.Popen") as launch:
            self.assertIsNone(launch_update(target, wait=False))
        self.assertEqual(launch.call_args.args[0][0], str(target))
        self.assertEqual(launch.call_args.kwargs["env"]["PYINSTALLER_RESET_ENVIRONMENT"], "1")
