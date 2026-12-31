"""Prints the packages the server edition needs, without the desktop window and the keychain."""
import tomllib
from pathlib import Path

DESKTOP_ONLY = ("pyinstaller", "pywebview", "keyring")

here = Path(__file__).resolve()
file = next(p / "pyproject.toml" for p in here.parents if (p / "pyproject.toml").exists())
project = tomllib.loads(file.read_text(encoding="utf-8"))["project"]
packages = project["dependencies"] + project["optional-dependencies"]["desktop"]
print(*[p for p in packages if not p.startswith(DESKTOP_ONLY)], sep="\n")
