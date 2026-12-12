"""Small update check regression test with a simulated GitHub release."""
import asyncio
from unittest.mock import patch

import httpx

from nutaflow_desktop import updates


async def main():
    major, minor, patch_version, build = updates.version_key(updates.CURRENT_TAG)
    tag = f"v{major}.{minor}.{patch_version}-desktop.{build + 1}"
    prefix = f"{updates.RELEASES}/download/{tag}/"
    mac = f"NutaStack-{tag[1:]}-macOS-arm64.zip"
    windows = f"NutaStack-{tag[1:]}-Windows-x64.zip"
    release = {
        "tag_name": tag,
        "assets": [
            {
                "name": name,
                "browser_download_url": prefix + name,
                "state": "uploaded",
            }
            for package in (mac, windows)
            for name in (package, package + ".sha256")
        ],
    }
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=release))
    for system, machine, package in (("Darwin", "arm64", mac), ("Windows", "AMD64", windows)):
        client = httpx.AsyncClient(transport=transport)
        with (
            patch.object(updates.httpx, "AsyncClient", return_value=client),
            patch.object(updates.platform, "system", return_value=system),
            patch.object(updates.platform, "machine", return_value=machine),
        ):
            result = await updates.check_update()
        assert result["status"] == "available" and result["download_url"] == prefix + package
        assert result["checksum_url"] == prefix + package + ".sha256"
    assert updates.version_key("v0.2.1-desktop.10") > updates.version_key("v0.2.1-desktop.9")


if __name__ == "__main__":
    asyncio.run(main())
    print("Release-Versionen, macOS-/Windows-Paketwahl und SHA-256-Link geprüft.")
