import sys

from nutaflow_desktop.launcher import run

if __name__ == "__main__":
    if sys.argv[1:2] == ["--nutanix-mcp"]:
        from nutallm.mcp_server import main as mcp

        mcp(sys.argv[2] if len(sys.argv) > 2 else "")
        raise SystemExit(0)
    run(browser=True)
