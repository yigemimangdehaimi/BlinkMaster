"""BlinkMaster (点灯大师) desktop entry point: pywebview native shell, --mcp-stdio, and --self-test."""
from __future__ import annotations

import argparse
import ctypes
import json
import socket
import sys
import threading
import time
from pathlib import Path

import httpx
import uvicorn

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.ai_bridge.mcp_protocol import run_mcp_stdio_proxy
from app.paths import ASSETS_DIR, ENDPOINT_FILE
from app.selftest import run_self_test as _run_self_test_suite
from app.server import BlinkMasterCore, create_app
from app.settings_manager import SettingsManager


def _find_free_port(preferred: int = 18666) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if preferred > 0:
            try:
                s.bind(("127.0.0.1", preferred))
                return int(s.getsockname()[1])
            except OSError:
                pass
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _start_backend(port: int) -> tuple[uvicorn.Server, BlinkMasterCore, threading.Thread]:
    import asyncio

    core = BlinkMasterCore()
    app, _ = create_app(core)
    cfg = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", log_config=None, access_log=False)
    server = uvicorn.Server(cfg)
    server.install_signal_handlers = lambda: None
    startup_err: list[BaseException] = []

    def _run() -> None:
        try:
            asyncio.run(server.serve())
        except BaseException as exc:
            startup_err.append(exc)
            if sys.stderr:
                sys.stderr.write(f"[BlinkMaster backend error] {exc!r}\n")

    t = threading.Thread(target=_run, daemon=True)
    t.start()

    base_url = f"http://127.0.0.1:{port}"
    ENDPOINT_FILE.write_text(json.dumps({"base_url": base_url, "port": port, "token": core.token}, indent=2), encoding="utf-8")
    deadline = time.time() + 20.0
    with httpx.Client(trust_env=False, timeout=1.0) as client:
        while time.time() < deadline:
            if startup_err:
                raise RuntimeError(f"Backend crashed on startup: {startup_err[0]}")
            try:
                if client.get(f"{base_url}/api/v1/health").status_code == 200:
                    return server, core, t
            except Exception:
                time.sleep(0.1)
    raise RuntimeError(f"Backend failed to become healthy on {base_url}")


def run_self_test() -> int:
    return _run_self_test_suite(_start_backend, _find_free_port, ROOT)


def main() -> int:
    parser = argparse.ArgumentParser(description="点灯大师 (BlinkMaster)")
    parser.add_argument("--mcp-stdio", action="store_true", help="Run as MCP stdio proxy")
    parser.add_argument("--self-test", action="store_true", help="Run automated end-to-end smoke test")
    args = parser.parse_args()

    if args.mcp_stdio:
        return run_mcp_stdio_proxy()
    if args.self_test:
        return run_self_test()

    try:
        mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "Global\\BlinkMaster_SingleInstance")
        _ = mutex
    except Exception:
        pass

    pref_port = int(SettingsManager().get_all().get("toolchains", {}).get("mcpPreferredPort", 18666))
    port = _find_free_port(pref_port)
    server, core, t = _start_backend(port)
    url = f"http://127.0.0.1:{port}"

    try:
        import webview

        icon_path = ASSETS_DIR / "blinkmaster.ico"
        win = webview.create_window(
            title="点灯大师 (BlinkMaster) - 嵌入式多模型 AI IDE",
            url=url,
            width=1480,
            height=900,
            min_size=(1100, 680),
            background_color="#181818",
        )

        def _on_closed() -> None:
            server.should_exit = True
            core.shutdown()

        win.events.closed += _on_closed
        webview.start(gui="edgechromium", icon=str(icon_path) if icon_path.exists() else None)
    finally:
        server.should_exit = True
        core.shutdown()
        t.join(timeout=2.0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
