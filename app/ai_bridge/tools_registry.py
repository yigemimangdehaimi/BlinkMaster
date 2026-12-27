"""Unified 15-tool AI Bridge dispatcher (shared by 5-role squad, REST API, and external MCP)."""
from __future__ import annotations

import time
from collections import deque
from pathlib import Path
from typing import Any

from app.ai_bridge.analyzer import TelemetryAnalyzer
from app.ai_bridge.tool_schemas import TOOL_DEFINITIONS, summarize_tool_output
from app.code_ide import CodeIdeEngine
from app.eda_bridge import EdaBridgeManager
from app.mcu_devops import McuDevOps
from app.req_bom_advisor import RequirementBomAdvisor
from app.serial_hub import SerialHub
from app.sim_eda import audit_ioc_vs_netlist, calc_jlc_stackup_impedance, run_spice_sweep, run_spice_transient

__all__ = ["AIToolsRegistry", "summarize_tool_output"]


class AIToolsRegistry:
    def __init__(
        self,
        ide: CodeIdeEngine,
        serial_hub: SerialHub,
        analyzer: TelemetryAnalyzer,
        mcu: McuDevOps,
        advisor: RequirementBomAdvisor | None = None,
        eda_bridge: EdaBridgeManager | None = None,
    ) -> None:
        self.ide = ide
        self.serial_hub = serial_hub
        self.analyzer = analyzer
        self.mcu = mcu
        self.advisor = advisor or RequirementBomAdvisor()
        self.eda_bridge = eda_bridge
        self.last_capture: dict[str, Any] | None = None
        self.last_sim_result: dict[str, Any] | None = None
        self.last_eda_audit: dict[str, Any] | None = None
        self.tool_call_log: deque[dict[str, Any]] = deque(maxlen=50)

    def tool_definitions(self) -> list[dict[str, Any]]:
        return TOOL_DEFINITIONS

    def openai_tools(self, allowed_names: set[str] | None = None) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for t in self.tool_definitions():
            if allowed_names and t["name"] not in allowed_names:
                continue
            out.append({"type": "function", "function": {"name": t["name"], "description": t["description"], "parameters": t["inputSchema"]}})
        return out

    def call_tool(self, name: str, args: dict[str, Any] | None = None, source: str = "internal") -> dict[str, Any]:
        params = args or {}
        t0 = time.perf_counter()
        try:
            res = self._dispatch_tool(name, params)
        except Exception as exc:
            res = {"ok": False, "error": str(exc)}
        self.tool_call_log.append({
            "ts": time.time(),
            "source": source,
            "tool": name,
            "args": params,
            "ok": bool(res.get("ok", True)),
            "duration_ms": round((time.perf_counter() - t0) * 1000.0, 1),
            "summary": summarize_tool_output(name, res),
        })
        return res

    def _dispatch_tool(self, name: str, params: dict[str, Any]) -> dict[str, Any]:
        if name == "telemetry_capture_waveform":
            samples = self.serial_hub.capture_window(duration_ms=int(params.get("duration_ms", 1200)), stimulus_cmd=params.get("stimulus_cmd"), trigger_channel=params.get("trigger_channel"), trigger_threshold=params.get("trigger_threshold"), pre_trigger_ms=int(params.get("pre_trigger_ms", 150)))
            res = self.analyzer.analyze_and_save(samples, channel_names=self.serial_hub.channel_names, sample_rate_hz=self.serial_hub.sample_rate_hz)
            if res.get("ok"):
                self.last_capture = res
            return res
        if name == "telemetry_query_serial_logs":
            logs = self.serial_hub.query_logs(limit=int(params.get("limit", 50)), pattern=params.get("pattern"), level=params.get("level"))
            return {"ok": True, "count": len(logs), "logs": logs}
        if name == "telemetry_analyze_last":
            if not self.last_capture:
                samples = self.serial_hub.get_recent_samples(300)
                res = self.analyzer.analyze_and_save(samples, channel_names=self.serial_hub.channel_names)
                if res.get("ok"):
                    self.last_capture = res
                return res
            return self.last_capture
        if name == "ide_get_project_snapshot":
            return self.ide.get_snapshot()
        if name == "ide_read_or_search_code":
            return self.ide.read_file(str(params["path"])) if params.get("path") else {"ok": True, "hits": self.ide.search(str(params.get("query", "")))}
        if name == "ide_propose_code_patch":
            return self.ide.stage_patch(rel_path=str(params["path"]), proposed_content=str(params["proposed_content"]), title=str(params.get("title", "AI Code Patch")), summary=str(params.get("summary", "")))
        if name == "mcu_build_or_decode_fault":
            if params.get("action") == "build":
                res = self.mcu.run_build(str(self.ide.workspace_root))
                self.ide.diagnostics = res.get("diagnostics", [])
                return res
            dec = self.mcu.decode_hardfault(pc=str(params.get("pc", "0x08001234")), lr=str(params.get("lr", "0x08001180")), cfsr=str(params.get("cfsr", "0x00008200")), hfsr=str(params.get("hfsr", "0x40000000")), bfar=str(params.get("bfar", "0x00000004")))
            if dec.get("source_location"):
                loc = dec["source_location"]
                self.ide.hardfault_marker = {"file": loc["file"], "line": loc["line"], "message": dec["summary"]}
            return dec
        if name == "sim_run_spice_or_stackup":
            if params.get("mode") == "stackup":
                res = calc_jlc_stackup_impedance(stackup_id=str(params.get("stackup_id", "JLC04161H-7628")), width_mm=float(params.get("width_mm", 0.35)), gap_mm=float(params.get("gap_mm", 0.20)))
            else:
                res = run_spice_transient(circuit=str(params.get("circuit", "rc_step")), r_ohm=float(params.get("r_ohm", 1000.0)), c_uf=float(params.get("c_uf", 1.0)), l_uh=float(params.get("l_uh", 10.0)))
            self.last_sim_result = res
            return res
        if name == "eda_audit_ioc_netlist":
            root = Path(self.ide.workspace_root)
            ioc_files, net_files = list(root.rglob("*.ioc")), list(root.rglob("*.net"))
            if not ioc_files or not net_files:
                return {"ok": False, "error": "当前工程未同时包含 .ioc 和 .net 文件"}
            res = audit_ioc_vs_netlist(ioc_files[0].read_text(encoding="utf-8", errors="ignore"), net_files[0].read_text(encoding="utf-8", errors="ignore"))
            res["ioc_file"], res["net_file"] = ioc_files[0].name, net_files[0].name
            self.last_eda_audit = res
            return res
        if name == "arch_decompose_and_select_bom":
            cons = {k: params[k] for k in ("voltage", "layers", "interfaces", "features", "strategy", "stackup_id") if params.get(k) is not None and params.get(k) != ""}
            return self.advisor.decompose_requirement(str(params.get("requirement", "")), cons)
        if name == "arch_commit_hardware_spec":
            spec = params.get("spec")
            if not isinstance(spec, dict) or not spec.get("bom_slots"):
                spec = self.advisor.active_spec or self.advisor.decompose_requirement(str(params.get("requirement", "")))
            return self.advisor.commit_hardware_spec(self.ide, spec, params.get("selected_overrides"))
        if name == "mcu_live_watch":
            return self.mcu.live_watch(action=str(params.get("action", "sample")), variables=params.get("variables"), var_name=params.get("var_name"), value=params.get("value"), samples_count=int(params.get("samples_count", 8)), interval_ms=int(params.get("interval_ms", 25)))
        if name == "mcu_inspect_svd":
            return self.mcu.inspect_svd(peripheral=str(params.get("peripheral", "SCB")), register=params.get("register"), hex_value=params.get("hex_value"))
        if name == "sim_run_spice_sweep":
            res = run_spice_sweep(circuit=str(params.get("circuit", "buck_lc")), sweep_param=str(params.get("sweep_param", "c_uf")), values=params.get("values"), r_ohm=float(params.get("r_ohm", 12.0)), c_uf=float(params.get("c_uf", 4.7)), l_uh=float(params.get("l_uh", 10.0)))
            self.last_sim_result = res
            return res
        if name == "eda_external_bridge":
            if not self.eda_bridge:
                return {"ok": False, "error": "EDA bridge manager 未初始化"}
            tgt, act = str(params.get("target", "status")).lower(), str(params.get("action", "push_bom"))
            if tgt == "jlceda":
                return self.eda_bridge.call_jlceda(action=act, params=params.get("params"))
            if tgt == "altium":
                return self.eda_bridge.call_altium(action=act, params=params.get("params"), execute_live=bool(params.get("execute_live", False)))
            return self.eda_bridge.status()
        if name == "lcsc_search_components":
            from app.arch.lcsc_live_client import search_lcsc_live
            return search_lcsc_live(
                query=str(params.get("query", "")),
                library_type=str(params.get("library_type", "all")),
                package=str(params.get("package", "")),
                brand=str(params.get("brand", "")),
                category=str(params.get("category", "")),
                in_stock_only=bool(params.get("in_stock_only", True)),
                min_stock=int(params.get("min_stock", 0) or 0),
                sort_by=str(params.get("sort_by", "relevance")),
                page_size=int(params.get("page_size", 20) or 20),
                source=str(params.get("source", "auto")),
                eda_bridge=self.eda_bridge,
            )
        return {"ok": False, "error": f"Unknown tool: {name}"}
