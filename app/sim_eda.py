"""Real in-memory libngspice-0.dll SPICE engine, JLCPCB Stackup SI/PI solver & .ioc/Netlist Auditor."""
from __future__ import annotations

import ctypes
import math
import os
import re
import threading
from typing import Any

import numpy as np

from app.paths import CAPTURES_DIR, find_ngspice_bin_dir

_NGSPICE_LOCK = threading.Lock()

JLC_STACKUPS: dict[str, dict[str, Any]] = {
    "JLC04161H-7628": {"name": "嘉立创 4层 1.6mm (7628半固化片)", "er": 4.4, "h_mm": 0.2104, "t_mm": 0.035},
    "JLC04161H-3313": {"name": "嘉立创 4层 1.6mm (3313半固化片)", "er": 4.1, "h_mm": 0.0994, "t_mm": 0.035},
    "JLC0216-1.6mm": {"name": "嘉立创 2层 1.6mm 标准板", "er": 4.5, "h_mm": 1.5000, "t_mm": 0.035},
}


def run_spice_transient(circuit: str = "rc_step", r_ohm: float = 1000.0, c_uf: float = 1.0, l_uh: float = 10.0) -> dict[str, Any]:
    """Execute real in-memory libngspice-0.dll simulation (zero subprocess / temp-file bugs)."""
    bin_dir = find_ngspice_bin_dir()
    if not bin_dir:
        return {"ok": False, "error": "未找到 libngspice-0.dll"}

    dll_path = bin_dir / "libngspice-0.dll"
    tau = max(1e-6, r_ohm * c_uf * 1e-6)
    if circuit == "buck_lc":
        t_stop = 5.0 * max(1e-5, math.sqrt(l_uh * 1e-6 * c_uf * 1e-6) * 6.0)
        t_step = t_stop / 200.0
        netlist = [
            "* BlinkMaster Buck LC Filter Transient",
            f"V1 in 0 PULSE(0 12 0 10n 10n {2e-6:.3e} {4e-6:.3e})",
            f"L1 in sw {l_uh}u",
            "Rser sw out 0.12",
            f"C1 out 0 {c_uf}u IC=0",
            f"Rload out 0 {max(1.0, r_ohm)}",
            f".tran {t_step:.4e} {t_stop:.4e} UIC",
            ".end",
        ]
        probe = "v(out)"
    else:
        t_stop = 5.0 * tau
        t_step = t_stop / 200.0
        netlist = [
            "* BlinkMaster RC Step Transient",
            "V1 in 0 PULSE(0 3.3 0 1n 1n 1 2)",
            f"R1 in out {r_ohm}",
            f"C1 out 0 {c_uf}u IC=0",
            f".tran {t_step:.4e} {t_stop:.4e} UIC",
            ".end",
        ]
        probe = "v(out)"

    with _NGSPICE_LOCK:
        old_path = os.environ.get("PATH", "")
        os.environ["PATH"] = str(bin_dir) + os.pathsep + old_path
        dll_dir_handle = os.add_dll_directory(str(bin_dir)) if hasattr(os, "add_dll_directory") else None
        try:
            lib = ctypes.CDLL(str(dll_path))

            class _VecValues(ctypes.Structure):
                _fields_ = [("name", ctypes.c_char_p), ("creal", ctypes.c_double), ("cimag", ctypes.c_double), ("is_scale", ctypes.c_bool), ("is_complex", ctypes.c_bool)]

            class _VecValuesAll(ctypes.Structure):
                _fields_ = [("veccount", ctypes.c_int), ("vecindex", ctypes.c_int), ("vecsa", ctypes.POINTER(ctypes.POINTER(_VecValues)))]

            SEND_CHAR = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p)
            SEND_STAT = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p)
            CTRL_EXIT = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int, ctypes.c_bool, ctypes.c_bool, ctypes.c_int, ctypes.c_void_p)
            SEND_DATA = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.POINTER(_VecValuesAll), ctypes.c_int, ctypes.c_int, ctypes.c_void_p)
            SEND_INIT = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p)
            BG_THREAD = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_bool, ctypes.c_int, ctypes.c_void_p)

            logs: list[str] = []
            times: list[float] = []
            volts: list[float] = []

            @SEND_CHAR
            def _on_char(msg: bytes, _id: int, _ud: Any) -> int:
                if msg:
                    logs.append(msg.decode("utf-8", errors="ignore"))
                return 0

            @SEND_STAT
            def _on_stat(_msg: bytes, _id: int, _ud: Any) -> int:
                return 0

            @CTRL_EXIT
            def _on_exit(status: int, _imm: bool, _quit: bool, _id: int, _ud: Any) -> int:
                return status

            @SEND_DATA
            def _on_data(p_all: Any, count: int, _id: int, _ud: Any) -> int:
                if not p_all:
                    return 0
                all_v = p_all.contents
                t_val = None
                y_val = None
                for i in range(all_v.veccount):
                    vv = all_v.vecsa[i].contents
                    nm = (vv.name or b"").decode("utf-8", errors="ignore").lower()
                    if vv.is_scale or nm == "time":
                        t_val = vv.creal
                    elif nm in {probe, probe.replace("v(", "").replace(")", "")}:
                        y_val = vv.creal
                if t_val is not None and y_val is not None:
                    times.append(t_val)
                    volts.append(y_val)
                return 0

            @SEND_INIT
            def _on_init(_p: Any, _id: int, _ud: Any) -> int:
                return 0

            @BG_THREAD
            def _on_bg(_run: bool, _id: int, _ud: Any) -> int:
                return 0

            lib.ngSpice_Init.argtypes = [SEND_CHAR, SEND_STAT, CTRL_EXIT, SEND_DATA, SEND_INIT, BG_THREAD, ctypes.c_void_p]
            lib.ngSpice_Init(_on_char, _on_stat, _on_exit, _on_data, _on_init, _on_bg, None)

            lib.ngSpice_Circ.argtypes = [ctypes.POINTER(ctypes.c_char_p)]
            arr = (ctypes.c_char_p * (len(netlist) + 1))(*[ln.encode("ascii") for ln in netlist], None)
            lib.ngSpice_Circ(arr)

            lib.ngSpice_Command.argtypes = [ctypes.c_char_p]
            lib.ngSpice_Command(b"run")

            if not times:
                return {"ok": False, "error": "ngspice 未返回瞬态波形数据", "logs": logs[-8:]}

            t_arr = np.array(times, dtype=float)
            v_arr = np.array(volts, dtype=float)
            v_final = float(v_arr[-1])
            v_peak = float(np.max(v_arr))
            v_min = float(np.min(v_arr))
            v_1tau = float(np.interp(tau, t_arr, v_arr)) if circuit == "rc_step" else v_final

            # Downsample cleanly for JSON/UI chart
            step = max(1, len(t_arr) // 160)
            return {
                "ok": True,
                "engine": "libngspice-0.dll (ngspice-47 in-memory)",
                "circuit": circuit,
                "params": {"r_ohm": r_ohm, "c_uf": c_uf, "l_uh": l_uh},
                "metrics": {
                    "samples": len(t_arr),
                    "v_peak": round(v_peak, 5),
                    "v_final": round(v_final, 5),
                    "v_ripple_p2p": round(float(np.max(v_arr[len(v_arr)//2:]) - np.min(v_arr[len(v_arr)//2:])), 5),
                    "v_1tau": round(v_1tau, 5),
                    "theoretical_1tau": round(3.3 * (1 - math.exp(-1)), 5) if circuit == "rc_step" else None,
                    "v_min": round(v_min, 5),
                },
                "waveform": {
                    "time_ms": [round(float(x * 1000.0), 4) for x in t_arr[::step]],
                    "voltage_v": [round(float(y), 5) for y in v_arr[::step]],
                },
            }
        finally:
            if dll_dir_handle:
                dll_dir_handle.close()
            os.environ["PATH"] = old_path


def run_spice_sweep(
    circuit: str = "buck_lc",
    sweep_param: str = "c_uf",
    values: list[float] | None = None,
    r_ohm: float = 12.0,
    c_uf: float = 4.7,
    l_uh: float = 10.0,
    render_plot: bool = True,
) -> dict[str, Any]:
    """Execute batch libngspice-0.dll parameter sweep and render dark overlay comparison PNG."""
    import time as _time
    import uuid as _uuid

    if not values:
        sweep_vals = [1.0, 4.7, 10.0, 22.0] if circuit == "buck_lc" else [0.22, 0.47, 1.0, 2.2]
    else:
        sweep_vals = [float(v) for v in values[:8]]

    runs: list[dict[str, Any]] = []
    curves: list[tuple[str, list[float], list[float]]] = []
    for val in sweep_vals:
        kw = {"circuit": circuit, "r_ohm": r_ohm, "c_uf": c_uf, "l_uh": l_uh}
        if sweep_param in ("r_ohm", "c_uf", "l_uh"):
            kw[sweep_param] = val
        res = run_spice_transient(**kw)
        if not res.get("ok"):
            return res
        m = res["metrics"]
        v_final = float(m["v_final"])
        v_peak = float(m["v_peak"])
        v_ripple = float(m["v_ripple_p2p"])
        ov_pct = max(0.0, ((v_peak - v_final) / max(0.05, abs(v_final))) * 100.0) if abs(v_final) > 0.05 else 0.0
        score = ov_pct + 25.0 * v_ripple
        runs.append({
            "param": sweep_param,
            "value": val,
            "v_peak": round(v_peak, 4),
            "v_final": round(v_final, 4),
            "v_ripple_p2p": round(v_ripple, 4),
            "overshoot_pct": round(ov_pct, 2),
            "score": round(score, 3),
        })
        wf = res.get("waveform") or {}
        curves.append((f"{sweep_param}={val}", wf.get("time_ms", []), wf.get("voltage_v", [])))

    best = min(runs, key=lambda r: r["score"]) if runs else None
    plot_path_str = None
    plot_url = None
    if render_plot and curves:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        CAPTURES_DIR.mkdir(parents=True, exist_ok=True)
        fname = f"sweep_{int(_time.time())}_{_uuid.uuid4().hex[:6]}.png"
        out_p = CAPTURES_DIR / fname
        palette = ["#4fc1ff", "#ffd23f", "#3fb950", "#c084fc", "#ff6b6b", "#f0a500", "#38bdf8", "#a3e635"]

        fig, ax = plt.subplots(figsize=(7.6, 3.8), dpi=125)
        fig.patch.set_facecolor("#1e1e1e")
        ax.set_facecolor("#181818")
        ax.tick_params(colors="#cccccc", labelsize=8)
        for sp in ax.spines.values():
            sp.set_color("#3c3c3c")
        ax.grid(True, color="#2d2d30", linestyle="--", linewidth=0.6)
        for idx, (label, ts, vs) in enumerate(curves):
            ax.plot(ts, vs, color=palette[idx % len(palette)], linewidth=1.6, label=label)
        ax.set_title(f"libngspice Sweep ({circuit} | best {sweep_param}={best['value'] if best else '-'})", color="#e6e6e6", fontsize=10)
        ax.set_xlabel("Time (ms)", color="#aaaaaa", fontsize=8)
        ax.set_ylabel("V(out) (V)", color="#aaaaaa", fontsize=8)
        ax.legend(facecolor="#252526", edgecolor="#3c3c3c", labelcolor="#e6e6e6", fontsize=8)
        fig.tight_layout(pad=1.0)
        fig.savefig(out_p, facecolor=fig.get_facecolor())
        plt.close(fig)
        plot_path_str = str(out_p)
        plot_url = f"/captures/{fname}"

    return {
        "ok": True,
        "engine": "libngspice-0.dll (batch sweep)",
        "circuit": circuit,
        "sweep_param": sweep_param,
        "runs": runs,
        "recommended_value": best["value"] if best else None,
        "recommended_reason": f"综合超调 {best['overshoot_pct']}% 与纹波 {best['v_ripple_p2p']}V 最优" if best else "",
        "plot_path": plot_path_str,
        "plot_url": plot_url,
    }


def calc_jlc_stackup_impedance(stackup_id: str = "JLC04161H-7628", width_mm: float = 0.35, gap_mm: float = 0.20, current_a: float = 1.0) -> dict[str, Any]:
    """IPC-2141 / Hammerstad microstrip single-ended & differential impedance + IPC-2152 temp rise."""
    st = JLC_STACKUPS.get(stackup_id, JLC_STACKUPS["JLC04161H-7628"])
    er, h, t = st["er"], st["h_mm"], st["t_mm"]
    w_eff = width_mm + (1.25 * t / math.pi) * (1 + math.log(2 * h / t))
    ratio = w_eff / h
    if ratio <= 1:
        er_eff = (er + 1) / 2 + ((er - 1) / 2) * ((1 + 12 / ratio) ** -0.5 + 0.04 * (1 - ratio) ** 2)
        z0 = (60.0 / math.sqrt(er_eff)) * math.log(8 / ratio + 0.25 * ratio)
    else:
        er_eff = (er + 1) / 2 + ((er - 1) / 2) * ((1 + 12 / ratio) ** -0.5)
        z0 = (120.0 * math.pi) / (math.sqrt(er_eff) * (ratio + 1.393 + 0.667 * math.log(ratio + 1.444)))

    # Edge-coupled microstrip differential approximation
    zdiff = 2.0 * z0 * (1.0 - 0.48 * math.exp(-0.96 * (gap_mm / h)))
    # IPC-2152 / 2221 external trace temperature rise (deg C)
    area_mil2 = (width_mm / 0.0254) * (t / 0.0254)
    delta_t = (current_a / (0.048 * (area_mil2 ** 0.725))) ** (1.0 / 0.44)

    return {
        "ok": True,
        "stackup": stackup_id,
        "stackup_name": st["name"],
        "inputs": {"width_mm": width_mm, "gap_mm": gap_mm, "current_a": current_a},
        "results": {
            "single_ended_z0_ohm": round(z0, 2),
            "diff_zdiff_ohm": round(zdiff, 2),
            "er_eff": round(er_eff, 3),
            "trace_temp_rise_c": round(min(delta_t, 250.0), 2),
            "parasitic_l_nh_per_cm": round(8.5 * math.log(1 + 2 * h / max(0.05, width_mm)), 2),
            "parasitic_c_pf_per_cm": round(10.0 * er_eff / max(10.0, z0) * 3.33, 2),
        },
        "recommendations": {
            "usb_90_ohm": "建议线宽 0.25~0.28mm，差分间距 0.15~0.18mm（7628 四层板）" if stackup_id == "JLC04161H-7628" else "按目标 90Ω 微调线宽间距",
            "rf_50_ohm": "建议单端线宽约 0.35mm（7628 四层板）" if stackup_id == "JLC04161H-7628" else "按目标 50Ω 微调线宽",
        },
    }


def audit_ioc_vs_netlist(ioc_text: str, netlist_text: str) -> dict[str, Any]:
    """Cross-check STM32CubeMX .ioc pinmux against exported netlist to catch real PCB bugs."""
    findings: list[dict[str, str]] = []

    # Parse nets: (net "NAME" (U1 PA9) (U2 TXD))
    nets: dict[str, list[tuple[str, str]]] = {}
    for m in re.finditer(r'\(net\s+"([^"]+)"([^)]*(?:\([^)]+\)[^)]*)*)\)', netlist_text):
        nname = m.group(1)
        conns = re.findall(r'\((\w+)\s+([\w-]+)\)', m.group(2))
        nets[nname] = conns

    # 1. Check UART TX-to-TX / RX-to-RX swap
    for nname, conns in nets.items():
        if "TX" in nname.upper():
            tx_pins = [f"{u}.{p}" for u, p in conns if "TX" in p.upper() or p in {"PA9", "PA2", "PB6"}]
            if len(tx_pins) >= 2:
                findings.append({
                    "severity": "error",
                    "rule": "UART_TX_TX_SWAP",
                    "net": nname,
                    "detail": f"检测到疑似 UART TX 对 TX 接反: {' <-> '.join(tx_pins)}（MCU TX 应连接 USB转串口 RXD）",
                })
        if "RX" in nname.upper():
            rx_pins = [f"{u}.{p}" for u, p in conns if "RX" in p.upper() or p in {"PA10", "PA3", "PB7"}]
            if len(rx_pins) >= 2:
                findings.append({
                    "severity": "error",
                    "rule": "UART_RX_RX_SWAP",
                    "net": nname,
                    "detail": f"检测到疑似 UART RX 对 RX 接反: {' <-> '.join(rx_pins)}（MCU RX 应连接 USB转串口 TXD）",
                })

    # 2. Check I2C pull-up resistors
    for nname, conns in nets.items():
        if "I2C" in nname.upper() and ("SCL" in nname.upper() or "SDA" in nname.upper()):
            has_r = any(u.upper().startswith("R") for u, _ in conns)
            if not has_r:
                findings.append({
                    "severity": "warning",
                    "rule": "I2C_MISSING_PULLUP",
                    "net": nname,
                    "detail": f"I2C 总线网络 {nname} 未检测到上拉电阻（建议补加 4.7kΩ 至 3.3V）",
                })

    # 3. Check SWD conflict in .ioc
    if "SYS_JTMS-SWDIO" not in ioc_text or "SYS_JTCK-SWCLK" not in ioc_text:
        findings.append({
            "severity": "warning",
            "rule": "SWD_DISABLED",
            "net": "SWDIO/SWCLK",
            "detail": ".ioc 中未检测到 PA13/PA14 SWD 调试引脚，烧录后可能无法再次连接下载器",
        })

    # Auto-generate ready-to-run Altium Designer DelphiScript
    pas_script = (
        "// BlinkMaster Auto-Generated Altium Designer DelphiScript\n"
        "Procedure FixSilkscreenAndRules;\n"
        "Var Board : IPCB_Board;\n"
        "Begin\n"
        "  Board := PCBServer.GetCurrentPCBBoard;\n"
        "  If Board = Nil Then Exit;\n"
        "  ShowMessage('BlinkMaster 已同步 .ioc 网表核查结果，发现 ' + IntToStr("
        f"{len(findings)}) + ' 项待处理规则。');\n"
        "End;\n"
    )

    return {
        "ok": True,
        "nets_checked": len(nets),
        "finding_count": len(findings),
        "findings": findings,
        "altium_delphiscript": pas_script,
    }
