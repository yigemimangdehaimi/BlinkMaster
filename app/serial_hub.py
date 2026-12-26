"""Universal Serial Port Hub, SIM-STM32-FOC virtual MCU, Pre-Trigger Ring Buffer & VOFA+ Unpacker."""
from __future__ import annotations

import json
import math
import random
import re
import socket
import struct
import threading
import time
from collections import deque
from contextlib import contextmanager
from typing import Any, Iterator

import serial
import serial.tools.list_ports

from app.paths import LOGS_DIR

JUSTFLOAT_TAIL = b"\x00\x00\x80\x7f"
SIM_PORT_NAME = "SIM-STM32-FOC"

C_TYPE_FMT = {
    "uint8_t": ("B", 1), "unsigned char": ("B", 1), "char": ("b", 1), "int8_t": ("b", 1),
    "uint16_t": ("H", 2), "int16_t": ("h", 2),
    "uint32_t": ("I", 4), "int32_t": ("i", 4),
    "float": ("f", 4), "double": ("d", 8),
}


def parse_c_struct_header(c_code: str) -> dict[str, Any]:
    """Parse a C packed typedef struct into a declarative binary unpacker schema."""
    m = re.search(r"typedef\s+struct(?:\s+__attribute__\(\(packed\)\))?\s*\{([^}]+)\}\s*(\w+)\s*;", c_code, re.S)
    if not m:
        return {"ok": False, "error": "未找到匹配的 typedef struct 定义"}
    body, name = m.group(1), m.group(2)
    fields = []
    fmt = "<"
    offset = 0
    for line in body.splitlines():
        line = re.sub(r"//.*", "", line).strip().rstrip(";")
        if not line:
            continue
        fm = re.match(r"([a-zA-Z0-9_\s]+?)\s+(\w+)$", line)
        if not fm:
            continue
        ctype = re.sub(r"\s+", " ", fm.group(1).strip())
        fname = fm.group(2)
        if ctype not in C_TYPE_FMT:
            continue
        fch, sz = C_TYPE_FMT[ctype]
        fmt += fch
        fields.append({"name": fname, "type": ctype, "offset": offset, "size": sz})
        offset += sz
    return {"ok": True, "struct_name": name, "struct_format": fmt, "byte_size": offset, "fields": fields}


class SerialHub:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.connected = False
        self.port: str = SIM_PORT_NAME
        self.baudrate: int = 921600
        self.protocol: str = "justfloat"  # justfloat | firewater | raw | binary_struct
        self.channel_names: list[str] = ["target_rpm", "actual_rpm", "iq_amp", "vbus_v"]
        self.sample_rate_hz: float = 200.0
        self.auto_experiment_allowed: bool = True
        self.emergency_stopped: bool = False
        self.max_target_rpm_limit: float = 3000.0
        self.udp_forward_addr: tuple[str, int] | None = None
        self._udp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

        self._ring: deque[dict[str, Any]] = deque(maxlen=15000)
        self._logs: deque[dict[str, Any]] = deque(maxlen=2500)
        self._ws_buffer: deque[dict[str, Any]] = deque(maxlen=2000)
        self._serial: serial.Serial | None = None
        self._stop_evt = threading.Event()
        self._thread: threading.Thread | None = None
        self._flash_paused = False
        self._raw_buf = bytearray()
        self._log_file = LOGS_DIR / "serial_blackbox.jsonl"

        # Virtual STM32-FOC motor speed PID physics state
        self._sim_kp = 2.20
        self._sim_ki = 0.45
        self._sim_kd = 0.03
        self._sim_target = 1000.0
        self._sim_speed = 995.0
        self._sim_vel = 0.0
        self._sim_noise = 3.2
        self._sim_t = 0.0
        self._sim_prev_err = 0.0
        self._sim_integral = 0.0

        # Auto-start built-in virtual MCU so waveforms flow immediately out-of-the-box
        self.connect(SIM_PORT_NAME, 921600, "justfloat")

    def list_ports(self) -> list[dict[str, Any]]:
        ports = [{
            "device": SIM_PORT_NAME,
            "description": "内置虚拟 STM32F407 FOC 电机遥测板 (JustFloat/FireWater)",
            "hwid": "BLINKMASTER:VIRTUAL:FOC",
            "virtual": True,
        }]
        try:
            for p in serial.tools.list_ports.comports():
                ports.append({
                    "device": p.device,
                    "description": p.description or "USB Serial Device",
                    "hwid": p.hwid or "",
                    "virtual": False,
                })
        except Exception:
            pass
        return ports

    def _emit_log(self, text: str, level: str = "info") -> None:
        entry = {"ts": time.time(), "level": level, "text": text, "port": self.port}
        with self._lock:
            self._logs.append(entry)
        try:
            with self._log_file.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except Exception:
            pass

    def _push_sample(self, values: list[float], ts: float | None = None) -> None:
        sample = {"ts": ts or time.time(), "ch": [float(v) for v in values]}
        with self._lock:
            self._ring.append(sample)
            self._ws_buffer.append(sample)
        if self.udp_forward_addr and self.protocol == "justfloat":
            try:
                pkt = struct.pack(f"<{len(values)}f", *values) + JUSTFLOAT_TAIL
                self._udp_sock.sendto(pkt, self.udp_forward_addr)
            except Exception:
                pass

    def connect(self, port: str, baudrate: int = 921600, protocol: str = "justfloat") -> dict[str, Any]:
        self.disconnect()
        self.port = port
        self.baudrate = int(baudrate)
        self.protocol = protocol
        self.emergency_stopped = False
        self._stop_evt.clear()
        self._raw_buf.clear()

        if port == SIM_PORT_NAME:
            self.connected = True
            self.sample_rate_hz = 200.0
            self._emit_log(f"[SIM] 已连接虚拟 STM32F407 FOC 遥测设备 ({protocol}, 200Hz)", "ok")
            self._thread = threading.Thread(target=self._sim_loop, daemon=True)
            self._thread.start()
            return self.status()

        ser = serial.Serial(port=port, baudrate=baudrate, timeout=0.05)
        self._serial = ser
        self.connected = True
        self._emit_log(f"[COM] 已连接串口 {port} @ {baudrate} ({protocol})", "ok")
        self._thread = threading.Thread(target=self._real_loop, daemon=True)
        self._thread.start()
        return self.status()

    def disconnect(self) -> dict[str, Any]:
        self._stop_evt.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self._thread = None
        if self._serial:
            try:
                self._serial.close()
            except Exception:
                pass
            self._serial = None
        self.connected = False
        return self.status()

    @contextmanager
    def flash_lock(self) -> Iterator[dict[str, Any]]:
        """IPC port release lock: cleanly drops COM handle for flashing and reconnects after."""
        prev = (self.connected, self.port, self.baudrate, self.protocol)
        self._flash_paused = True
        if prev[0] and prev[1] != SIM_PORT_NAME:
            self._emit_log(f"[IPC] 烧录让权：临时释放串口 {prev[1]}", "warn")
            self.disconnect()
        try:
            yield {"released": True, "port": prev[1]}
        finally:
            self._flash_paused = False
            if prev[0] and prev[1] != SIM_PORT_NAME:
                try:
                    self.connect(prev[1], prev[2], prev[3])
                    self._emit_log(f"[IPC] 烧录结束：已毫秒级重连串口 {prev[1]}", "ok")
                except Exception as exc:
                    self._emit_log(f"[IPC] 重连串口失败: {exc}", "error")

    def emergency_stop(self) -> dict[str, Any]:
        self.emergency_stopped = True
        self._sim_target = 0.0
        self._emit_log("[E-STOP] 已触发全局急停：阻断一切 AI 自动串口写入并将虚拟目标归零！", "error")
        return self.status()

    def reset_estop(self) -> dict[str, Any]:
        self.emergency_stopped = False
        self._emit_log("[E-STOP] 已解除急停锁定", "ok")
        return self.status()

    def send_command(self, cmd: str, source: str = "user") -> dict[str, Any]:
        if source == "ai" and (self.emergency_stopped or not self.auto_experiment_allowed):
            return {"ok": False, "error": "当前处于急停状态或未开启 AI 自动闭环实验授权"}
        clean = cmd.strip()
        if not clean:
            return {"ok": False, "error": "指令为空"}
        self._emit_log(f"[TX:{source}] {clean}", "tx")

        if self.port == SIM_PORT_NAME:
            return self._handle_sim_cmd(clean)

        if self._serial and self._serial.is_open:
            payload = (clean + "\r\n").encode("utf-8", errors="ignore")
            self._serial.write(payload)
            return {"ok": True, "sent": clean}
        return {"ok": False, "error": "串口未打开"}

    def _handle_sim_cmd(self, cmd: str) -> dict[str, Any]:
        parts = cmd.split()
        op = parts[0].lower()
        if op == "step" and len(parts) >= 2:
            val = float(parts[1])
            lim = max(100.0, float(self.max_target_rpm_limit or 3000.0))
            self._sim_target = max(-lim, min(lim, val))
            self._emit_log(f"[SIM] 阶跃激励已触发: target_rpm={self._sim_target:.1f}", "info")
            return {"ok": True, "target_rpm": self._sim_target}
        if op == "pid" and len(parts) >= 4:
            self._sim_kp = max(0.1, min(10.0, float(parts[1])))
            self._sim_ki = max(0.0, min(5.0, float(parts[2])))
            self._sim_kd = max(0.0, min(2.0, float(parts[3])))
            self._emit_log(
                f"[SIM] PID 参数已更新: Kp={self._sim_kp:.2f} Ki={self._sim_ki:.2f} Kd={self._sim_kd:.3f}",
                "ok",
            )
            return {"ok": True, "kp": self._sim_kp, "ki": self._sim_ki, "kd": self._sim_kd}
        if op == "noise" and len(parts) >= 2:
            self._sim_noise = max(0.0, min(50.0, float(parts[1])))
            return {"ok": True, "noise": self._sim_noise}
        if op == "fault_test":
            self._emit_log(
                "HARDFAULT DETECTED! PC=0x08001234 LR=0x08001180 SP=0x2001FF80 CFSR=0x00008200 HFSR=0x40000000 BFAR=0x00000004 (Control/pid_motor.c:49)",
                "error",
            )
            return {"ok": True, "fault_injected": True}
        if op == "reset":
            self._sim_speed = 0.0
            self._sim_vel = 0.0
            self._sim_integral = 0.0
            self._sim_prev_err = 0.0
            self._sim_target = 0.0
            return {"ok": True}
        return {"ok": True, "echo": cmd}

    def _sim_loop(self) -> None:
        dt = 1.0 / 200.0
        tick = 0
        while not self._stop_evt.is_set():
            t0 = time.perf_counter()
            self._sim_t += dt

            # Realistic 2nd-order motor + PID dynamics (default Kp=2.20 gives visible ~22% overshoot!)
            err = self._sim_target - self._sim_speed
            self._sim_integral = max(-2500.0, min(2500.0, self._sim_integral + err * dt))
            deriv = (err - self._sim_prev_err) / dt
            self._sim_prev_err = err

            # Control effort scaled for physically believable underdamped response
            u = (self._sim_kp * 0.08 * err) + (self._sim_ki * 0.16 * self._sim_integral) + (self._sim_kd * 0.25 * deriv)
            iq = max(-18.0, min(18.0, u * 0.12))

            # Motor mechanical inertia + viscous damping
            acc = u * 1.45 - 0.18 * self._sim_speed - 5.2 * self._sim_vel
            self._sim_vel += acc * dt
            self._sim_speed += self._sim_vel * dt

            noisy_rpm = self._sim_speed + random.gauss(0.0, self._sim_noise)
            # 24V DC bus with 20Hz mechanical beat + 60Hz ripple component
            vbus = 24.0 + 0.36 * math.sin(2 * math.pi * 24.0 * self._sim_t) + 0.14 * math.sin(2 * math.pi * 60.0 * self._sim_t) + random.gauss(0.0, 0.03)
            self._push_sample([self._sim_target, noisy_rpm, iq, vbus])

            tick += 1
            if tick % 400 == 0:
                self._emit_log(
                    f"[STAT] target={self._sim_target:.0f} rpm, actual={noisy_rpm:.1f} rpm, Iq={iq:.2f} A, Vbus={vbus:.2f} V",
                    "info",
                )

            elapsed = time.perf_counter() - t0
            sleep_s = max(0.001, dt - elapsed)
            time.sleep(sleep_s)

    def _real_loop(self) -> None:
        while not self._stop_evt.is_set() and self._serial:
            try:
                chunk = self._serial.read(512)
                if not chunk:
                    continue
                if self.protocol == "justfloat":
                    self._raw_buf.extend(chunk)
                    while True:
                        idx = self._raw_buf.find(JUSTFLOAT_TAIL)
                        if idx < 0:
                            if len(self._raw_buf) > 4096:
                                self._raw_buf.clear()
                            break
                        frame = bytes(self._raw_buf[:idx])
                        del self._raw_buf[: idx + 4]
                        if len(frame) >= 4 and len(frame) % 4 == 0:
                            cnt = len(frame) // 4
                            vals = list(struct.unpack(f"<{cnt}f", frame))
                            self._push_sample(vals)
                else:
                    text = chunk.decode("utf-8", errors="ignore")
                    for line in text.splitlines():
                        line = line.strip()
                        if not line:
                            continue
                        if self.protocol == "firewater":
                            nums = re.findall(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", line.split(":")[-1])
                            if nums:
                                self._push_sample([float(x) for x in nums[:8]])
                                continue
                        self._emit_log(line, "error" if "HARDFAULT" in line.upper() else "info")
            except Exception as exc:
                self._emit_log(f"[COM ERR] {exc}", "error")
                time.sleep(0.2)

    def drain_ws_samples(self, max_items: int = 120) -> list[dict[str, Any]]:
        out = []
        with self._lock:
            while self._ws_buffer and len(out) < max_items:
                out.append(self._ws_buffer.popleft())
        return out

    def get_recent_samples(self, count: int = 400) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self._ring)
        return items[-count:] if count > 0 else items

    def capture_window(
        self,
        duration_ms: int = 1200,
        stimulus_cmd: str | None = None,
        trigger_channel: int | None = None,
        trigger_threshold: float | None = None,
        pre_trigger_ms: int = 150,
        timeout_ms: int = 3000,
    ) -> list[dict[str, Any]]:
        """Capture deterministic time-series data with optional stimulus & pre-trigger ring buffer."""
        pre_count = max(1, int(pre_trigger_ms * self.sample_rate_hz / 1000.0))
        with self._lock:
            pre_buf = list(self._ring)[-pre_count:]

        if stimulus_cmd:
            res = self.send_command(stimulus_cmd, source="ai")
            if not res.get("ok"):
                raise RuntimeError(res.get("error", "发送激励指令失败"))

        start_ts = time.time()
        triggered_ts = start_ts if trigger_channel is None or trigger_threshold is None else None
        deadline = start_ts + max(timeout_ms, duration_ms + 500) / 1000.0

        while time.time() < deadline:
            if self.emergency_stopped:
                break
            if triggered_ts is None and trigger_channel is not None and trigger_threshold is not None:
                recent = self.get_recent_samples(5)
                for s in recent:
                    if s["ts"] >= start_ts and trigger_channel < len(s["ch"]) and s["ch"][trigger_channel] >= trigger_threshold:
                        triggered_ts = s["ts"]
                        break
            if triggered_ts is not None and (time.time() - triggered_ts) * 1000.0 >= duration_ms:
                break
            time.sleep(0.015)

        if triggered_ts is None:
            triggered_ts = start_ts
        win_start = triggered_ts - pre_trigger_ms / 1000.0
        win_end = triggered_ts + duration_ms / 1000.0
        with self._lock:
            captured = [s for s in self._ring if win_start <= s["ts"] <= win_end]
        if not captured:
            captured = pre_buf + self.get_recent_samples(50)
        return captured

    def query_logs(self, limit: int = 120, pattern: str | None = None, level: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            logs = list(self._logs)
        if level:
            logs = [x for x in logs if x["level"] == level]
        if pattern:
            rx = re.compile(pattern, re.I)
            logs = [x for x in logs if rx.search(x["text"])]
        return logs[-limit:]

    def status(self) -> dict[str, Any]:
        return {
            "connected": self.connected,
            "port": self.port,
            "baudrate": self.baudrate,
            "protocol": self.protocol,
            "sample_rate_hz": self.sample_rate_hz,
            "channel_names": self.channel_names,
            "ring_size": len(self._ring),
            "log_count": len(self._logs),
            "auto_experiment_allowed": self.auto_experiment_allowed,
            "emergency_stopped": self.emergency_stopped,
            "flash_paused": self._flash_paused,
            "sim_pid": {"kp": self._sim_kp, "ki": self._sim_ki, "kd": self._sim_kd, "target_rpm": self._sim_target},
        }
