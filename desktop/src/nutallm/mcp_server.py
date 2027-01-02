"""Start the Nutanix MCP server as a child process, from source, a container or the packaged app.

The packaged app has no separate Python. It starts itself again with MCP_FLAG instead.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

MCP_FLAG = "--nutanix-mcp"


def command(action: str) -> tuple[str, list[str]]:
    if getattr(sys, "frozen", False):
        return sys.executable, [MCP_FLAG, action]
    return sys.executable, ["-m", "nutallm.mcp_server", action]


def environment() -> dict[str, str]:
    """What the child needs to start at all. Nothing from the app's own settings."""
    env = {} if getattr(sys, "frozen", False) else {"PYTHONPATH": str(Path(__file__).resolve().parents[1])}
    env["PATH"] = os.defpath
    # Windows cannot open sockets without SYSTEMROOT.
    env.update({key: os.environ[key] for key in ("SYSTEMROOT", "TEMP", "TMP") if key in os.environ})
    return env


def main(action: str) -> None:
    # A windowed build starts without standard streams, even if the parent connected pipes.
    for number, name, mode in ((0, "stdin", "r"), (1, "stdout", "w"), (2, "stderr", "w")):
        if getattr(sys, name) is None:
            try:
                setattr(sys, name, os.fdopen(number, mode, encoding="utf-8", closefd=False))
            except OSError:
                setattr(sys, name, open(os.devnull, mode, encoding="utf-8"))  # noqa: SIM115
    if action == "init":
        # Do not use `nutanix-mcp init`: upstream persists credentials to a .env file.
        import json

        from src.config import Settings
        from src.pull_from_developers_api import download_yamls

        s = download_yamls(settings=Settings(), refresh=False, force=False)
        print(json.dumps({"success": s.success, "failed": s.failed, "not_available": s.not_available, "skipped": s.skipped}))
    elif action == "serve":
        from src.cli import main as serve

        sys.argv = ["nutanix-mcp", "serve-stdio"]
        serve()
    else:
        raise SystemExit(2)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "")
