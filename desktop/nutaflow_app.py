import os
import sys
import traceback

from nutaflow_desktop.config_store import default_data_dir
from nutaflow_desktop.launcher import run
from nutaflow_desktop.updates import CURRENT_TAG


def main() -> None:

    # Windowed builds can start without standard streams. Uvicorn expects
    # a stream for its logging formatter, even with access logging disabled.
    log_path = default_data_dir().with_name("NutaStack Live Preview") / "startup.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("w", encoding="utf-8", buffering=1) as startup_log:
        previous_stdout, previous_stderr = sys.stdout, sys.stderr
        sys.stdout = startup_log
        sys.stderr = startup_log
        try:
            print(f"NutaStack {CURRENT_TAG.removeprefix('v')}")
            run(browser='--browser' in sys.argv)
        except Exception:
            traceback.print_exc(file=startup_log)
            if os.name == "nt":
                import ctypes

                ctypes.windll.user32.MessageBoxW(
                    None,
                    f"NutaStack konnte nicht gestartet werden. Details stehen in:\n{log_path}",
                    "NutaStack",
                    0x10,
                )
            raise SystemExit(1) from None
        finally:
            sys.stdout, sys.stderr = previous_stdout, previous_stderr


if __name__ == "__main__":
    if sys.argv[1:2] == ["--nutanix-mcp"]:
        from nutallm.mcp_server import main as mcp

        mcp(sys.argv[2] if len(sys.argv) > 2 else "")
        raise SystemExit(0)
    main()
