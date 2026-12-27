"""Comprehensive 13-check end-to-end smoke test suite for BlinkMaster (dev & frozen EXE)."""
from __future__ import annotations

import io
import json
import re as _re
import sys
import threading
import time
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable

import httpx
from websockets.sync.client import connect as _ws_connect

from app.mcu import McuDevOps
from app.paths import CONFIG_DIR, UI_DIST_DIR, USER_DATA_DIR
from app.secret_store import delete_secret, load_secret, save_secret
from app.selftest.arch_check import run_architecture_and_contracts_check
from app.settings_manager import SETTINGS_FILE as _SETTINGS_FILE


def _start_mock_openai() -> tuple[ThreadingHTTPServer, int, dict[str, Any]]:
    mock_meta: dict[str, Any] = {"rounds": 0, "saw_tools_count": 0, "saw_mention": False, "saw_tool_msg": False}

    class _MockOpenAIHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            return

        def do_GET(self) -> None:
            if self.path.endswith("/models"):
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                payload = {"object": "list", "data": [{"id": "deepseek-v4-pro"}, {"id": "kimi-k2.7-code"}, {"id": "glm-5.2"}]}
                self.wfile.write(json.dumps(payload).encode("utf-8"))
                return
            self.send_response(404)
            self.end_headers()

        def do_POST(self) -> None:
            if not self.path.endswith("/chat/completions"):
                self.send_response(404)
                self.end_headers()
                return
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))).decode("utf-8"))
            mock_meta["rounds"] += 1
            msgs = body.get("messages") or []
            mock_meta["saw_tools_count"] = max(mock_meta["saw_tools_count"], len(body.get("tools") or []))
            if "main.c" in json.dumps(msgs, ensure_ascii=False) or "STM32F407" in json.dumps(msgs, ensure_ascii=False):
                mock_meta["saw_mention"] = True
            tool_msgs = [m for m in msgs if m.get("role") == "tool" and m.get("tool_call_id") == "call_m2_1"]

            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()

            def _emit(obj: dict[str, Any]) -> None:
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

    srv = ThreadingHTTPServer(("127.0.0.1", 0), _MockOpenAIHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, int(srv.server_address[1]), mock_meta


def run_self_test(
    start_backend_fn: Callable[[int], tuple[Any, Any, threading.Thread]],
    find_free_port_fn: Callable[[int], int],
    root_dir: Path,
) -> int:
    port = find_free_port_fn(0)
    server, core, t = start_backend_fn(port)
    base = f"http://127.0.0.1:{port}"
    report: dict[str, Any] = {"base_url": base, "user_data_dir": str(USER_DATA_DIR), "checks": {}}
    failed: list[str] = []
    try:
        with httpx.Client(trust_env=False, timeout=45.0) as client:
            # 1. Offline UI + zero CDN check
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
            ui_ok = r_ui.status_code == 200 and ("BlinkMaster" in r_ui.text or "点灯大师" in r_ui.text) and not cdn_hits
            report["checks"]["ui_served"] = {"ok": ui_ok, "status": r_ui.status_code, "dist_exists": UI_DIST_DIR.exists(), "cdn_hits": cdn_hits}
            if not ui_ok:
                failed.append("ui_served")

            # 2. Keil .uvprojx + GBK + tree-sitter-c symbols
            ws = client.get(f"{base}/api/v1/ide/workspace").json()
            f_main = client.get(f"{base}/api/v1/ide/file", params={"path": "User/main.c"}).json()
            ide_ok = ws.get("keil_source") == "STM32F407_FOC.uvprojx" and f_main.get("encoding") == "gbk" and "点灯大师示例工程" in f_main.get("content", "") and len(f_main.get("symbols", [])) >= 4
            report["checks"]["ide_keil_gbk_ast"] = {"ok": ide_ok, "keil_source": ws.get("keil_source"), "main_encoding": f_main.get("encoding"), "symbol_count": len(f_main.get("symbols", [])), "symbols": [s["name"] for s in f_main.get("symbols", [])]}
            if not ide_ok:
                failed.append("ide_keil_gbk_ast")

            # 3. Telemetry capture + SciPy analysis
            time.sleep(0.2)
            cap = client.post(f"{base}/api/v1/telemetry/capture", json={"duration_ms": 900, "stimulus_cmd": "step 1200", "pre_trigger_ms": 100}).json()
            cap_ok = bool(cap.get("ok") and cap.get("samples", 0) >= 80 and Path(cap.get("csv_path", "")).exists() and Path(cap.get("plot_path", "")).exists())
            report["checks"]["telemetry_scipy_capture"] = {"ok": cap_ok, "samples": cap.get("samples"), "effective_fs_hz": cap.get("effective_fs_hz"), "overshoot_pct": cap.get("step_response", {}).get("overshoot_pct"), "fft_dom_hz": cap.get("fft", {}).get("dominant_freq_hz"), "csv_exists": Path(cap.get("csv_path", "")).exists() if cap.get("csv_path") else False, "png_exists": Path(cap.get("plot_path", "")).exists() if cap.get("plot_path") else False}
            if not cap_ok:
                failed.append("telemetry_scipy_capture")

            # 4. MCP JSON-RPC 2.0 server
            tcount = len(client.post(f"{base}/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}).json().get("result", {}).get("tools", []))
            mcp_call = client.post(f"{base}/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "ide_get_project_snapshot", "arguments": {}}}).json()
            rcount = len(client.post(f"{base}/mcp", json={"jsonrpc": "2.0", "id": 3, "method": "resources/list"}).json().get("result", {}).get("resources", []))
            pcount = len(client.post(f"{base}/mcp", json={"jsonrpc": "2.0", "id": 4, "method": "prompts/list"}).json().get("result", {}).get("prompts", []))
            mcp_ok = tcount >= 16 and rcount >= 2 and pcount >= 4 and not mcp_call.get("result", {}).get("isError", True)
            report["checks"]["mcp_server"] = {"ok": mcp_ok, "tool_count": tcount, "resource_count": rcount, "prompt_count": pcount}
            if not mcp_ok:
                failed.append("mcp_server")

            # 5. libngspice + JLC 7628 + .ioc audit
            sp = client.post(f"{base}/api/v1/sim/spice", json={"circuit": "rc_step", "r_ohm": 1000, "c_uf": 1.0}).json()
            st = client.post(f"{base}/api/v1/sim/stackup", json={"stackup_id": "JLC04161H-7628", "width_mm": 0.35, "gap_mm": 0.20}).json()
            au = client.post(f"{base}/api/v1/eda/audit").json()
            hw_ok = sp.get("ok") and abs(sp["metrics"]["v_1tau"] - 2.086) < 0.05 and st.get("ok") and au.get("finding_count", 0) >= 2
            report["checks"]["spice_stackup_eda"] = {"ok": hw_ok, "spice_v_1tau": sp.get("metrics", {}).get("v_1tau"), "jlc_7628_z0": st.get("results", {}).get("single_ended_z0_ohm"), "eda_findings": au.get("finding_count")}
            if not hw_ok:
                failed.append("spice_stackup_eda")

            # 6-12: Isolated config & secret restoration
            cfg_file = CONFIG_DIR / "models_config.json"
            orig_cfg_text = cfg_file.read_text(encoding="utf-8") if cfg_file.exists() else None
            orig_secret, _ = load_secret("default")
            orig_roles_mem = json.loads(json.dumps(core.squad.config))
            mock_srv = None
            try:
                test_key = "bm-selftest-ephemeral-9988"
                custom_roles = [{**r, "model": "kimi-k2.7-m2-test"} if r["id"] == "firmware" else r for r in core.squad.config["roles"]]
                client.post(f"{base}/api/v1/squad/config", json={"api_key": test_key, "roles": custom_roles})
                pub_cfg = client.get(f"{base}/api/v1/squad/config").json()
                disk_raw = cfg_file.read_text(encoding="utf-8") if cfg_file.exists() else ""
                fw_role = next((r for r in pub_cfg.get("roles", []) if r["id"] == "firmware"), {})
                sec_ok = bool(pub_cfg.get("api_key_configured") and pub_cfg.get("api_key_masked") == "****9988" and pub_cfg.get("secret_backend") in ("wincred", "dpapi") and fw_role.get("model") == "kimi-k2.7-m2-test" and (test_key not in disk_raw))
                report["checks"]["secret_store_and_role_models"] = {"ok": sec_ok, "secret_backend": pub_cfg.get("secret_backend"), "masked": pub_cfg.get("api_key_masked"), "plaintext_absent_on_disk": test_key not in disk_raw, "firmware_model": fw_role.get("model")}
                if not sec_ok:
                    failed.append("secret_store_and_role_models")

                # 7. Mock OpenAI SSE tool_calls loop
                mock_srv, mock_port, mock_meta = _start_mock_openai()
                client.post(f"{base}/api/v1/squad/config", json={"base_url": f"http://127.0.0.1:{mock_port}/v1"})
                events: list[dict[str, Any]] = []
                with client.stream("POST", f"{base}/api/v1/squad/chat/stream", json={"prompt": "请结合 @User/main.c 检查当前工程快照", "context": {"role_id": "firmware"}}) as sr:
                    for line in sr.iter_lines():
                        s = (line or "").strip()
                        if not s.startswith("data:"):
                            continue
                        p = s[5:].strip()
                        if p == "[DONE]":
                            break
                        events.append(json.loads(p))
                ev_types = [e.get("type") for e in events]
                role_ev = next((e for e in events if e.get("type") == "role_start"), {})
                done_ev = next((e for e in events if e.get("type") == "done"), {})
                bb_tools = [x.get("tool") for x in client.get(f"{base}/api/v1/squad/blackboard").json().get("recent_tool_calls", [])]
                sse_ok = bool(role_ev.get("model") == "kimi-k2.7-m2-test" and "thinking_delta" in ev_types and "tool_call_start" in ev_types and "tool_call_result" in ev_types and "text_delta" in ev_types and len(done_ev.get("tool_traces", [])) == 1 and "STM32F407" in done_ev.get("reply", "") and mock_meta["saw_tools_count"] >= 9 and mock_meta["saw_mention"] and mock_meta["saw_tool_msg"] and "ide_get_project_snapshot" in bb_tools)
                report["checks"]["m2_openai_sse_tool_calling_loop"] = {"ok": sse_ok, "rounds": mock_meta["rounds"], "saw_tools_count": mock_meta["saw_tools_count"], "saw_mention": mock_meta["saw_mention"], "saw_tool_msg": mock_meta["saw_tool_msg"], "event_types": ev_types, "blackboard_has_tool": "ide_get_project_snapshot" in bb_tools}
                if not sse_ok:
                    failed.append("m2_openai_sse_tool_calling_loop")

                # 8. M2.5 VS Code workbench APIs
                files_res = client.get(f"{base}/api/v1/ide/files").json()
                term_res = client.post(f"{base}/api/v1/ide/terminal/exec", json={"cmd": "Write-Output BM_M25_TERM_OK"}).json()
                rej_res = client.post(f"{base}/api/v1/ide/patches/reject_all").json()
                m25_ok = bool(files_res.get("ok") and len(files_res.get("files", [])) >= 5 and term_res.get("ok") and "BM_M25_TERM_OK" in term_res.get("output", "") and rej_res.get("ok"))
                report["checks"]["m25_vscode_workbench_apis"] = {"ok": m25_ok, "indexed_files": len(files_res.get("files", [])), "terminal_ok": term_res.get("ok"), "reject_all_ok": rej_res.get("ok")}
                if not m25_ok:
                    failed.append("m25_vscode_workbench_apis")

                # 9. M3/M5.7 Requirement Workbench v2.0 (Catalog, Zero-Conflict Pinmux, Refine, Validate, Commit)
                ws_root = Path(core.ide.workspace_root)
                hw_dir = ws_root / "Hardware"
                hw_existed = hw_dir.exists()
                bom_csv, spec_json = hw_dir / "BOM_JLCPCB_SMT.csv", hw_dir / "hardware_spec.json"
                staged_pid = None
                try:
                    cat = client.get(f"{base}/api/v1/arch/catalog").json()
                    dec = client.post(f"{base}/api/v1/arch/decompose", json={"requirement": "设计一块 24V 15A 带 CAN、RS485 与 Type-C 的无刷电机 FOC 驱动板", "constraints": {"interfaces": ["CAN", "RS485", "USB", "I2C"]}}).json()
                    slots = dec.get("bom_slots") or []
                    ref_res = client.post(f"{base}/api/v1/arch/refine", json={"spec": dec, "instruction": "增加一片 W25Q128 SPI Flash", "use_llm": False}).json()
                    ref_spec = ref_res.get("spec") or {}
                    ref_lcscs = {s.get("selected_lcsc") for s in (ref_spec.get("bom_slots") or [])}
                    ref_has_spi = any("SPI" in str(p.get("peripheral", "")) for p in (ref_spec.get("peripheral_budget") or []))
                    bad_spec = json.loads(json.dumps(dec))
                    bad_spec["peripheral_budget"].append({"peripheral": "TEST_COLLIDE", "pins": "PA9 (BAD_TX)", "macro_prefix": "PIN_BAD", "note": "intentional"})
                    bad_val = client.post(f"{base}/api/v1/arch/validate", json={"spec": bad_spec}).json()
                    com = client.post(f"{base}/api/v1/arch/commit", json={"spec": ref_spec}).json()
                    staged_pid = (com.get("patch") or {}).get("patch_id")
                    bb_m3 = client.get(f"{base}/api/v1/squad/blackboard").json()
                    dec_conflicts = (dec.get("pin_audit") or {}).get("conflict_count", -1)
                    ref_conflicts = (ref_spec.get("pin_audit") or {}).get("conflict_count", -1)
                    bad_conflicts = (bad_val.get("pin_audit") or {}).get("conflict_count", 0)
                    hdr_ok = "GPIO_PIN_" in str(dec.get("header_preview") or "") and "GPIOA" in str(dec.get("header_preview") or "")
                    lcsc_off = client.post(f"{base}/api/v1/arch/lcsc/search", json={"query": "TPS5430", "library_type": "basic", "offline_only": True}).json()
                    lcsc_off_ok = bool(lcsc_off.get("ok") and lcsc_off.get("count", 0) >= 1 and any(x.get("lcsc") == "C9864" for x in (lcsc_off.get("items") or [])))
                    lcsc_live = client.post(f"{base}/api/v1/arch/lcsc/search", json={"query": "TPS5430DDAR", "in_stock_only": False, "page_size": 5}).json()
                    live_items = lcsc_live.get("items") or []
                    lcsc_live_ok = bool(lcsc_live.get("ok") and lcsc_live.get("count", 0) >= 1 and all(all(k in it for k in ("lcsc", "mpn", "price_cny", "lcsc_url")) for it in live_items))
                    bom_ref = client.post(f"{base}/api/v1/arch/bom/refresh_live", json={"spec": {"bom_slots": slots[:3]}, "offline_only": True}).json()
                    m3_ok = bool(
                        cat.get("ok") and cat.get("count", 0) >= 38 and len(cat.get("categories") or {}) >= 12
                        and dec.get("ok") and len(slots) >= 10
                        and all(_re.match(r"^C\d+$", str(s.get("selected_lcsc", ""))) for s in slots)
                        and (dec.get("summary") or {}).get("basic_lib_ratio_pct", 0) >= 50
                        and dec_conflicts == 0 and ref_conflicts == 0 and bad_conflicts >= 1
                        and len((dec.get("topology_graph") or {}).get("nodes") or []) >= 5
                        and len(dec.get("dfm_checklist") or []) >= 4
                        and hdr_ok and ref_res.get("ok") and "C97521" in ref_lcscs and ref_has_spi
                        and lcsc_off_ok and lcsc_live_ok and bom_ref.get("ok")
                        and com.get("ok") and bom_csv.exists() and spec_json.exists() and staged_pid and bb_m3.get("hardware_spec")
                    )
                    report["checks"]["m3_requirement_bom_wizard"] = {
                        "ok": m3_ok, "catalog_count": cat.get("count"), "bom_slots": len(slots),
                        "basic_lib_ratio_pct": (dec.get("summary") or {}).get("basic_lib_ratio_pct"),
                        "feeder_fee_cny": (dec.get("summary") or {}).get("estimated_jlc_feeder_fee_cny"),
                        "pin_conflicts_foc_can_rs485": dec_conflicts, "pin_conflicts_after_refine": ref_conflicts,
                        "intentional_pa9_conflicts": bad_conflicts, "refine_added_w25q128": "C97521" in ref_lcscs,
                        "lcsc_offline_ok": lcsc_off_ok, "lcsc_live_ok": lcsc_live_ok,
                        "lcsc_live_online": bool(lcsc_live.get("online")), "lcsc_live_source": lcsc_live.get("source_used"),
                        "bom_refresh_ok": bool(bom_ref.get("ok")),
                        "header_has_hal_gpio": hdr_ok, "bom_csv_exists": bom_csv.exists(), "blackboard_synced": bool(bb_m3.get("hardware_spec")),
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

                # 10. M4 Run & Debug (ELF, Flash, Live Watch, SVD)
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
                m4_ok = bool(elf_parsed.get("ok") and "g_speed_pid" in sym_names and "PID_Update" in sym_names and fl.get("ok") and len(fl.get("steps") or []) >= 4 and (fl.get("lock_info") or {}).get("released") is True and lw_samp.get("ok") and lw_wr_ok and svd_res.get("ok") and {"UE", "TE", "RE"}.issubset(active_f))
                report["checks"]["m4_mcu_debug_livewatch_svd"] = {"ok": m4_ok, "elf_symbols": sym_names, "flash_steps": len(fl.get("steps") or []), "flash_mode": fl.get("mode"), "live_watch_write_ok": lw_wr_ok, "svd_active_fields": sorted(active_f)}
                if not m4_ok:
                    failed.append("m4_mcu_debug_livewatch_svd")

                # 11. M5 External EDA bridges + SPICE sweep
                sw_res = client.post(f"{base}/api/v1/sim/spice_sweep", json={"circuit": "rc_step", "sweep_param": "c_uf", "values": [0.5, 1.0, 2.0]}).json()
                eext_resp = client.get(f"{base}/api/v1/eda/jlceda/eext")
                eext_entries = zipfile.ZipFile(_io := io.BytesIO(eext_resp.content), "r").namelist() if eext_resp.status_code == 200 else []
                ws_err: list[str] = []

                def _mock_jlc() -> None:
                    try:
                        with _ws_connect(f"ws://127.0.0.1:{port}/ws/eda/jlceda", proxy=None, open_timeout=5) as ws_cli:
                            ws_cli.send(json.dumps({"type": "hello", "client": "jlceda_selftest"}))
                            req_obj = json.loads(ws_cli.recv(timeout=6))
                            ws_cli.send(json.dumps({"jsonrpc": "2.0", "id": req_obj.get("id"), "result": {"placed_count": 6, "sheet": "SCH_1"}}))
                            time.sleep(0.15)
                    except Exception as exc:
                        ws_err.append(repr(exc))

                ws_t = threading.Thread(target=_mock_jlc, daemon=True)
                ws_t.start()
                time.sleep(0.25)
                jlc_live = client.post(f"{base}/api/v1/eda/bridge", json={"target": "jlceda", "action": "push_bom"}).json()
                ws_t.join(timeout=3.0)
                ad_res = client.post(f"{base}/api/v1/eda/bridge", json={"target": "altium", "action": "apply_stackup_rules", "execute_live": False}).json()
                m5_ok = bool(sw_res.get("ok") and len(sw_res.get("runs") or []) == 3 and sw_res.get("recommended_value") is not None and sw_res.get("plot_path") and Path(sw_res["plot_path"]).exists() and "extension.json" in eext_entries and "dist/index.js" in eext_entries and jlc_live.get("ok") and jlc_live.get("live_connected") is True and (jlc_live.get("result") or {}).get("placed_count") == 6 and ad_res.get("ok") and Path(ad_res.get("script_path", "")).exists() and Path(ad_res.get("cmd_file", "")).exists())
                report["checks"]["m5_external_eda_bridges_and_spice_sweep"] = {"ok": m5_ok, "sweep_runs": len(sw_res.get("runs") or []), "recommended_value": sw_res.get("recommended_value"), "eext_files": eext_entries, "jlceda_ws_live_ok": bool(jlc_live.get("live_connected") and (jlc_live.get("result") or {}).get("placed_count") == 6), "jlceda_ws_err": ws_err, "altium_script_exists": bool(ad_res.get("script_path") and Path(ad_res["script_path"]).exists())}
                if not m5_ok:
                    failed.append("m5_external_eda_bridges_and_spice_sweep")

                # 12. M5.5 Unified VS Code Settings Center
                orig_settings_text = _SETTINGS_FILE.read_text(encoding="utf-8") if _SETTINGS_FILE.exists() else None
                orig_settings_mem = core.settings.get_all()
                created_slug = "selftest-skill"
                try:
                    gs = client.get(f"{base}/api/v1/settings").json()
                    us = client.post(f"{base}/api/v1/settings", json={"settings": {"editor": {"fontSize": 15}, "ai": {"maxToolRounds": 4, "api_key": test_key}, "serial": {"maxTargetRpmLimit": 2400.0}}}).json()
                    settings_disk_raw = _SETTINGS_FILE.read_text(encoding="utf-8") if _SETTINGS_FILE.exists() else ""
                    tc_res = client.post(f"{base}/api/v1/settings/ai/test_connection", json={"base_url": f"http://127.0.0.1:{mock_port}/v1"}).json()
                    sk_add = client.post(f"{base}/api/v1/settings/skills", json={"action": "save", "slug": created_slug, "name": "SelfTest Skill", "description": "Ephemeral", "body": "Verify."}).json()
                    sk_has_new = any(x.get("slug") == created_slug for x in (sk_add.get("skills") or []))
                    sk_del = client.post(f"{base}/api/v1/settings/skills", json={"action": "delete", "slug": created_slug}).json()
                    sk_removed = not any(x.get("slug") == created_slug for x in (sk_del.get("skills") or []))
                    m55_ok = bool(gs.get("ok") and len(gs.get("skills") or []) >= 4 and {"editor", "workbench", "ai", "serial", "toolchains"}.issubset(set((gs.get("settings") or {}).keys())) and us.get("ok") and us["settings"]["editor"]["fontSize"] == 15 and us["settings"]["ai"]["maxToolRounds"] == 4 and float(us["settings"]["serial"]["maxTargetRpmLimit"]) == 2400.0 and (test_key not in settings_disk_raw) and tc_res.get("ok") and tc_res.get("count", 0) >= 3 and sk_has_new and sk_removed)
                    report["checks"]["m55_unified_vscode_settings_center"] = {"ok": m55_ok, "builtin_skills": len(gs.get("skills") or []), "plaintext_absent_in_settings_json": test_key not in settings_disk_raw, "relay_models_discovered": tc_res.get("models"), "relay_latency_ms": tc_res.get("latency_ms"), "custom_skill_crud_ok": bool(sk_has_new and sk_removed)}
                    if not m55_ok:
                        failed.append("m55_unified_vscode_settings_center")
                finally:
                    core.squad.delete_user_skill(created_slug)
                    if orig_settings_text is not None:
                        _SETTINGS_FILE.write_text(orig_settings_text, encoding="utf-8")
                        core.settings._data = core.settings._load()
                    else:
                        _SETTINGS_FILE.unlink(missing_ok=True)
                        core.settings._data = orig_settings_mem
                    core.apply_settings()

                # 13. M5.6 Modular Architecture, Pydantic v2 Contracts & <=500 Line Gate
                arch_res = run_architecture_and_contracts_check(root_dir)
                report["checks"]["m56_modular_architecture_and_contracts"] = arch_res
                if not arch_res.get("ok"):
                    failed.append("m56_modular_architecture_and_contracts")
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
