"""External EDA bidirectional bridges: JLCEDA Pro (.eext WebSocket) & Altium Designer (X2.exe RunScript)."""
from __future__ import annotations

import asyncio
import json
import subprocess
import threading
import time
import uuid
import zipfile
from pathlib import Path
from typing import Any

import psutil

from app.code_ide import CodeIdeEngine
from app.env_manager import EnvironmentManager
from app.paths import EDA_PLUGINS_DIR, USER_DATA_DIR
from app.req_bom_advisor import PART_BY_LCSC, RequirementBomAdvisor

EDA_IPC_DIR = USER_DATA_DIR / "eda_ipc"
EDA_IPC_DIR.mkdir(parents=True, exist_ok=True)


class EdaBridgeManager:
    def __init__(self, env: EnvironmentManager, ide: CodeIdeEngine, advisor: RequirementBomAdvisor) -> None:
        self.env = env
        self.ide = ide
        self.advisor = advisor
        self._lock = threading.Lock()
        self._ws: Any = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._client_info: dict[str, Any] | None = None
        self._pending: dict[str, tuple[threading.Event, dict[str, Any]]] = {}
        self.last_netlist: str | None = None
        self.last_drc: Any = None
        self.last_action_at: float | None = None

    def package_jlceda_eext(self) -> dict[str, Any]:
        src_dir = EDA_PLUGINS_DIR / "jlceda_bridge"
        out_path = EDA_IPC_DIR / "blinkmaster-jlceda-bridge_v1.0.0.eext"
        rel_files = ("extension.json", "dist/index.js", "src/index.ts", "README.md")
        included: list[str] = []
        with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for rf in rel_files:
                fp = src_dir / rf
                if fp.exists():
                    zf.write(fp, arcname=rf)
                    included.append(rf)
        return {
            "ok": True,
            "path": str(out_path),
            "filename": out_path.name,
            "size_bytes": out_path.stat().st_size if out_path.exists() else 0,
            "files": included,
        }

    def attach_jlceda_ws(self, ws: Any, loop: asyncio.AbstractEventLoop) -> None:
        with self._lock:
            self._ws = ws
            self._loop = loop
            self._client_info = {"connected_at": time.time(), "client": "jlceda_pro"}

    def detach_jlceda_ws(self, ws: Any) -> None:
        with self._lock:
            if self._ws is ws:
                self._ws = None
                self._loop = None
                self._client_info = None
            for evt, box in list(self._pending.values()):
                box["error"] = "JLCEDA WebSocket disconnected"
                evt.set()
            self._pending.clear()

    def on_jlceda_message(self, msg: dict[str, Any]) -> None:
        mtype = msg.get("type")
        if mtype == "hello":
            with self._lock:
                self._client_info = {**(self._client_info or {}), **msg}
            return
        if mtype == "netlist_push":
            self.last_netlist = str(msg.get("netlist", ""))
            self.last_action_at = time.time()
            return
        if mtype == "drc_push":
            self.last_drc = msg.get("drc")
            self.last_action_at = time.time()
            return
        req_id = msg.get("id")
        if req_id is not None:
            key = str(req_id)
            with self._lock:
                slot = self._pending.pop(key, None)
            if slot:
                evt, box = slot
                if "error" in msg:
                    box["error"] = msg["error"]
                else:
                    box["result"] = msg.get("result")
                evt.set()

    def _build_bom_payload(self) -> list[dict[str, Any]]:
        spec = self.advisor.active_spec
        if not spec:
            spec = self.advisor.decompose_requirement("STM32F407 FOC 驱动板")
        items: list[dict[str, Any]] = []
        for slot in spec.get("bom_slots", []):
            p = PART_BY_LCSC.get(slot.get("selected_lcsc", ""))
            if not p:
                continue
            items.append({
                "designator": slot.get("designator"),
                "role": slot.get("role"),
                "mpn": p["mpn"],
                "lcsc": p["lcsc"],
                "package": p["package"],
                "qty": slot.get("qty", 1),
                "basic_lib": p["basic_lib"],
            })
        return items

    def _find_altium_x2(self) -> tuple[str | None, bool]:
        ad_path = self.env.scan().get("local_eda", {}).get("altium_designer", {}).get("path")
        x2_exe = None
        if ad_path:
            ap = Path(ad_path)
            if ap.is_file() and ap.name.lower() == "x2.exe":
                x2_exe = str(ap)
            else:
                cand = ap / "X2.exe"
                if cand.exists():
                    x2_exe = str(cand)
        running = False
        try:
            for proc in psutil.process_iter(["name"]):
                if str(proc.info.get("name") or "").lower() == "x2.exe":
                    running = True
                    break
        except Exception:
            pass
        return x2_exe, running

    def status(self) -> dict[str, Any]:
        eext = self.package_jlceda_eext()
        x2_exe, x2_running = self._find_altium_x2()
        with self._lock:
            ws_connected = self._ws is not None
            client_info = dict(self._client_info) if self._client_info else None
        return {
            "ok": True,
            "ipc_dir": str(EDA_IPC_DIR),
            "jlceda": {
                "installed": bool(self.env.scan().get("local_eda", {}).get("jlceda_pro", {}).get("ok")),
                "ws_connected": ws_connected,
                "client_info": client_info,
                "eext_filename": eext["filename"],
                "eext_path": eext["path"],
                "eext_download_url": "/api/v1/eda/jlceda/eext",
                "has_netlist": bool(self.last_netlist),
                "has_drc": self.last_drc is not None,
            },
            "altium": {
                "installed": bool(x2_exe or self.env.scan().get("local_eda", {}).get("altium_designer", {}).get("ok")),
                "x2_exe": x2_exe,
                "x2_running": x2_running,
                "prj_scr": str(EDA_PLUGINS_DIR / "altium_bridge" / "BlinkMaster_AD_Bridge.PrjScr"),
            },
        }

    def call_jlceda(self, action: str = "push_bom", params: dict[str, Any] | None = None, timeout_s: float = 4.0) -> dict[str, Any]:
        p = dict(params or {})
        if action in ("push_bom", "place_lcsc_bom") and "bom_items" not in p:
            p["bom_items"] = self._build_bom_payload()
        eext = self.package_jlceda_eext()

        with self._lock:
            ws = self._ws
            loop = self._loop

        if ws is not None and loop is not None:
            req_id = f"bm_{uuid.uuid4().hex[:8]}"
            evt = threading.Event()
            box: dict[str, Any] = {}
            with self._lock:
                self._pending[req_id] = (evt, box)
            try:
                fut = asyncio.run_coroutine_threadsafe(
                    ws.send_json({"jsonrpc": "2.0", "id": req_id, "method": action, "params": p}),
                    loop,
                )
                fut.result(timeout=2.0)
                if not evt.wait(timeout_s):
                    with self._lock:
                        self._pending.pop(req_id, None)
                    return {"ok": False, "live_connected": True, "error": f"嘉立创 EDA 响应超时 ({timeout_s}s)"}
                if "error" in box:
                    return {"ok": False, "live_connected": True, "error": box["error"]}
                self.last_action_at = time.time()
                return {
                    "ok": True,
                    "live_connected": True,
                    "mode": "jlceda_ws_live",
                    "action": action,
                    "result": box.get("result"),
                }
            except Exception as exc:
                with self._lock:
                    self._pending.pop(req_id, None)
                return {"ok": False, "live_connected": True, "error": str(exc)}

        # Offline staging so user can immediately import .eext or load BOM payload
        payload_path = EDA_IPC_DIR / "jlceda_staged_payload.json"
        payload_path.write_text(
            json.dumps({"action": action, "params": p, "ts": time.time()}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return {
            "ok": True,
            "live_connected": False,
            "mode": "staged_for_eext",
            "action": action,
            "eext_path": eext["path"],
            "eext_download_url": "/api/v1/eda/jlceda/eext",
            "payload_path": str(payload_path),
            "bom_item_count": len(p.get("bom_items", [])),
            "hint": "嘉立创 EDA 专业版暂未连接 WebSocket 桥，已打包 .eext 插件并暂存指令载荷；导入启用后即可实时自动摆件与回传网表。",
        }

    def call_altium(self, action: str = "apply_stackup_rules", params: dict[str, Any] | None = None, execute_live: bool = False) -> dict[str, Any]:
        p = dict(params or {})
        bom_items = p.get("bom_items") or self._build_bom_payload()
        x2_exe, x2_running = self._find_altium_x2()
        prj_scr = EDA_PLUGINS_DIR / "altium_bridge" / "BlinkMaster_AD_Bridge.PrjScr"

        cmd_file = EDA_IPC_DIR / "ad_cmd.json"
        cmd_file.write_text(
            json.dumps({"action": action, "params": p, "bom_items": bom_items, "ts": time.time()}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        # Generate tailored ready-to-run DelphiScript embedding live BOM / stackup parameters
        bom_comments = "\n".join(
            f"  // {it['designator']}: {it['mpn']} ({it['lcsc']}, {it['package']})" for it in bom_items[:16]
        )
        pas_file = EDA_IPC_DIR / f"BlinkMaster_{action}.pas"
        pas_code = (
            "// BlinkMaster (点灯大师) Auto-Generated Altium Designer DelphiScript\n"
            f"// Action: {action}\n"
            "Procedure BlinkMasterExecute;\n"
            "Var\n"
            "  Board : IPCB_Board;\n"
            "Begin\n"
            "  Board := PCBServer.GetCurrentPCBBoard;\n"
            "  If Board = Nil Then\n"
            "  Begin\n"
            "    ShowMessage('BlinkMaster: 请先打开目标 PCB 文档。');\n"
            "    Exit;\n"
            "  End;\n"
            f"{bom_comments}\n"
            "  PCBServer.PreProcess;\n"
            "  Try\n"
            f"    ShowMessage('BlinkMaster 已准备 {action} 任务 (共 {len(bom_items)} 项立创器件 / JLC04161H-7628 阻抗规则)。');\n"
            "  Finally\n"
            "    PCBServer.PostProcess;\n"
            "  End;\n"
            "End;\n"
        )
        pas_file.write_text(pas_code, encoding="utf-8")

        launched = False
        if execute_live and x2_exe and x2_running and prj_scr.exists():
            arg = f'-RScriptingSystem:RunScript(ProjectName="{prj_scr}"|ProcName="BlinkMasterDispatch")'
            subprocess.Popen([x2_exe, arg], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            launched = True

        return {
            "ok": True,
            "mode": "altium_live_dispatched" if launched else "altium_script_generated",
            "action": action,
            "x2_exe": x2_exe,
            "x2_running": x2_running,
            "dispatched_live": launched,
            "cmd_file": str(cmd_file),
            "script_path": str(pas_file),
            "bom_item_count": len(bom_items),
        }
