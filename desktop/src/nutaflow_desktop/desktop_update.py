"""Stage signed desktop releases and use them on the next launch."""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

import httpx

from nutaflow_desktop.updates import CURRENT_TAG, find_update, platform_target, version_key

MAX_ARCHIVE_BYTES = 512 * 1024 * 1024
MAX_EXPANDED_BYTES = 2 * 1024 * 1024 * 1024
LOG = logging.getLogger(__name__)


def signature_message(tag: str, target: str, checksum: str) -> bytes:
    return f"NutaStack desktop update v1\n{tag}\n{target}\n{checksum}\n".encode("ascii")


def executable(target: str) -> Path:
    if target == "Windows-x64":
        return Path("NutaStack/NutaStack.exe")
    return Path("NutaStack.app/Contents/MacOS/NutaStack")


def download(client: httpx.Client, url: str, output, limit: int) -> None:
    with client.stream("GET", url, follow_redirects=True) as response:
        response.raise_for_status()
        if any(urlsplit(str(item.url)).scheme != "https" for item in [*response.history, response]):
            raise ValueError("Update download requires HTTPS")
        total = 0
        for chunk in response.iter_bytes(chunk_size=65536):
            total += len(chunk)
            if total > limit:
                raise ValueError("Update download exceeds its size limit")
            output.write(chunk)


def extract(archive: Path, destination: Path, target: str) -> None:
    """Extract the known bundle layout, including internal macOS framework links."""
    destination = destination.resolve()
    bundle = executable(target).parts[0]
    links = []
    with zipfile.ZipFile(archive) as package:
        members = package.infolist()
        if sum(entry.file_size for entry in members) > MAX_EXPANDED_BYTES:
            raise ValueError("Expanded update exceeds its size limit")
        for entry in members:
            # Finder metadata and release notices live alongside the application.
            parts = entry.filename.rstrip("/").split("/")
            if any(part in {"", ".", ".."} or "\\" in part or ":" in part for part in parts):
                raise ValueError("Invalid archive path")
            if parts[0] != bundle:
                continue
            path = destination.joinpath(*parts)
            mode = entry.external_attr >> 16
            if stat.S_ISLNK(mode):
                if target == "Windows-x64" or entry.file_size > 4096:
                    raise ValueError("Unexpected symbolic link")
                relative = package.read(entry).decode("utf-8")
                if PurePosixPath(relative).is_absolute():
                    raise ValueError("Absolute symbolic link")
                links.append((path, relative))
            elif entry.is_dir():
                path.mkdir(parents=True, exist_ok=True)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                with package.open(entry) as source, path.open("xb") as file:
                    shutil.copyfileobj(source, file)
                path.chmod(0o700 if mode & 0o111 else 0o600)
        # Keep links out of the filesystem until all regular files are in place.
        for path, relative in links:
            path.parent.mkdir(parents=True, exist_ok=True)
            if not (path.parent / relative).resolve().is_relative_to(destination / bundle):
                raise ValueError("Symbolic link escapes the application bundle")
            path.symlink_to(relative)
        for path, _ in links:
            if not path.resolve(strict=True).is_relative_to(destination / bundle):
                raise ValueError("Symbolic link escapes the application bundle")
    if not (destination / executable(target)).is_file():
        raise ValueError("Application executable is missing")


def stage(client: httpx.Client, cache: Path, update: dict, key: bytes, target: str) -> None:
    from io import BytesIO

    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    tag = update["latest"]
    existing = cache / tag
    if existing.is_dir():
        return
    signature = BytesIO()
    download(client, update["signature_url"], signature, 256)
    with tempfile.TemporaryDirectory(prefix=".download-", dir=cache) as temp:
        archive = Path(temp) / "update.zip"
        with archive.open("wb") as file:
            download(client, update["download_url"], file, MAX_ARCHIVE_BYTES)
        with archive.open("rb") as file:
            checksum = hashlib.file_digest(file, "sha256").hexdigest()
        Ed25519PublicKey.from_public_bytes(key).verify(
            base64.b64decode(signature.getvalue().strip(), validate=True),
            signature_message(tag, target, checksum),
        )
        staged = Path(temp) / "stage"
        staged.mkdir()
        extract(archive, staged, target)
        try:
            staged.rename(existing)
        except OSError:
            if not existing.is_dir():
                raise


def newer_executable(cache: Path, target: str) -> Path | None:
    selected = None
    current = version_key(CURRENT_TAG)
    for folder in cache.iterdir():
        try:
            candidate = version_key(folder.name)
        except ValueError:
            continue
        path = folder / executable(target)
        if candidate > current and path.is_file():
            selected = path
            current = candidate
    return selected



class DesktopUpdate:
    """Coordinate background and user-initiated downloads for this installation."""

    def __init__(self, cache: Path, key: bytes, target: str) -> None:
        self.cache = cache
        self.key = key
        self.target = target
        self._download_lock = threading.Lock()

    @classmethod
    def from_installation(cls, data_dir: Path) -> DesktopUpdate | None:
        target = platform_target()
        if not target or not getattr(sys, "frozen", False):
            return None
        try:
            configuration = Path(sys._MEIPASS) / "desktop-update-config.json"
            if not configuration.is_file():
                return None
            key = base64.b64decode(json.loads(configuration.read_text())["public_key"], validate=True)
            if len(key) != 32:
                raise ValueError("Invalid update public key")
            cache = data_dir / "desktop-updates" / hashlib.sha256(key).hexdigest() / target
            cache.mkdir(parents=True, exist_ok=True, mode=0o700)
            return cls(cache, key, target)
        except (OSError, ValueError, KeyError) as error:
            LOG.warning("Starting bundled NutaStack (%s)", type(error).__name__)
            return None

    def ready(self) -> Path | None:
        selected = newer_executable(self.cache, self.target)
        if selected is not None and selected.resolve() != Path(sys.executable).resolve():
            return selected
        return None

    def ready_version(self, selected: Path) -> str:
        return selected.relative_to(self.cache).parts[0]

    def prepare(self) -> Path | None:
        from nutaflow_desktop.updates import LATEST

        with self._download_lock:
            selected = self.ready()
            if selected is not None:
                return selected
            with httpx.Client(timeout=8.0) as client:
                response = client.get(LATEST, headers={"Accept": "application/vnd.github+json"})
                response.raise_for_status()
                update = find_update(response.json(), self.target)
                if update["status"] == "available" and update["signature_url"]:
                    stage(client, self.cache, update, self.key, self.target)
            return self.ready()

    def check_in_background(self) -> None:
        try:
            self.prepare()
        except Exception as error:
            LOG.warning("NutaStack update unavailable (%s)", type(error).__name__)


def launch_update(selected: Path, *, wait: bool) -> int | None:
    """Give the next build its own PyInstaller dependency directory."""
    env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
    launch = subprocess.run if wait else subprocess.Popen
    argv = [str(selected), *sys.argv[1:]]
    if sys.platform == "win32":
        # The parent bootloader's DLL directory must not affect the new executable.
        from ctypes import windll

        windll.kernel32.SetDllDirectoryW(None)
        try:
            process = launch(argv, env=env)
        finally:
            windll.kernel32.SetDllDirectoryW(sys._MEIPASS)
    else:
        process = launch(argv, env=env)
    return process.returncode if wait else None
