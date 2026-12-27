"""JSON schemas and human-readable output summarizers for all 16 BlinkMaster AI/MCP tools."""
from __future__ import annotations

from typing import Any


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
    if name == "lcsc_search_components":
        return f"立创搜索命中 {res.get('count', 0)}/{res.get('total', 0)} 款 ({'实时在线' if res.get('online') else '离线缓存'})"
    return "执行完成"


TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {"name": "telemetry_capture_waveform", "description": "自动抓取串口/VOFA+ 多通道波形（支持定长采样、条件单次触发含触发前环形缓冲、以及先发激励指令再录波），并自动执行 NumPy/SciPy 时频域与阶跃响应量化分析。", "inputSchema": {"type": "object", "properties": {"duration_ms": {"type": "integer", "default": 1200, "description": "录波时长 (ms)"}, "stimulus_cmd": {"type": "string", "description": "可选：抓数前自动下发的激励指令，例如 step 1400"}, "trigger_channel": {"type": "integer", "description": "可选：条件触发通道索引"}, "trigger_threshold": {"type": "number", "description": "可选：条件触发阈值"}, "pre_trigger_ms": {"type": "integer", "default": 150, "description": "触发前环形缓冲保留时长 (ms)"}}}},
    {"name": "telemetry_query_serial_logs", "description": "检索毫秒级 .jsonl 串口黑匣子日志，支持按正则或级别筛选异常与 HardFault 栈帧。", "inputSchema": {"type": "object", "properties": {"limit": {"type": "integer", "default": 50}, "pattern": {"type": "string"}, "level": {"type": "string"}}}},
    {"name": "telemetry_analyze_last", "description": "对最近一次采集缓存执行二次量化统计摘要返回。", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "ide_get_project_snapshot", "description": "获取当前工程快照：MCU型号、Keil/CubeIDE 目标名、当前打开文件、报错诊断与待审批 Diff 列表。", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "ide_read_or_search_code", "description": "读取工程源码（自动识别 GBK/UTF-8 防乱码并附带 tree-sitter C/C++ 符号大纲）或在工作区搜索关键字。", "inputSchema": {"type": "object", "properties": {"path": {"type": "string", "description": "相对工程根目录的文件路径"}, "query": {"type": "string", "description": "跨文件搜索关键词"}}}},
    {"name": "ide_propose_code_patch", "description": "提交结构化代码修改补丁到 Monaco DiffEditor，供工程师红绿对比审批（不直接覆盖源文件）。", "inputSchema": {"type": "object", "properties": {"path": {"type": "string"}, "proposed_content": {"type": "string"}, "title": {"type": "string"}, "summary": {"type": "string"}}, "required": ["path", "proposed_content", "title"]}},
    {"name": "mcu_build_or_decode_fault", "description": "执行工程编译语法检查，或解码 Cortex-M HardFault 寄存器 (PC/LR/CFSR/HFSR/BFAR) 并定位源码行号。", "inputSchema": {"type": "object", "properties": {"action": {"type": "string", "enum": ["build", "decode_fault"], "default": "decode_fault"}, "pc": {"type": "string", "default": "0x08001234"}, "lr": {"type": "string", "default": "0x08001180"}, "cfsr": {"type": "string", "default": "0x00008200"}, "hfsr": {"type": "string", "default": "0x40000000"}, "bfar": {"type": "string", "default": "0x00000004"}}}},
    {"name": "sim_run_spice_or_stackup", "description": "调用内存级 libngspice-0.dll 跑电路瞬态仿真，或计算嘉立创 4层/2层叠层单端/差分阻抗与走线温升。", "inputSchema": {"type": "object", "properties": {"mode": {"type": "string", "enum": ["spice", "stackup"], "default": "spice"}, "circuit": {"type": "string", "default": "rc_step"}, "r_ohm": {"type": "number", "default": 1000.0}, "c_uf": {"type": "number", "default": 1.0}, "l_uh": {"type": "number", "default": 10.0}, "stackup_id": {"type": "string", "default": "JLC04161H-7628"}, "width_mm": {"type": "number", "default": 0.35}, "gap_mm": {"type": "number", "default": 0.20}}}},
    {"name": "eda_audit_ioc_netlist", "description": "交叉审查 STM32CubeMX (.ioc) 与原理图网表，自动检出 UART TX/RX 接反、I2C 漏上拉与 SWD 冲突，并生成 Altium DelphiScript。", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "arch_decompose_and_select_bom", "description": "需求拆解与立创商城元器件选型：根据自然语言需求生成电源树、嘉立创叠层推荐、无冲突 MCU 外设引脚预算及基础库优先的真实 C 编号 BOM。", "inputSchema": {"type": "object", "properties": {"requirement": {"type": "string", "description": "一句话硬件/系统需求描述"}, "voltage": {"type": "string", "description": "可选：5V/12V/24V/36V"}, "layers": {"type": "integer", "description": "可选：2 或 4"}, "interfaces": {"type": "array", "items": {"type": "string"}, "description": "可选：CAN/RS485/USB/I2C"}}, "required": ["requirement"]}},
    {"name": "arch_commit_hardware_spec", "description": "确认选型并写入 Hardware/hardware_spec.json、嘉立创 SMT BOM (Hardware/BOM_JLCPCB_SMT.csv)，同时向 Monaco DiffEditor 提交 User/board_pinmux.h 补丁。", "inputSchema": {"type": "object", "properties": {"spec": {"type": "object", "description": "可选：arch_decompose_and_select_bom 返回的规格对象"}, "requirement": {"type": "string", "description": "可选：未传 spec 时按该需求即时拆解并落盘"}, "selected_overrides": {"type": "object", "description": "可选：{slot_id: lcsc_code} 备选料覆盖"}}}},
    {"name": "mcu_live_watch", "description": "无停机 Live Watch 内存变量监控与在线调参（基于 pyOCD CoreSight AHB-AP，无探针时回退 SIM-STM32-FOC 虚拟目标）。", "inputSchema": {"type": "object", "properties": {"action": {"type": "string", "enum": ["list_symbols", "sample", "write"], "default": "sample"}, "variables": {"type": "array", "items": {"type": "string"}}, "var_name": {"type": "string"}, "value": {"type": "number"}, "samples_count": {"type": "integer", "default": 8}, "interval_ms": {"type": "integer", "default": 25}}}},
    {"name": "mcu_inspect_svd", "description": "使用 CMSIS-SVD 将 MCU 外设寄存器十六进制值解码为可读的中文位域清单（支持 SCB/TIM1/USART1/ADC1/CAN1/I2C1 及本地 STM32F407.svd）。", "inputSchema": {"type": "object", "properties": {"peripheral": {"type": "string", "default": "SCB"}, "register": {"type": "string"}, "hex_value": {"type": "string", "default": "0x00008200"}}}},
    {"name": "sim_run_spice_sweep", "description": "批量调用 libngspice-0.dll 执行阻容/电感参数扫描（Sweep），自动选出超调与纹波最优值并输出暗黑多曲线对比图。", "inputSchema": {"type": "object", "properties": {"circuit": {"type": "string", "enum": ["rc_step", "buck_lc"], "default": "buck_lc"}, "sweep_param": {"type": "string", "enum": ["r_ohm", "c_uf", "l_uh"], "default": "c_uf"}, "values": {"type": "array", "items": {"type": "number"}}, "r_ohm": {"type": "number", "default": 12.0}, "c_uf": {"type": "number", "default": 4.7}, "l_uh": {"type": "number", "default": 10.0}}}},
    {"name": "eda_external_bridge", "description": "双向桥接外部嘉立创 EDA 专业版 (.eext WebSocket) 与 Altium Designer (X2.exe RunScript)，执行选型 BOM 推入、实时网表回传、DRC 或阻抗规则脚本同步。", "inputSchema": {"type": "object", "properties": {"target": {"type": "string", "enum": ["status", "jlceda", "altium"], "default": "status"}, "action": {"type": "string", "enum": ["status", "push_bom", "get_netlist", "run_drc", "apply_stackup_rules", "highlight_nets"], "default": "push_bom"}, "execute_live": {"type": "boolean", "default": False}}}},
    {"name": "lcsc_search_components", "description": "实时调用立创商城 (szlcsc.com) 与嘉立创 SMT 元器件库搜索与多维筛选接口，支持按关键词/型号/中文参数、基础库/扩展库、封装、品牌、现货库存门槛与价格排序检索 50万+ 真实 C 编号器件、人民币阶梯价、实时库存与数据手册。", "inputSchema": {"type": "object", "properties": {"query": {"type": "string", "description": "型号、C编号或中文参数关键词，例如 STM32G431 / 降压 36V 3A / SHT30"}, "library_type": {"type": "string", "enum": ["all", "basic", "preferred", "extended"], "default": "all"}, "package": {"type": "string", "description": "可选：封装筛选，如 0402 / SOT-23-5 / LQFP-48"}, "brand": {"type": "string", "description": "可选：品牌筛选"}, "in_stock_only": {"type": "boolean", "default": True}, "min_stock": {"type": "integer", "default": 0}, "sort_by": {"type": "string", "enum": ["relevance", "stock_desc", "price_asc", "price_desc"], "default": "relevance"}, "page_size": {"type": "integer", "default": 20}, "source": {"type": "string", "enum": ["auto", "lceda_cn", "jlcpcb_smt", "jlceda_bridge"], "default": "auto"}}, "required": ["query"]}},
]
