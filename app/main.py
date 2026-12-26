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

# Ensure project root is on sys.path when executed as script
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.ai_bridge.mcp_protocol import run_mcp_stdio_proxy
from app.paths import ASSETS_DIR, ENDPOINT_FILE, UI_DIST_DIR, USER_DATA_DIR
from app.server import BlinkMasterCore, create_app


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
    server.install_signal_handlers = lambda: None  # safe inside background thread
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
    ENDPOINT_FILE.write_text(
        json.dumps({"base_url": base_url, "port": port, "token": core.token}, indent=2),
        encoding="utf-8",
    )
    deadline = time.time() + 20.0
    with httpx.Client(trust_env=False, timeout=1.0) as client:
        while time.time() < deadline:
            if startup_err:
                raise RuntimeError(f"Backend crashed on startup: {startup_err[0]}")
            try:
                r = client.get(f"{base_url}/api/v1/health")
                if r.status_code == 200:
                    return server, core, t
            except Exception:
                time.sleep(0.1)
    raise RuntimeError(f"Backend failed to become healthy on {base_url}")


def run_self_test() -> int:
    """Comprehensive end-to-end smoke test covering UI, Keil/GBK/AST, Telemetry/SciPy, MCP, SPICE, SecretVault & M2 SSE Tool-Calling."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from app.paths import CONFIG_DIR
    from app.secret_store import delete_secret, load_secret, save_secret

    port = _find_free_port(0)
    server, core, t = _start_backend(port)
    base = f"http://127.0.0.1:{port}"
    report: dict = {"base_url": base, "user_data_dir": str(USER_DATA_DIR), "checks": {}}
    failed = []
    try:
      with httpx.Client(trust_env=False, timeout=45.0) as client:
        # 1. Static offline VS Code UI + zero external CDN check
        r_ui = client.get(f"{base}/")
        cdn_hits = []
        if UI_DIST_DIR.exists():
            for asset in list(UI_DIST_DIR.rglob("*.html")) + list(UI_DIST_DIR.rglob("*.js")):
                try:
                    txt_a = asset.read_text(encoding="utf-8", errors="ignore")
                except Exception:
                    continue
                for bad in ("cdn.jsdelivr.net", "unpkg.com"):
                    if bad in txt_a:
                        cdn_hits.append(f"{asset.name}:{bad}")
        ui_ok = r_ui.status_code == 200 and ("BlinkMaster" in r_ui.text or "点灯大师" in r_ui.text) and len(cdn_hits) == 0
        report["checks"]["ui_served"] = {
            "ok": ui_ok,
            "status": r_ui.status_code,
            "dist_exists": UI_DIST_DIR.exists(),
            "cdn_hits": cdn_hits,
        }
        if not ui_ok:
            failed.append("ui_served")

        # 2. Keil .uvprojx + GBK lossless read + tree-sitter-c symbols
        ws = client.get(f"{base}/api/v1/ide/workspace").json()
        f_main = client.get(f"{base}/api/v1/ide/file", params={"path": "User/main.c"}).json()
        ide_ok = (
            ws.get("keil_source") == "STM32F407_FOC.uvprojx"
            and f_main.get("encoding") == "gbk"
            and "点灯大师示例工程" in f_main.get("content", "")
            and len(f_main.get("symbols", [])) >= 4
        )
        report["checks"]["ide_keil_gbk_ast"] = {
            "ok": ide_ok,
            "keil_source": ws.get("keil_source"),
            "main_encoding": f_main.get("encoding"),
            "symbol_count": len(f_main.get("symbols", [])),
            "symbols": [s["name"] for s in f_main.get("symbols", [])],
        }
        if not ide_ok:
            failed.append("ide_keil_gbk_ast")

        # 3. SIM-STM32-FOC stimulus + waveform capture + SciPy PID analysis + PNG/CSV
        time.sleep(0.2)
        cap = client.post(
            f"{base}/api/v1/telemetry/capture",
            json={"duration_ms": 900, "stimulus_cmd": "step 1200", "pre_trigger_ms": 100},
        ).json()
        cap_ok = bool(cap.get("ok") and cap.get("samples", 0) >= 80 and Path(cap.get("csv_path", "")).exists() and Path(cap.get("plot_path", "")).exists())
        report["checks"]["telemetry_scipy_capture"] = {
            "ok": cap_ok,
            "samples": cap.get("samples"),
            "effective_fs_hz": cap.get("effective_fs_hz"),
            "overshoot_pct": cap.get("step_response", {}).get("overshoot_pct"),
            "fft_dom_hz": cap.get("fft", {}).get("dominant_freq_hz"),
            "csv_exists": Path(cap.get("csv_path", "")).exists() if cap.get("csv_path") else False,
            "png_exists": Path(cap.get("plot_path", "")).exists() if cap.get("plot_path") else False,
        }
        if not cap_ok:
            failed.append("telemetry_scipy_capture")

        # 4. External MCP JSON-RPC 2.0 server (tools + resources + prompts)
        mcp_list = client.post(f"{base}/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}).json()
        mcp_call = client.post(
            f"{base}/mcp",
            json={"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "ide_get_project_snapshot", "arguments": {}}},
        ).json()
        mcp_res = client.post(f"{base}/mcp", json={"jsonrpc": "2.0", "id": 3, "method": "resources/list"}).json()
        mcp_prm = client.post(f"{base}/mcp", json={"jsonrpc": "2.0", "id": 4, "method": "prompts/list"}).json()
        tcount = len(mcp_list.get("result", {}).get("tools", []))
        rcount = len(mcp_res.get("result", {}).get("resources", []))
        pcount = len(mcp_prm.get("result", {}).get("prompts", []))
        mcp_ok = tcount >= 15 and rcount >= 2 and pcount >= 4 and not mcp_call.get("result", {}).get("isError", True)
        report["checks"]["mcp_server"] = {"ok": mcp_ok, "tool_count": tcount, "resource_count": rcount, "prompt_count": pcount}
        if not mcp_ok:
            failed.append("mcp_server")

        # 5. libngspice-0.dll in-memory SPICE + JLC 7628 stackup + .ioc Netlist audit
        sp = client.post(f"{base}/api/v1/sim/spice", json={"circuit": "rc_step", "r_ohm": 1000, "c_uf": 1.0}).json()
        st = client.post(f"{base}/api/v1/sim/stackup", json={"stackup_id": "JLC04161H-7628", "width_mm": 0.35, "gap_mm": 0.20}).json()
        au = client.post(f"{base}/api/v1/eda/audit").json()
        hw_ok = sp.get("ok") and abs(sp["metrics"]["v_1tau"] - 2.086) < 0.05 and st.get("ok") and au.get("finding_count", 0) >= 2
        report["checks"]["spice_stackup_eda"] = {
            "ok": hw_ok,
            "spice_v_1tau": sp.get("metrics", {}).get("v_1tau"),
            "jlc_7628_z0": st.get("results", {}).get("single_ended_z0_ohm"),
            "eda_findings": au.get("finding_count"),
        }
        if not hw_ok:
            failed.append("spice_stackup_eda")

        # 6 & 7. Encrypted Secret Vault + Per-Role Models + Real Multi-Round OpenAI SSE tool_calls Loop
        cfg_file = CONFIG_DIR / "models_config.json"
        orig_cfg_text = cfg_file.read_text(encoding="utf-8") if cfg_file.exists() else None
        orig_secret, _ = load_secret("default")
        orig_roles_mem = json.loads(json.dumps(core.squad.config))
        mock_srv = None
        try:
            test_key = "bm-selftest-ephemeral-9988"
            custom_roles = [
                {**r, "model": "kimi-k2.7-m2-test"} if r["id"] == "firmware" else r
                for r in core.squad.config["roles"]
            ]
            client.post(f"{base}/api/v1/squad/config", json={"api_key": test_key, "roles": custom_roles})
            pub_cfg = client.get(f"{base}/api/v1/squad/config").json()
            disk_raw = cfg_file.read_text(encoding="utf-8") if cfg_file.exists() else ""
            fw_role = next((r for r in pub_cfg.get("roles", []) if r["id"] == "firmware"), {})
            sec_ok = bool(
                pub_cfg.get("api_key_configured") is True
                and pub_cfg.get("api_key_masked") == "****9988"
                and pub_cfg.get("secret_backend") in ("wincred", "dpapi")
                and fw_role.get("model") == "kimi-k2.7-m2-test"
                and (test_key not in disk_raw)
            )
            report["checks"]["secret_store_and_role_models"] = {
                "ok": sec_ok,
                "secret_backend": pub_cfg.get("secret_backend"),
                "masked": pub_cfg.get("api_key_masked"),
                "plaintext_absent_on_disk": test_key not in disk_raw,
                "firmware_model": fw_role.get("model"),
            }
            if not sec_ok:
                failed.append("secret_store_and_role_models")

            # Check 7: In-process Mock OpenAI SSE server exercising fragmented tool_calls -> Round 2 tool result
            mock_meta: dict = {"rounds": 0, "saw_tools_count": 0, "saw_mention": False, "saw_tool_msg": False}

            class _MockOpenAIHandler(BaseHTTPRequestHandler):
                def log_message(self, format: str, *args: object) -> None:
                    return

                def do_GET(self) -> None:
                    if self.path.endswith("/models"):
                        self.send_response(200)
                        self.send_header("Content-Type", "application/json")
                        self.end_headers()
                        payload = {
                            "object": "list",
                            "data": [
                                {"id": "deepseek-v4-pro"},
                                {"id": "kimi-k2.7-code"},
                                {"id": "glm-5.2"},
                            ],
                        }
                        self.wfile.write(json.dumps(payload).encode("utf-8"))
                        return
                    self.send_response(404)
                    self.end_headers()

                def do_POST(self) -> None:
                    if not self.path.endswith("/chat/completions"):
                        self.send_response(404)
                        self.end_headers()
                        return
                    length = int(self.headers.get("Content-Length", "0"))
                    body = json.loads(self.rfile.read(length).decode("utf-8"))
                    mock_meta["rounds"] += 1
                    msgs = body.get("messages") or []
                    mock_meta["saw_tools_count"] = max(mock_meta["saw_tools_count"], len(body.get("tools") or []))
                    joined_msgs = json.dumps(msgs, ensure_ascii=False)
                    if "main.c" in joined_msgs or "STM32F407" in joined_msgs:
                        mock_meta["saw_mention"] = True
                    tool_msgs = [m for m in msgs if m.get("role") == "tool" and m.get("tool_call_id") == "call_m2_1"]

                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.send_header("Cache-Control", "no-cache")
                    self.end_headers()

                    def _emit(obj: dict) -> None:
                        self.wfile.write(f"data: {json.dumps(obj, ensure_ascii=False)}\n\n".encode("utf-8"))
                        self.wfile.flush()

                    if not tool_msgs:
                        _emit({"choices": [{"delta": {"reasoning_content": "正在读取工程快照与遥测状态..."}}]})
                        _emit({"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "call_m2_1", "type": "function", "function": {"name": "ide_get_project_snapshot", "arguments": "{"}}]}}]})
                        _emit({"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"arguments": "}"}}]}}]})
                        _emit({"choices": [{"delta": {}, "finish_reason": "tool_calls"}]})
                    else:
                        if "mcu_name" in str(tool_msgs[0].get("content", "")):
                            mock_meta["saw_tool_msg"] = True
                        _emit({"choices": [{"delta": {"content": "已完成多轮工具调用校验："}}]})
                        _emit({"choices": [{"delta": {"content": "目标芯片 STM32F407VGTx。"}}]})
                        _emit({"choices": [{"delta": {}, "finish_reason": "stop"}]})
                    self.wfile.write(b"data: [DONE]\n\n")
                    self.wfile.flush()

            mock_srv = ThreadingHTTPServer(("127.0.0.1", 0), _MockOpenAIHandler)
            mock_port = mock_srv.server_address[1]
            mock_thread = threading.Thread(target=mock_srv.serve_forever, daemon=True)
            mock_thread.start()

            client.post(f"{base}/api/v1/squad/config", json={"base_url": f"http://127.0.0.1:{mock_port}/v1"})
            events: list[dict] = []
            with client.stream(
                "POST",
                f"{base}/api/v1/squad/chat/stream",
                json={"prompt": "请结合 @User/main.c 检查当前工程快照", "context": {"role_id": "firmware"}},
            ) as sr:
                for line in sr.iter_lines():
                    if not line:
                        continue
                    s = line.strip()
                    if not s.startswith("data:"):
                        continue
                    p = s[5:].strip()
                    if p == "[DONE]":
                        break
                    events.append(json.loads(p))

            ev_types = [e.get("type") for e in events]
            role_ev = next((e for e in events if e.get("type") == "role_start"), {})
            done_ev = next((e for e in events if e.get("type") == "done"), {})
            bb = client.get(f"{base}/api/v1/squad/blackboard").json()
            bb_tools = [x.get("tool") for x in bb.get("recent_tool_calls", [])]

            sse_ok = bool(
                role_ev.get("model") == "kimi-k2.7-m2-test"
                and "thinking_delta" in ev_types
                and "tool_call_start" in ev_types
                and "tool_call_result" in ev_types
                and "text_delta" in ev_types
                and len(done_ev.get("tool_traces", [])) == 1
                and "STM32F407" in done_ev.get("reply", "")
                and mock_meta["saw_tools_count"] >= 9
                and mock_meta["saw_mention"]
                and mock_meta["saw_tool_msg"]
                and "ide_get_project_snapshot" in bb_tools
            )
            report["checks"]["m2_openai_sse_tool_calling_loop"] = {
                "ok": sse_ok,
                "rounds": mock_meta["rounds"],
                "saw_tools_count": mock_meta["saw_tools_count"],
                "saw_mention": mock_meta["saw_mention"],
                "saw_tool_msg": mock_meta["saw_tool_msg"],
                "event_types": ev_types,
                "blackboard_has_tool": "ide_get_project_snapshot" in bb_tools,
            }
            if not sse_ok:
                failed.append("m2_openai_sse_tool_calling_loop")

            # Check 8: M2.5 VS Code workbench APIs (QuickInput files, integrated terminal, batch Working Set)
            files_res = client.get(f"{base}/api/v1/ide/files").json()
            term_res = client.post(f"{base}/api/v1/ide/terminal/exec", json={"cmd": "Write-Output BM_M25_TERM_OK"}).json()
            rej_res = client.post(f"{base}/api/v1/ide/patches/reject_all").json()
            m25_ok = bool(
                files_res.get("ok")
                and len(files_res.get("files", [])) >= 5
                and term_res.get("ok")
                and "BM_M25_TERM_OK" in term_res.get("output", "")
                and rej_res.get("ok")
            )
            report["checks"]["m25_vscode_workbench_apis"] = {
                "ok": m25_ok,
                "indexed_files": len(files_res.get("files", [])),
                "terminal_ok": term_res.get("ok"),
                "reject_all_ok": rej_res.get("ok"),
            }
            if not m25_ok:
                failed.append("m25_vscode_workbench_apis")

            # Check 9: M3 Requirement Decomposition & Verified LCSC BOM Wizard (with clean teardown!)
            ws_root = Path(core.ide.workspace_root)
            hw_dir = ws_root / "Hardware"
            hw_existed = hw_dir.exists()
            bom_csv = hw_dir / "BOM_JLCPCB_SMT.csv"
            spec_json = hw_dir / "hardware_spec.json"
            staged_pid = None
            try:
                dec = client.post(
                    f"{base}/api/v1/arch/decompose",
                    json={"requirement": "设计一块 24V 15A 带 CAN 与 Type-C 的无刷电机 FOC 驱动板"},
                ).json()
                import re as _re
                slots = dec.get("bom_slots") or []
                all_lcsc_valid = all(_re.match(r"^C\d+$", str(s.get("selected_lcsc", ""))) for s in slots)
                com = client.post(f"{base}/api/v1/arch/commit", json={"spec": dec}).json()
                staged_pid = (com.get("patch") or {}).get("patch_id")
                bb_m3 = client.get(f"{base}/api/v1/squad/blackboard").json()
                m3_ok = bool(
                    dec.get("ok")
                    and len(slots) >= 6
                    and all_lcsc_valid
                    and (dec.get("summary") or {}).get("basic_lib_ratio_pct", 0) >= 50
                    and len(dec.get("peripheral_budget") or []) >= 4
                    and com.get("ok")
                    and bom_csv.exists()
                    and spec_json.exists()
                    and bool(staged_pid)
                    and bool(bb_m3.get("hardware_spec"))
                )
                report["checks"]["m3_requirement_bom_wizard"] = {
                    "ok": m3_ok,
                    "bom_slots": len(slots),
                    "basic_lib_ratio_pct": (dec.get("summary") or {}).get("basic_lib_ratio_pct"),
                    "pinmux_entries": len(dec.get("peripheral_budget") or []),
                    "bom_csv_exists": bom_csv.exists(),
                    "spec_json_exists": spec_json.exists(),
                    "staged_patch_id": staged_pid,
                    "blackboard_synced": bool(bb_m3.get("hardware_spec")),
                }
                if not m3_ok:
                    failed.append("m3_requirement_bom_wizard")
            finally:
                if staged_pid:
                    try:
                        client.post(f"{base}/api/v1/ide/patches/{staged_pid}/reject")
                    except Exception:
                        pass
                bom_csv.unlink(missing_ok=True)
                spec_json.unlink(missing_ok=True)
                if not hw_existed and hw_dir.exists() and not any(hw_dir.iterdir()):
                    hw_dir.rmdir()
                core.advisor.active_spec = None

            # Check 10: M4 Run & Debug (pyelftools ELF fixture, flash progress, Live Watch read/write & CMSIS-SVD)
            from app.mcu_devops import McuDevOps
            elf_parsed = McuDevOps.parse_elf_symbols(McuDevOps.build_minimal_arm_elf_fixture())
            sym_names = [s["name"] for s in elf_parsed.get("symbols", [])]
            fl = client.post(f"{base}/api/v1/mcu/flash").json()
            lw_samp = client.post(f"{base}/api/v1/mcu/live_watch", json={"action": "sample", "samples_count": 3, "interval_ms": 10}).json()
            orig_kp = float((lw_samp.get("latest") or {}).get("g_speed_pid.kp", 2.2))
            lw_wr_ok = False
            try:
                lw_wr = client.post(f"{base}/api/v1/mcu/live_watch", json={"action": "write", "var_name": "g_speed_pid.kp", "value": 1.85}).json()
                lw_wr_ok = bool(lw_wr.get("ok") and abs(float((lw_wr.get("latest") or {}).get("g_speed_pid.kp", 0)) - 1.85) < 0.01)
            finally:
                client.post(f"{base}/api/v1/mcu/live_watch", json={"action": "write", "var_name": "g_speed_pid.kp", "value": orig_kp})
            svd_res = client.post(f"{base}/api/v1/mcu/svd", json={"peripheral": "USART1", "register": "CR1", "hex_value": "0x0000200C"}).json()
            active_f = set(svd_res.get("active_fields") or [])
            m4_ok = bool(
                elf_parsed.get("ok")
                and "g_speed_pid" in sym_names
                and "PID_Update" in sym_names
                and fl.get("ok")
                and len(fl.get("steps") or []) >= 4
                and (fl.get("lock_info") or {}).get("released") is True
                and lw_samp.get("ok")
                and lw_wr_ok
                and svd_res.get("ok")
                and {"UE", "TE", "RE"}.issubset(active_f)
            )
            report["checks"]["m4_mcu_debug_livewatch_svd"] = {
                "ok": m4_ok,
                "elf_symbols": sym_names,
                "flash_steps": len(fl.get("steps") or []),
                "flash_mode": fl.get("mode"),
                "live_watch_write_ok": lw_wr_ok,
                "svd_active_fields": sorted(active_f),
            }
            if not m4_ok:
                failed.append("m4_mcu_debug_livewatch_svd")

            # Check 11: M5 External JLCEDA Pro (.eext WS) & Altium Bridge + libngspice Batch Sweep
            import io as _io
            import zipfile as _zipfile
            from websockets.sync.client import connect as _ws_connect

            sw_res = client.post(
                f"{base}/api/v1/sim/spice_sweep",
                json={"circuit": "rc_step", "sweep_param": "c_uf", "values": [0.5, 1.0, 2.0]},
            ).json()
            eext_resp = client.get(f"{base}/api/v1/eda/jlceda/eext")
            eext_entries: list[str] = []
            if eext_resp.status_code == 200:
                with _zipfile.ZipFile(_io.BytesIO(eext_resp.content), "r") as zf:
                    eext_entries = zf.namelist()

            # Simulate real JLCEDA Pro .eext WebSocket client replying to push_bom RPC
            ws_err: list[str] = []

            def _mock_jlceda_client() -> None:
                try:
                    with _ws_connect(f"ws://127.0.0.1:{port}/ws/eda/jlceda", proxy=None, open_timeout=5) as ws_cli:
                        ws_cli.send(json.dumps({"type": "hello", "client": "jlceda_selftest"}))
                        raw_req = ws_cli.recv(timeout=6)
                        req_obj = json.loads(raw_req)
                        ws_cli.send(json.dumps({
                            "jsonrpc": "2.0",
                            "id": req_obj.get("id"),
                            "result": {"placed_count": 6, "sheet": "SCH_1"},
                        }))
                        time.sleep(0.15)
                except Exception as exc:
                    ws_err.append(repr(exc))

            ws_t = threading.Thread(target=_mock_jlceda_client, daemon=True)
            ws_t.start()
            time.sleep(0.25)
            jlc_live = client.post(
                f"{base}/api/v1/eda/bridge",
                json={"target": "jlceda", "action": "push_bom"},
            ).json()
            ws_t.join(timeout=3.0)

            ad_res = client.post(
                f"{base}/api/v1/eda/bridge",
                json={"target": "altium", "action": "apply_stackup_rules", "execute_live": False},
            ).json()

            m5_ok = bool(
                sw_res.get("ok")
                and len(sw_res.get("runs") or []) == 3
                and sw_res.get("recommended_value") is not None
                and bool(sw_res.get("plot_path"))
                and Path(sw_res["plot_path"]).exists()
                and "extension.json" in eext_entries
                and "dist/index.js" in eext_entries
                and jlc_live.get("ok")
                and jlc_live.get("live_connected") is True
                and (jlc_live.get("result") or {}).get("placed_count") == 6
                and ad_res.get("ok")
                and Path(ad_res.get("script_path", "")).exists()
                and Path(ad_res.get("cmd_file", "")).exists()
            )
            report["checks"]["m5_external_eda_bridges_and_spice_sweep"] = {
                "ok": m5_ok,
                "sweep_runs": len(sw_res.get("runs") or []),
                "recommended_value": sw_res.get("recommended_value"),
                "eext_files": eext_entries,
                "jlceda_ws_live_ok": bool(jlc_live.get("live_connected") and (jlc_live.get("result") or {}).get("placed_count") == 6),
                "jlceda_ws_err": ws_err,
                "altium_script_exists": bool(ad_res.get("script_path") and Path(ad_res["script_path"]).exists()),
            }
            if not m5_ok:
                failed.append("m5_external_eda_bridges_and_spice_sweep")

            # Check 12: M5.5 Unified VS Code Settings Center, AI Relay /models Probe & Custom SKILL.md
            from app.settings_manager import SETTINGS_FILE as _SETTINGS_FILE

            orig_settings_text = _SETTINGS_FILE.read_text(encoding="utf-8") if _SETTINGS_FILE.exists() else None
            orig_settings_mem = core.settings.get_all()
            created_skill_slug = "selftest-skill"
            try:
                gs = client.get(f"{base}/api/v1/settings").json()
                us = client.post(
                    f"{base}/api/v1/settings",
                    json={
                        "settings": {
                            "editor": {"fontSize": 15},
                            "ai": {"maxToolRounds": 4, "api_key": test_key},
                            "serial": {"maxTargetRpmLimit": 2400.0},
                        }
                    },
                ).json()
                settings_disk_raw = _SETTINGS_FILE.read_text(encoding="utf-8") if _SETTINGS_FILE.exists() else ""
                tc_res = client.post(
                    f"{base}/api/v1/settings/ai/test_connection",
                    json={"base_url": f"http://127.0.0.1:{mock_port}/v1"},
                ).json()
                sk_add = client.post(
                    f"{base}/api/v1/settings/skills",
                    json={
                        "action": "save",
                        "slug": created_skill_slug,
                        "name": "SelfTest Skill",
                        "description": "Ephemeral verification skill",
                        "body": "Always report real measurements.",
                    },
                ).json()
                sk_has_new = any(x.get("slug") == created_skill_slug for x in (sk_add.get("skills") or []))
                sk_del = client.post(
                    f"{base}/api/v1/settings/skills",
                    json={"action": "delete", "slug": created_skill_slug},
                ).json()
                sk_removed = not any(x.get("slug") == created_skill_slug for x in (sk_del.get("skills") or []))
                m55_ok = bool(
                    gs.get("ok")
                    and len(gs.get("skills") or []) >= 4
                    and {"editor", "workbench", "ai", "serial", "toolchains"}.issubset(set((gs.get("settings") or {}).keys()))
                    and us.get("ok")
                    and us["settings"]["editor"]["fontSize"] == 15
                    and us["settings"]["ai"]["maxToolRounds"] == 4
                    and float(us["settings"]["serial"]["maxTargetRpmLimit"]) == 2400.0
                    and (test_key not in settings_disk_raw)
                    and tc_res.get("ok")
                    and tc_res.get("count", 0) >= 3
                    and sk_has_new
                    and sk_removed
                )
                report["checks"]["m55_unified_vscode_settings_center"] = {
                    "ok": m55_ok,
                    "builtin_skills": len(gs.get("skills") or []),
                    "plaintext_absent_in_settings_json": test_key not in settings_disk_raw,
                    "relay_models_discovered": tc_res.get("models"),
                    "relay_latency_ms": tc_res.get("latency_ms"),
                    "custom_skill_crud_ok": bool(sk_has_new and sk_removed),
                }
                if not m55_ok:
                    failed.append("m55_unified_vscode_settings_center")
            finally:
                core.squad.delete_user_skill(created_skill_slug)
                if orig_settings_text is not None:
                    _SETTINGS_FILE.write_text(orig_settings_text, encoding="utf-8")
                    core.settings._data = core.settings._load()
                else:
                    _SETTINGS_FILE.unlink(missing_ok=True)
                    core.settings._data = orig_settings_mem
                core.apply_settings()
        finally:
            if mock_srv is not None:
                mock_srv.shutdown()
                mock_srv.server_close()
            core.squad.config = orig_roles_mem
            core.squad.clear_history()
            if orig_cfg_text is not None:
                cfg_file.write_text(orig_cfg_text, encoding="utf-8")
            else:
                cfg_file.unlink(missing_ok=True)
            if orig_secret:
                save_secret("default", orig_secret)
            else:
                delete_secret("default")

        report["all_ok"] = len(failed) == 0
        report["failed"] = failed
        txt = json.dumps(report, ensure_ascii=False, indent=2)
        (USER_DATA_DIR / "selftest_report.json").write_text(txt, encoding="utf-8")
        if sys.stdout:
            print(txt)
        return 0 if not failed else 1
    finally:
        server.should_exit = True
        core.shutdown()
        t.join(timeout=2.0)


def main() -> int:
    parser = argparse.ArgumentParser(description="点灯大师 (BlinkMaster)")
    parser.add_argument("--mcp-stdio", action="store_true", help="Run as MCP stdio proxy")
    parser.add_argument("--self-test", action="store_true", help="Run automated end-to-end smoke test")
    args = parser.parse_args()

    if args.mcp_stdio:
        return run_mcp_stdio_proxy()
    if args.self_test:
        return run_self_test()

    # Single-instance mutex on Windows so two windows don't fight over COM ports
    try:
        mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "Global\\BlinkMaster_SingleInstance")
        _ = mutex
    except Exception:
        pass

    from app.settings_manager import SettingsManager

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
        webview.start(
            gui="edgechromium",
            icon=str(icon_path) if icon_path.exists() else None,
        )
    finally:
        server.should_exit = True
        core.shutdown()
        t.join(timeout=2.0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
