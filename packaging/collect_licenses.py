"""Collect distribution licenses from installed Python package metadata."""
from importlib.metadata import distributions
from pathlib import Path
from shutil import copyfile
import sys

output = Path(sys.argv[1])
output.mkdir(parents=True, exist_ok=True)
inventory = []
for distribution in sorted(distributions(), key=lambda item: item.metadata["Name"].lower()):
    name = distribution.metadata["Name"]
    version = distribution.version
    license_text = distribution.metadata.get("License-Expression") or distribution.metadata.get("License") or ""
    inventory.append(f"{name} {version}\n{license_text.strip()}")
    for member in distribution.files or []:
        if not member.parts[0].endswith((".dist-info", ".egg-info")):
            continue
        if not any(part.upper().startswith(("LICENSE", "COPYING", "NOTICE")) for part in member.parts[1:]):
            continue
        source = distribution.locate_file(member)
        if source.is_file():
            destination = output / name / Path(*member.parts[1:])
            destination.parent.mkdir(parents=True, exist_ok=True)
            copyfile(source, destination)
(output / "PYTHON-PACKAGES.txt").write_text("\n\n".join(inventory) + "\n", encoding="utf-8")
