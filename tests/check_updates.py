"""Small update check regression test with a simulated GitHub release."""
import asyncio
from unittest.mock import patch

import httpx

from nutaflow_desktop import updates


async def main():
    major, minor, patch_version, build = updates.version_key(updates.CURRENT_TAG)
    tag = f"v{major}.{minor}.{patch_version}-desktop.{max(build, 0) + 1}"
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
    order = ["v0.2.1-desktop.9", "v0.2.1-desktop.10", "v0.6.5", "v0.7.0-preview.1", "v0.7.0-preview.2", "v0.7.0", "v0.7.0-desktop.1"]
    assert sorted(reversed(order), key=updates.version_key) == order
    # A preview stays in place until the release it leads to is out.
    with patch.object(updates, "CURRENT_TAG", "v0.7.0-preview.1"):
        for tag, status in (("v0.6.5", "current"), ("v0.7.0", "available")):
            name = f"NutaStack-{tag[1:]}-macOS-arm64.zip"
            assets = [{"name": item, "browser_download_url": f"{updates.RELEASES}/download/{tag}/{item}", "state": "uploaded"}
                      for item in (name, name + ".sha256")]
            assert updates.find_update({"tag_name": tag, "assets": assets}, "macOS-arm64")["status"] == status


if __name__ == "__main__":
    asyncio.run(main())
    print("Release-Versionen, macOS-/Windows-Paketwahl und SHA-256-Link geprüft.")
