"""Look up the stable release and matching desktop download."""
import platform
import re
from urllib.parse import quote

import httpx

CURRENT_TAG = "v0.7.0-preview.11"
REPOSITORY = "martinlause/NutaStack"
RELEASES = f"https://github.com/{REPOSITORY}/releases"
LATEST = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
TAG_PATTERN = re.compile(r"v(\d+)\.(\d+)\.(\d+)(?:-(desktop|preview)\.(\d+))?")


def version_key(tag: str) -> tuple[int, ...]:
    """Order release tags. A preview comes before the release it leads to, a desktop build after it."""
    match = TAG_PATTERN.fullmatch(tag)
    if not match:
        raise ValueError("Unbekanntes Format des Release-Tags.")
    *version, kind, build = match.groups()
    number = int(build or 0)
    return *map(int, version), number - 1_000_000 if kind == "preview" else number


def platform_target() -> str | None:
    return {
        ("Darwin", "arm64"): "macOS-arm64",
        ("Darwin", "x86_64"): "macOS-x64",
        ("Windows", "amd64"): "Windows-x64",
        ("Windows", "x86_64"): "Windows-x64",
    }.get((platform.system(), platform.machine().lower()))


def find_update(release: dict, target: str | None) -> dict[str, str | None]:
    tag = release["tag_name"]
    result = {
        "current": CURRENT_TAG,
        "latest": tag,
        "release_url": f"{RELEASES}/tag/{quote(tag, safe='')}",
        "download_url": None,
        "checksum_url": None,
        "signature_url": None,
    }
    if version_key(tag) <= version_key(CURRENT_TAG):
        return {**result, "status": "current"}
    if target is None:
        return {**result, "status": "no_package"}

    prefix = f"{RELEASES}/download/{tag}/"
    base = tag.removeprefix("v")
    names = (f"NutaStack-{base}-{target}.zip",
             f"NutaStack-{base.split('-desktop.')[0]}-{target}.zip")
    urls = {
        asset["name"]: asset["browser_download_url"]
        for asset in release["assets"]
        if asset["state"] == "uploaded"
        and asset["browser_download_url"] == prefix + quote(asset["name"], safe="")
    }
    for name in names:
        if name in urls and name + ".sha256" in urls:
            return {**result, "status": "available", "download_url": urls[name],
                    "checksum_url": urls[name + ".sha256"],
                    "signature_url": urls.get(name + ".sig")}
    return {**result, "status": "no_package"}


async def check_update() -> dict[str, str | None]:
    async with httpx.AsyncClient(timeout=8.0) as client:
        response = await client.get(LATEST, headers={"Accept": "application/vnd.github+json"})
        response.raise_for_status()
        return find_update(response.json(), platform_target())
