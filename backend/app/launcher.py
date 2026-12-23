"""Desktop launcher: starts the portal and opens the default browser.

Used by the Windows executable (see packaging/windows). Can also be run from
source:  python -m app.launcher --no-browser
"""
from __future__ import annotations

import argparse
import os
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path


def _free_port(preferred: int) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind(("127.0.0.1", preferred))
            return sock.getsockname()[1]
        except OSError:
            pass
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _server_ready(base_url: str, timeout: float = 45.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(f"{base_url}/api/health", timeout=1) as response:
                if response.status == 200:
                    return True
        except (urllib.error.URLError, OSError):
            time.sleep(0.3)
    return False


def _open_browser_when_ready(url: str) -> None:
    if _server_ready(url):
        webbrowser.open(url)


def _redirect_output_to_log() -> None:
    """In a windowed (no-console) build, write logs to the user data directory."""
    if sys.stdout is not None and sys.stderr is not None:
        return
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        base = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state")
    log_dir = base / "TenderDesk" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    stream = open(log_dir / "tenderdesk.log", "a", buffering=1, encoding="utf-8")
    sys.stdout = stream
    sys.stderr = stream


def _show_error(message: str) -> None:
    if os.name == "nt":
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(0, message, "TenderDesk", 0x10)
            return
        except Exception:  # noqa: BLE001 - fall back to the log
            pass
    print(message, file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Start TenderDesk and open it in your browser.")
    parser.add_argument("--port", type=int, default=int(os.environ.get("TENDER_PORT", "8765")))
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--no-browser", action="store_true", help="Do not open a browser window.")
    args = parser.parse_args(argv)

    _redirect_output_to_log()
    try:
        import uvicorn

        from app.main import app
    except Exception as exc:  # noqa: BLE001 - show a real message instead of a silent exit
        _show_error(f"TenderDesk could not start:\n{exc}")
        return 1

    port = _free_port(args.port)
    url = f"http://{args.host}:{port}"
    print(f"Starting TenderDesk on {url}")

    if not args.no_browser:
        threading.Thread(target=_open_browser_when_ready, args=(url,), daemon=True).start()

    try:
        uvicorn.run(app, host=args.host, port=port, log_level="info")
    except KeyboardInterrupt:
        pass
    except Exception as exc:  # noqa: BLE001
        _show_error(f"TenderDesk stopped unexpectedly:\n{exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
