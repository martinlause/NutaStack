import base64
import hashlib
import io
import stat
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

import httpx
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from nutaflow_desktop.desktop_update import executable, newer_executable, signature_message, stage
from nutaflow_desktop.updates import CURRENT_TAG

TAG = "v0.2.1-desktop.10"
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
