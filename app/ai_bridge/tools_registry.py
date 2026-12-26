"""Unified 9-tool AI Bridge registry (shared by internal 5-role squad, REST API, and external MCP)."""
from __future__ import annotations

from collections import deque
from pathlib import Path
import time
from typing import Any

from app.ai_bridge.analyzer import TelemetryAnalyzer
from app.code_ide import CodeIdeEngine
from app.eda_bridge import EdaBridgeManager
from app.mcu_devops import McuDevOps
from app.req_bom_advisor import RequirementBomAdvisor
from app.serial_hub import SerialHub
from app.sim_eda import audit_ioc_vs_netlist, calc_jlc_stackup_impedance, run_spice_sweep, run_spice_transient


def summarize_tool_output(name: str, res: dict[str, Any]) -> str:
    if not res.get("ok", True):
        return f"失败: {str(res.get('error', 'unknown error'))[:80]}"
    if name == "telemetry_capture_waveform":
        sr = res.get("step_response") or {}
        return f"采集 {res.get('samples', 0)} 点, 超调 {sr.get('overshoot_pct', 0)}%, Ts={sr.get('settling_time_2pct_ms', 0)}ms"
    if name == "telemetry_query_serial_logs":
        return f"命中 {res.get('count', len(res.get('logs', [])))} 条串口日志"
    if name == "telemetry_analyze_last":
        return f"最近快照 {res.get('capture_id', 'N/A')} ({res.get('samples', 0)} 点)"
    if name == "ide_get_project_snapshot":
        return f"{res.get('mcu_name', 'MCU')} · {res.get('files_indexed', 0)} 个文件 · 待审补丁 {len(res.get('pending_patches', []))}"
    if name == "ide_read_or_search_code":
        if "path" in res:
            return f"读取 {res.get('path')} ({res.get('line_count', 0)} 行, {res.get('encoding', 'utf-8').upper()})"
        return f"搜索命中 {len(res.get('hits', []))} 处"
    if name == "ide_propose_code_patch":
        return f"生成待审 Diff {res.get('patch_id')} ({res.get('rel_path')})"
    if name == "mcu_build_or_decode_fault":
        loc = res.get("source_location")
        if loc:
            return f"定位崩溃 {loc.get('file')}:{loc.get('line')}"
        return str(res.get("output", "编译检查完成"))[:72]
    if name == "sim_run_spice_or_stackup":
        if "results" in res:
            return f"Z0={res['results'].get('single_ended_z0_ohm')}Ω, Zdiff={res['results'].get('diff_zdiff_ohm')}Ω"
        metrics = res.get("metrics") or {}
        return f"SPICE V(1tau)={metrics.get('v_1tau')}V, Vfinal={metrics.get('v_final')}V"
    if name == "eda_audit_ioc_netlist":
        return f"核查 {res.get('nets_checked', 0)} 条网络, 检出 {res.get('finding_count', 0)} 项风险"
    if name == "arch_decompose_and_select_bom":
        sm = res.get("summary") or {}
        return f"生成 {sm.get('total_unique_parts', 0)} 类选型 (基础库 {sm.get('basic_lib_ratio_pct', 0)}%, ¥{sm.get('estimated_bom_cny', 0)})"
    if name == "arch_commit_hardware_spec":
        return f"已导出 {res.get('bom_path')} 并提交 board_pinmux.h 补丁"
    if name == "mcu_live_watch":
        if "written_value" in res:
            return f"已在线写入 {res.get('var_name')} = {res.get('written_value')}"
        if "elf_variables" in res:
            return f"可用变量 {len(res.get('sim_variables', []))} (虚拟) / {len(res.get('elf_variables', []))} (ELF)"
        return f"Live Watch 采样 {res.get('samples_count', 0)} 帧 ({res.get('mode')})"
    if name == "mcu_inspect_svd":
        return f"{res.get('peripheral')}.{res.get('register')}={res.get('hex_value')} (置位: {','.join(res.get('active_fields', [])) or '无'})"
    if name == "sim_run_spice_sweep":
        return f"扫参 {len(res.get('runs', []))} 组，最优 {res.get('sweep_param')}={res.get('recommended_value')}"
    if name == "eda_external_bridge":
        return f"{res.get('mode', res.get('action', 'status'))} (live={res.get('live_connected', res.get('dispatched_live', False))})"
    return "执行完成"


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

    def openai_tools(self, allowed_names: set[str] | None = None) -> list[dict[str, Any]]:
        """Convert registry tool schemas into standard OpenAI Chat Completions tools format."""
        out: list[dict[str, Any]] = []
        for t in self.tool_definitions():
            if allowed_names and t["name"] not in allowed_names:
                continue
            out.append({
                "type": "function",
                "function": {
                    "name": t["name"],
                    "description": t["description"],
                    "parameters": t["inputSchema"],
                },
            })
        return out

    def tool_definitions(self) -> list[dict[str, Any]]:
        return [
            {
                "name": "telemetry_capture_waveform",
                "description": "自动抓取串口/VOFA+ 多通道波形（支持定长采样、条件单次触发含触发前环形缓冲、以及先发激励指令再录波），并自动执行 NumPy/SciPy 时频域与阶跃响应量化分析。",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "duration_ms": {"type": "integer", "default": 1200, "description": "录波时长 (ms)"},
                        "stimulus_cmd": {"type": "string", "description": "可选：抓数前自动下发的激励指令，例如 step 1400"},
                        "trigger_channel": {"type": "integer", "description": "可选：条件触发通道索引"},
                        "trigger_threshold": {"type": "number", "description": "可选：条件触发阈值"},
                        "pre_trigger_ms": {"type": "integer", "default": 150, "description": "触发前环形缓冲保留时长 (ms)"},
                    },
                },
            },
            {
                "name": "telemetry_query_serial_logs",
                "description": "检索毫秒级 .jsonl 串口黑匣子日志，支持按正则或级别筛选异常与 HardFault 栈帧。",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "limit": {"type": "integer", "default": 50},
                        "pattern": {"type": "string"},
                        "level": {"type": "string"},
                    },
                },
            },
            {
                "name": "telemetry_analyze_last",
                "description": "对最近一次采集缓存执行二次量化统计摘要返回。",
                "inputSchema": {"type": "object", "properties": {}},
            },
            {
                "name": "ide_get_project_snapshot",
                "description": "获取当前工程快照：MCU型号、Keil/CubeIDE 目标名、当前打开文件、报错诊断与待审批 Diff 列表。",
                "inputSchema": {"type": "object", "properties": {}},
            },
            {
                "name": "ide_read_or_search_code",
                "description": "读取工程源码（自动识别 GBK/UTF-8 防乱码并附带 tree-sitter C/C++ 符号大纲）或在工作区搜索关键字。",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "相对工程根目录的文件路径"},
                        "query": {"type": "string", "description": "跨文件搜索关键词"},
                    },
                },
            },
            {
                "name": "ide_propose_code_patch",
                "description": "提交结构化代码修改补丁到 Monaco DiffEditor，供工程师红绿对比审批（不直接覆盖源文件）。",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string"},
                        "proposed_content": {"type": "string"},
                        "title": {"type": "string"},
                        "summary": {"type": "string"},
                    },
                    "required": ["path", "proposed_content", "title"],
                },
            },
            {
                "name": "mcu_build_or_decode_fault",
                "description": "执行工程编译语法检查，或解码 Cortex-M HardFault 寄存器 (PC/LR/CFSR/HFSR/BFAR) 并定位源码行号。",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "action": {"type": "string", "enum": ["build", "decode_fault"], "default": "decode_fault"},
                        "pc": {"type": "string", "default": "0x08001234"},
                        "lr": {"type": "string", "default": "0x08001180"},
                        "cfsr": {"type": "string", "default": "0x00008200"},
                        "hfsr": {"type": "string", "default": "0x40000000"},
                        "bfar": {"type": "string", "default": "0x00000004"},
                    },
                },
            },
            {
                "name": "sim_run_spice_or_stackup",
                "description": "调用内存级 libngspice-0.dll 跑电路瞬态仿真，或计算嘉立创 4层/2层叠层单端/差分阻抗与走线温升。",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "mode": {"type": "string", "enum": ["spice", "stackup"], "default": "spice"},
                        "circuit": {"type": "string", "default": "rc_step"},
                        "r_ohm": {"type": "number", "default": 1000.0},
                        "c_uf": {"type": "number", "default": 1.0},
                        "l_uh": {"type": "number", "default": 10.0},
                        "stackup_id": {"type": "string", "default": "JLC04161H-7628"},
                        "width_mm": {"type": "number", "default": 0.35},
                        "gap_mm": {"type": "number", "default": 0.20},
                    },
                },
            },
            {
                "name": "eda_audit_ioc_netlist",
                "description": "交叉审查 STM32CubeMX (.ioc) 与原理图网表，自动检出 UART TX/RX 接反、I2C 漏上拉与 SWD 冲突，并生成 Altium DelphiScript。",
                "inputSchema": {"type": "object", "properties": {}},
            },
            {
                "name": "arch_decompose_and_select_bom",
                "description": "需求拆解与立创商城元器件选型：根据自然语言需求生成电源树、嘉立创叠层推荐、无冲突 MCU 外设引脚预算及基础库优先的真实 C 编号 BOM。",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "requirement": {"type": "string", "description": "一句话硬件/系统需求描述"},
                        "voltage": {"type": "string", "description": "可选：5V/12V/24V/36V"},
                        "layers": {"type": "integer", "description": "可选：2 或 4"},
                        "interfaces": {"type": "array", "items": {"type": "string"}, "description": "可选：CAN/RS485/USB/I2C"},
                    },
                    "required": ["requirement"],
                },
            },
            {
                "name": "arch_commit_hardware_spec",
                "description": "确认选型并写入 Hardware/hardware_spec.json、嘉立创 SMT BOM (Hardware/BOM_JLCPCB_SMT.csv)，同时向 Monaco DiffEditor 提交 User/board_pinmux.h 补丁。",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "spec": {"type": "object", "description": "可选：arch_decompose_and_select_bom 返回的规格对象"},
                        "requirement": {"type": "string", "description": "可选：未传 spec 时按该需求即时拆解并落盘"},
                        "selected_overrides": {"type": "object", "description": "可选：{slot_id: lcsc_code} 备选料覆盖"},
                    },
                },
            },
            {
                "name": "mcu_live_watch",
                "description": "无停机 Live Watch 内存变量监控与在线调参（基于 pyOCD CoreSight AHB-AP，无探针时回退 SIM-STM32-FOC 虚拟目标）。",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "action": {"type": "string", "enum": ["list_symbols", "sample", "write"], "default": "sample"},
                        "variables": {"type": "array", "items": {"type": "string"}},
                        "var_name": {"type": "string"},
                        "value": {"type": "number"},
                        "samples_count": {"type": "integer", "default": 8},
                        "interval_ms": {"type": "integer", "default": 25},
                    },
                },
            },
            {
                "name": "mcu_inspect_svd",
                "description": "使用 CMSIS-SVD 将 MCU 外设寄存器十六进制值解码为可读的中文位域清单（支持 SCB/TIM1/USART1/ADC1/CAN1/I2C1 及本地 STM32F407.svd）。",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "peripheral": {"type": "string", "default": "SCB"},
                        "register": {"type": "string"},
                        "hex_value": {"type": "string", "default": "0x00008200"},
                    },
                },
            },
            {
                "name": "sim_run_spice_sweep",
                "description": "批量调用 libngspice-0.dll 执行阻容/电感参数扫描（Sweep），自动选出超调与纹波最优值并输出暗黑多曲线对比图。",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "circuit": {"type": "string", "enum": ["rc_step", "buck_lc"], "default": "buck_lc"},
                        "sweep_param": {"type": "string", "enum": ["r_ohm", "c_uf", "l_uh"], "default": "c_uf"},
                        "values": {"type": "array", "items": {"type": "number"}},
                        "r_ohm": {"type": "number", "default": 12.0},
                        "c_uf": {"type": "number", "default": 4.7},
                        "l_uh": {"type": "number", "default": 10.0},
                    },
                },
            },
            {
                "name": "eda_external_bridge",
                "description": "双向桥接外部嘉立创 EDA 专业版 (.eext WebSocket) 与 Altium Designer (X2.exe RunScript)，执行选型 BOM 推入、实时网表回传、DRC 或阻抗规则脚本同步。",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "target": {"type": "string", "enum": ["status", "jlceda", "altium"], "default": "status"},
                        "action": {"type": "string", "enum": ["status", "push_bom", "get_netlist", "run_drc", "apply_stackup_rules", "highlight_nets"], "default": "push_bom"},
                        "execute_live": {"type": "boolean", "default": False},
                    },
                },
            },
        ]

    def call_tool(self, name: str, args: dict[str, Any] | None = None, source: str = "internal") -> dict[str, Any]:
        params = args or {}
        t0 = time.perf_counter()
        res: dict[str, Any]
        try:
            res = self._dispatch_tool(name, params)
        except Exception as exc:
            res = {"ok": False, "error": str(exc)}
        duration_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        summary = summarize_tool_output(name, res)
        self.tool_call_log.append({
            "ts": time.time(),
            "source": source,
            "tool": name,
            "args": params,
            "ok": bool(res.get("ok", True)),
            "duration_ms": duration_ms,
            "summary": summary,
        })
        return res

    def _dispatch_tool(self, name: str, params: dict[str, Any]) -> dict[str, Any]:
        if name == "telemetry_capture_waveform":
            samples = self.serial_hub.capture_window(
                duration_ms=int(params.get("duration_ms", 1200)),
                stimulus_cmd=params.get("stimulus_cmd"),
                trigger_channel=params.get("trigger_channel"),
                trigger_threshold=params.get("trigger_threshold"),
                pre_trigger_ms=int(params.get("pre_trigger_ms", 150)),
            )
            res = self.analyzer.analyze_and_save(
                samples,
                channel_names=self.serial_hub.channel_names,
                sample_rate_hz=self.serial_hub.sample_rate_hz,
            )
            if res.get("ok"):
                self.last_capture = res
            return res

        if name == "telemetry_query_serial_logs":
            logs = self.serial_hub.query_logs(
                limit=int(params.get("limit", 50)),
                pattern=params.get("pattern"),
                level=params.get("level"),
            )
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
            if params.get("path"):
                return self.ide.read_file(str(params["path"]))
            return {"ok": True, "hits": self.ide.search(str(params.get("query", "")))}

        if name == "ide_propose_code_patch":
            return self.ide.stage_patch(
                rel_path=str(params["path"]),
                proposed_content=str(params["proposed_content"]),
                title=str(params.get("title", "AI Code Patch")),
                summary=str(params.get("summary", "")),
            )

        if name == "mcu_build_or_decode_fault":
            if params.get("action") == "build":
                res = self.mcu.run_build(str(self.ide.workspace_root))
                self.ide.diagnostics = res.get("diagnostics", [])
                return res
            dec = self.mcu.decode_hardfault(
                pc=str(params.get("pc", "0x08001234")),
                lr=str(params.get("lr", "0x08001180")),
                cfsr=str(params.get("cfsr", "0x00008200")),
                hfsr=str(params.get("hfsr", "0x40000000")),
                bfar=str(params.get("bfar", "0x00000004")),
            )
            loc = dec.get("source_location")
            if loc:
                self.ide.hardfault_marker = {"file": loc["file"], "line": loc["line"], "message": dec["summary"]}
            return dec

        if name == "sim_run_spice_or_stackup":
            if params.get("mode") == "stackup":
                res = calc_jlc_stackup_impedance(
                    stackup_id=str(params.get("stackup_id", "JLC04161H-7628")),
                    width_mm=float(params.get("width_mm", 0.35)),
                    gap_mm=float(params.get("gap_mm", 0.20)),
                )
            else:
                res = run_spice_transient(
                    circuit=str(params.get("circuit", "rc_step")),
                    r_ohm=float(params.get("r_ohm", 1000.0)),
                    c_uf=float(params.get("c_uf", 1.0)),
                    l_uh=float(params.get("l_uh", 10.0)),
                )
            self.last_sim_result = res
            return res

        if name == "eda_audit_ioc_netlist":
            root = Path(self.ide.workspace_root)
            ioc_files = list(root.rglob("*.ioc"))
            net_files = list(root.rglob("*.net"))
            if not ioc_files or not net_files:
                return {"ok": False, "error": "当前工程未同时包含 .ioc 和 .net 文件"}
            ioc_txt = ioc_files[0].read_text(encoding="utf-8", errors="ignore")
            net_txt = net_files[0].read_text(encoding="utf-8", errors="ignore")
            res = audit_ioc_vs_netlist(ioc_txt, net_txt)
            res["ioc_file"] = ioc_files[0].name
            res["net_file"] = net_files[0].name
            self.last_eda_audit = res
            return res

        if name == "arch_decompose_and_select_bom":
            cons: dict[str, Any] = {}
            if params.get("voltage"):
                cons["voltage"] = params["voltage"]
            if params.get("layers"):
                cons["layers"] = params["layers"]
            if params.get("interfaces"):
                cons["interfaces"] = params["interfaces"]
            return self.advisor.decompose_requirement(str(params.get("requirement", "")), cons)

        if name == "arch_commit_hardware_spec":
            spec = params.get("spec")
            if not isinstance(spec, dict) or not spec.get("bom_slots"):
                spec = self.advisor.active_spec or self.advisor.decompose_requirement(str(params.get("requirement", "")))
            return self.advisor.commit_hardware_spec(self.ide, spec, params.get("selected_overrides"))

        if name == "mcu_live_watch":
            return self.mcu.live_watch(
                action=str(params.get("action", "sample")),
                variables=params.get("variables"),
                var_name=params.get("var_name"),
                value=params.get("value"),
                samples_count=int(params.get("samples_count", 8)),
                interval_ms=int(params.get("interval_ms", 25)),
            )

        if name == "mcu_inspect_svd":
            return self.mcu.inspect_svd(
                peripheral=str(params.get("peripheral", "SCB")),
                register=params.get("register"),
                hex_value=params.get("hex_value"),
            )

        if name == "sim_run_spice_sweep":
            res = run_spice_sweep(
                circuit=str(params.get("circuit", "buck_lc")),
                sweep_param=str(params.get("sweep_param", "c_uf")),
                values=params.get("values"),
                r_ohm=float(params.get("r_ohm", 12.0)),
                c_uf=float(params.get("c_uf", 4.7)),
                l_uh=float(params.get("l_uh", 10.0)),
            )
            self.last_sim_result = res
            return res

        if name == "eda_external_bridge":
            if not self.eda_bridge:
                return {"ok": False, "error": "EDA bridge manager 未初始化"}
            tgt = str(params.get("target", "status")).lower()
            act = str(params.get("action", "push_bom"))
            if tgt == "jlceda":
                return self.eda_bridge.call_jlceda(action=act, params=params.get("params"))
            if tgt == "altium":
                return self.eda_bridge.call_altium(action=act, params=params.get("params"), execute_live=bool(params.get("execute_live", False)))
            return self.eda_bridge.status()

        return {"ok": False, "error": f"Unknown tool: {name}"}
