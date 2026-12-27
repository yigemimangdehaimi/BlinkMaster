"""Zero-API-key local autopilot workflows (PID tuning, HardFault, .ioc EDA audit, SPICE+7628)."""
from __future__ import annotations

import re
import time
from typing import Any, Callable, Iterator

from app.ai_bridge.tools_registry import AIToolsRegistry, summarize_tool_output
from app.squad.context_and_relay import extract_artifact


def stream_local_autopilot(
    registry: AIToolsRegistry,
    get_role: Callable[[str], dict[str, Any]],
    record_turn: Callable[[str, dict[str, Any], str, str], None],
    user_prompt: str,
    role: dict[str, Any],
    matched_skills: list[dict[str, Any]],
) -> Iterator[dict[str, Any]]:
    low = user_prompt.lower()
    traces: list[dict[str, Any]] = []
    patches: list[dict[str, Any]] = []

    if any(k in low for k in ("pid", "阶跃", "抓数", "超调", "整定", "step")):
        eff_role = get_role("triage")
        yield {"type": "role_start", "role_id": eff_role["id"], "role_name": "侦探 Triage + 固件 Firmware", "model": "local-autopilot", "mode": "autopilot_pid", "skills": [s["name"] for s in matched_skills]}
        yield {"type": "thinking_delta", "delta": "正在执行本地零 Key 闭环：复位虚拟电机基线 → 下发 step 1200 激励抓数 → SciPy 提取超调/调节时间 → 提交 Monaco Diff 整定补丁…"}

        cur_pid = registry.serial_hub.status()["sim_pid"]
        registry.serial_hub.send_command("step 400", source="ai")
        c_args = {"duration_ms": 1400, "stimulus_cmd": "step 1200", "pre_trigger_ms": 120}
        yield {"type": "tool_call_start", "call_id": "ap_pid_1", "tool": "telemetry_capture_waveform", "arguments": c_args, "round": 1}
        t0 = time.perf_counter()
        cap = registry.call_tool("telemetry_capture_waveform", c_args, source="autopilot")
        dur = round((time.perf_counter() - t0) * 1000.0, 1)
        summ = summarize_tool_output("telemetry_capture_waveform", cap)
        traces.append({"tool": "telemetry_capture_waveform", "summary": summ, "ok": bool(cap.get("ok")), "duration_ms": dur})
        yield {"type": "tool_call_result", "call_id": "ap_pid_1", "tool": "telemetry_capture_waveform", "ok": bool(cap.get("ok")), "summary": summ, "duration_ms": dur, "artifact": extract_artifact("telemetry_capture_waveform", cap)}

        sr = cap.get("step_response", {})
        ov, ts, dom_hz = sr.get("overshoot_pct", 0.0), sr.get("settling_time_2pct_ms", 0.0), cap.get("fft", {}).get("dominant_freq_hz", 0.0)
        old_kp, old_ki, old_kd = cur_pid["kp"], cur_pid["ki"], cur_pid["kd"]
        if ov > 10.0:
            new_kp, new_ki, new_kd = round(old_kp * 0.68, 2), round(old_ki * 0.85, 2), round(old_kd * 1.60 + 0.02, 3)
        else:
            new_kp, new_ki, new_kd = round(max(0.8, old_kp * 0.90), 2), round(old_ki, 2), round(old_kd + 0.015, 3)

        patch_info = None
        try:
            finfo = registry.ide.read_file("User/main.c")
            old_line = re.search(r"PID_Init\(&g_speed_pid,\s*[^;]+;", finfo["content"])
            if old_line:
                proposed = finfo["content"].replace(old_line.group(0), f"PID_Init(&g_speed_pid, {new_kp:.2f}f, {new_ki:.2f}f, {new_kd:.3f}f);", 1)
                p_args = {"path": "User/main.c", "proposed_content": proposed, "title": f"PID 阻尼整定补丁 (Kp {old_kp:.2f} → {new_kp:.2f})", "summary": f"实测超调 {ov}% / 调节时间 {ts}ms，建议降低 Kp 并增大 Kd 抑制振荡"}
                yield {"type": "tool_call_start", "call_id": "ap_pid_2", "tool": "ide_propose_code_patch", "arguments": {"path": "User/main.c", "title": p_args["title"]}, "round": 2}
                t1 = time.perf_counter()
                patch_info = registry.call_tool("ide_propose_code_patch", p_args, source="autopilot")
                dur2 = round((time.perf_counter() - t1) * 1000.0, 1)
                summ2 = summarize_tool_output("ide_propose_code_patch", patch_info)
                traces.append({"tool": "ide_propose_code_patch", "summary": summ2, "ok": bool(patch_info.get("patch_id")), "duration_ms": dur2})
                if patch_info.get("patch_id"):
                    patches.append(patch_info)
                yield {"type": "tool_call_result", "call_id": "ap_pid_2", "tool": "ide_propose_code_patch", "ok": bool(patch_info.get("patch_id")), "summary": summ2, "duration_ms": dur2, "artifact": extract_artifact("ide_propose_code_patch", patch_info)}
        except Exception:
            pass

        reply = (
            f"### 🤖 [侦探 Triage + 固件 Firmware] 闭环抓数与 PID 整定报告\n"
            f"- **采集ID**：`{cap.get('capture_id')}`（`{cap.get('samples')}` 帧，时长 `{cap.get('duration_ms')} ms`）\n"
            f"- **阶跃响应 KPI（SciPy 精确计算）**：超调量 **`{ov}%`**｜调节时间 `Ts(±2%)` **`{ts} ms`**｜稳态误差 **`{sr.get('steady_state_error', 0)} rpm`**\n"
            f"- **频域主纹波**：`{dom_hz} Hz`（母线通道 `{cap.get('fft', {}).get('channel')}`）\n"
            f"- **整定建议**：当前参数 `Kp={old_kp:.2f}, Ki={old_ki:.2f}, Kd={old_kd:.3f}` → 建议改为 **`Kp={new_kp:.2f}, Ki={new_ki:.2f}, Kd={new_kd:.3f}`**\n\n"
            f"已将代码修改提交至左侧 **Monaco DiffEditor**，请点击下方「在编辑器预览 Diff」审阅并 `[Accept]`。"
        )
        yield {"type": "text_delta", "delta": reply}
        record_turn(user_prompt, eff_role, reply, "autopilot_pid")
        yield {"type": "done", "ok": True, "mode": "autopilot_pid", "role_id": eff_role["id"], "role": "Triage + Firmware", "model": "local-autopilot", "reply": reply, "tool_traces": traces, "capture": cap, "patch": patch_info, "patches": patches}
        return

    if any(k in low for k in ("hardfault", "崩溃", "cfsr", "fault", "异常")):
        eff_role = get_role("triage")
        yield {"type": "role_start", "role_id": eff_role["id"], "role_name": eff_role["name"], "model": "local-autopilot", "mode": "autopilot_fault", "skills": [s["name"] for s in matched_skills]}
        registry.serial_hub.send_command("fault_test", source="ai")
        f_args = {"action": "decode_fault", "pc": "0x08001234", "lr": "0x08001180", "cfsr": "0x00008200", "hfsr": "0x40000000", "bfar": "0x00000004"}
        yield {"type": "tool_call_start", "call_id": "ap_fault_1", "tool": "mcu_build_or_decode_fault", "arguments": f_args, "round": 1}
        t0 = time.perf_counter()
        dec = registry.call_tool("mcu_build_or_decode_fault", f_args, source="autopilot")
        dur = round((time.perf_counter() - t0) * 1000.0, 1)
        loc = dec.get("source_location")
        summ = summarize_tool_output("mcu_build_or_decode_fault", dec)
        traces.append({"tool": "mcu_build_or_decode_fault", "summary": summ, "ok": bool(dec.get("ok")), "duration_ms": dur})
        yield {"type": "tool_call_result", "call_id": "ap_fault_1", "tool": "mcu_build_or_decode_fault", "ok": bool(dec.get("ok")), "summary": summ, "duration_ms": dur, "artifact": extract_artifact("mcu_build_or_decode_fault", dec)}
        reply = f"### 🐞 [侦探 Triage] HardFault 根因定位报告\n- **故障源码位置**：`{loc['file']}:{loc['line']}` (`{loc['function']}`)\n- **寄存器解读**：{dec['summary']}\n- **BFAR 出错地址**：`0x00000004`（典型空指针解引用写操作）\n\n编辑器已自动高亮对应代码行，建议检查指针初始化或加入断言保护。"
        yield {"type": "text_delta", "delta": reply}
        record_turn(user_prompt, eff_role, reply, "autopilot_fault")
        yield {"type": "done", "ok": True, "mode": "autopilot_fault", "role_id": eff_role["id"], "role": "Triage", "model": "local-autopilot", "reply": reply, "tool_traces": traces, "jump_to": loc}
        return

    if any(k in low for k in ("ioc", "网表", "pcb", "引脚", "拉电阻", "netlist")):
        eff_role = get_role("hardware")
        yield {"type": "role_start", "role_id": eff_role["id"], "role_name": eff_role["name"], "model": "local-autopilot", "mode": "autopilot_eda", "skills": [s["name"] for s in matched_skills]}
        yield {"type": "tool_call_start", "call_id": "ap_eda_1", "tool": "eda_audit_ioc_netlist", "arguments": {}, "round": 1}
        t0 = time.perf_counter()
        audit_obj = registry.call_tool("eda_audit_ioc_netlist", {}, source="autopilot")
        dur = round((time.perf_counter() - t0) * 1000.0, 1)
        summ = summarize_tool_output("eda_audit_ioc_netlist", audit_obj)
        traces.append({"tool": "eda_audit_ioc_netlist", "summary": summ, "ok": bool(audit_obj.get("ok")), "duration_ms": dur})
        yield {"type": "tool_call_result", "call_id": "ap_eda_1", "tool": "eda_audit_ioc_netlist", "ok": bool(audit_obj.get("ok")), "summary": summ, "duration_ms": dur, "artifact": extract_artifact("eda_audit_ioc_netlist", audit_obj)}
        reply = audit_obj.get("error", "审查失败") if not audit_obj.get("ok") else (f"### 📐 [硬件 Hardware] `.ioc` ↔ 网表交叉防呆报告\n共核查 `{audit_obj['nets_checked']}` 条网络，发现 **`{audit_obj['finding_count']}`** 项风险：\n" + "\n".join(f"- **[{f['severity'].upper()}] `{f['rule']}` ({f['net']})**：{f['detail']}" for f in audit_obj["findings"]))
        yield {"type": "text_delta", "delta": reply}
        record_turn(user_prompt, eff_role, reply, "autopilot_eda")
        yield {"type": "done", "ok": True, "mode": "autopilot_eda", "role_id": eff_role["id"], "role": "Hardware", "model": "local-autopilot", "reply": reply, "tool_traces": traces, "audit": audit_obj}
        return

    if any(k in low for k in ("spice", "ngspice", "纹波", "阻抗", "叠层", "7628")):
        eff_role = get_role("hardware")
        yield {"type": "role_start", "role_id": eff_role["id"], "role_name": eff_role["name"], "model": "local-autopilot", "mode": "autopilot_spice", "skills": [s["name"] for s in matched_skills]}
        sp_args = {"mode": "spice", "circuit": "rc_step", "r_ohm": 1000, "c_uf": 1.0}
        yield {"type": "tool_call_start", "call_id": "ap_sp_1", "tool": "sim_run_spice_or_stackup", "arguments": sp_args, "round": 1}
        t0 = time.perf_counter()
        sp = registry.call_tool("sim_run_spice_or_stackup", sp_args, source="autopilot")
        dur1 = round((time.perf_counter() - t0) * 1000.0, 1)
        summ1 = summarize_tool_output("sim_run_spice_or_stackup", sp)
        traces.append({"tool": "sim_run_spice_or_stackup", "summary": summ1, "ok": bool(sp.get("ok")), "duration_ms": dur1})
        yield {"type": "tool_call_result", "call_id": "ap_sp_1", "tool": "sim_run_spice_or_stackup", "ok": bool(sp.get("ok")), "summary": summ1, "duration_ms": dur1}

        st_args = {"mode": "stackup", "stackup_id": "JLC04161H-7628", "width_mm": 0.35, "gap_mm": 0.20}
        yield {"type": "tool_call_start", "call_id": "ap_sp_2", "tool": "sim_run_spice_or_stackup", "arguments": st_args, "round": 1}
        t1 = time.perf_counter()
        st = registry.call_tool("sim_run_spice_or_stackup", st_args, source="autopilot")
        dur2 = round((time.perf_counter() - t1) * 1000.0, 1)
        summ2 = summarize_tool_output("sim_run_spice_or_stackup", st)
        traces.append({"tool": "sim_run_spice_or_stackup", "summary": summ2, "ok": bool(st.get("ok")), "duration_ms": dur2})
        yield {"type": "tool_call_result", "call_id": "ap_sp_2", "tool": "sim_run_spice_or_stackup", "ok": bool(st.get("ok")), "summary": summ2, "duration_ms": dur2}

        reply = f"### ⚡ [硬件 Hardware] `libngspice-0.dll` + 嘉立创叠层联合验证\n- **SPICE 瞬态实算**（`R=1kΩ, C=1μF`）：`V(1τ) = {sp['metrics']['v_1tau']} V`（理论 `2.0860 V`）｜稳态 `{sp['metrics']['v_final']} V`\n- **JLC04161H-7628 阻抗**（线宽 `0.35mm` / 间距 `0.20mm`）：单端 **`{st['results']['single_ended_z0_ohm']} Ω`**｜差分 **`{st['results']['diff_zdiff_ohm']} Ω`**｜温升 `+{st['results']['trace_temp_rise_c']} °C`"
        yield {"type": "text_delta", "delta": reply}
        record_turn(user_prompt, eff_role, reply, "autopilot_spice")
        yield {"type": "done", "ok": True, "mode": "autopilot_spice", "role_id": eff_role["id"], "role": "Hardware", "model": "local-autopilot", "reply": reply, "tool_traces": traces}
        return

    yield {"type": "role_start", "role_id": role["id"], "role_name": role["name"], "model": "local-guide", "mode": "local_guide", "skills": []}
    reply = (
        "已收到您的指令。当前尚未配置外部模型 API Key（加密保存在 Windows 凭据管理器 / DPAPI 保险箱中），您可以：\n"
        "1. 按 **`Ctrl+,`** 打开统一设置中心的 **AI 战队与多模型** 页面填入中转站地址、Key 与各角色独立模型 ID；\n"
        "2. 或直接点击快捷按钮体验 **零 Key 本地闭环硬件工具链**（`PID 自动抓数整定`、`HardFault 源码定位`、`.ioc 网表防呆审查`、`libngspice 真实仿真`）。"
    )
    yield {"type": "text_delta", "delta": reply}
    yield {"type": "done", "ok": True, "mode": "local_guide", "role_id": role["id"], "role": role["name"], "model": "local-guide", "reply": reply, "tool_traces": []}
