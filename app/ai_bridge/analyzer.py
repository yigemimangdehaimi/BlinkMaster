"""Deterministic NumPy / SciPy / Matplotlib telemetry analyzer for BlinkMaster AI Bridge."""
from __future__ import annotations

import csv
import math
import time
import uuid
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.fft import rfft, rfftfreq
from scipy.signal import find_peaks

from app.paths import CAPTURES_DIR


class TelemetryAnalyzer:
    """Two-stage analyzer: converts raw high-rate samples into compact AI-ready KPIs + dark plots."""

    def analyze_and_save(
        self,
        samples: list[dict[str, Any]],
        channel_names: list[str] | None = None,
        target_channel: int = 0,
        measured_channel: int = 1,
        sample_rate_hz: float = 200.0,
        render_plot: bool = True,
    ) -> dict[str, Any]:
        if not samples or len(samples) < 6:
            return {"ok": False, "error": "采样点数不足，无法执行量化分析"}

        capture_id = f"cap_{int(time.time())}_{uuid.uuid4().hex[:6]}"
        n_ch = len(samples[0]["ch"])
        names = channel_names or [f"ch{i}" for i in range(n_ch)]
        while len(names) < n_ch:
            names.append(f"ch{len(names)}")

        t_raw = np.array([s["ts"] for s in samples], dtype=float)
        t_rel = t_raw - t_raw[0]
        dt_med = float(np.median(np.diff(t_raw))) if len(t_raw) > 1 else (1.0 / sample_rate_hz)
        fs = (1.0 / dt_med) if dt_med > 1e-6 else sample_rate_hz

        mat = np.array([s["ch"][:n_ch] for s in samples], dtype=float)

        # Save raw CSV for follow-up AI drill-down
        csv_path = CAPTURES_DIR / f"{capture_id}.csv"
        with csv_path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(["time_s", *names[:n_ch]])
            for i in range(len(t_rel)):
                writer.writerow([f"{t_rel[i]:.5f}", *[f"{mat[i, c]:.5f}" for c in range(n_ch)]])

        # Per-channel time-domain stats
        channel_stats: dict[str, dict[str, Any]] = {}
        for c in range(n_ch):
            y = mat[:, c]
            peaks, _ = find_peaks(np.abs(y - np.mean(y)), prominence=max(1e-3, 2.8 * float(np.std(y))))
            channel_stats[names[c]] = {
                "mean": round(float(np.mean(y)), 3),
                "std": round(float(np.std(y)), 3),
                "rms": round(float(np.sqrt(np.mean(y ** 2))), 3),
                "min": round(float(np.min(y)), 3),
                "max": round(float(np.max(y)), 3),
                "p2p": round(float(np.max(y) - np.min(y)), 3),
                "spike_count": int(len(peaks)),
            }

        # Step-response KPIs (PID loop tuning!)
        step_metrics: dict[str, Any] = {}
        if target_channel < n_ch and measured_channel < n_ch:
            ref = mat[:, target_channel]
            y = mat[:, measured_channel]
            final_ref = float(np.median(ref[-max(5, len(ref) // 10):]))
            init_y = float(np.median(y[:max(3, min(15, len(y) // 10))]))
            delta = final_ref - init_y
            steady_y = float(np.mean(y[-max(10, len(y) // 8):]))

            if abs(delta) > 1e-2:
                sgn = 1.0 if delta > 0 else -1.0
                norm = (y - init_y) / delta
                peak_idx = int(np.argmax(norm))
                overshoot_pct = max(0.0, (float(norm[peak_idx]) - 1.0) * 100.0)
                idx_10 = np.where(norm >= 0.1)[0]
                idx_90 = np.where(norm >= 0.9)[0]
                rise_ms = float((t_rel[idx_90[0]] - t_rel[idx_10[0]]) * 1000.0) if len(idx_10) and len(idx_90) and idx_90[0] >= idx_10[0] else None
                out_band = np.where(np.abs(norm - 1.0) > 0.02)[0]
                settle_ms = float(t_rel[out_band[-1]] * 1000.0) if len(out_band) else 0.0
                step_metrics = {
                    "target_final": round(final_ref, 2),
                    "measured_initial": round(init_y, 2),
                    "measured_steady": round(steady_y, 2),
                    "peak_value": round(float(y[peak_idx]), 2),
                    "overshoot_pct": round(overshoot_pct, 2),
                    "rise_time_ms": round(rise_ms, 1) if rise_ms is not None else None,
                    "peak_time_ms": round(float(t_rel[peak_idx] * 1000.0), 1),
                    "settling_time_2pct_ms": round(settle_ms, 1),
                    "steady_state_error": round(final_ref - steady_y, 3),
                }
            else:
                step_metrics = {
                    "target_final": round(final_ref, 2),
                    "measured_steady": round(steady_y, 2),
                    "overshoot_pct": 0.0,
                    "steady_state_error": round(final_ref - steady_y, 3),
                }

        # Frequency-domain FFT analysis on measured & bus ripple channels
        fft_ch = min(n_ch - 1, 3 if n_ch >= 4 else measured_channel)
        sig = mat[:, fft_ch] - np.mean(mat[:, fft_ch])
        freqs = rfftfreq(len(sig), d=1.0 / max(1.0, fs))
        mag = np.abs(rfft(sig)) / max(1, len(sig) // 2)
        if len(mag) > 1:
            mag[0] = 0.0
        top_idx = np.argsort(mag)[-5:][::-1]
        harmonics = [
            {"freq_hz": round(float(freqs[i]), 2), "amplitude": round(float(mag[i]), 4)}
            for i in top_idx if freqs[i] > 0.1
        ]
        dom_freq = harmonics[0]["freq_hz"] if harmonics else 0.0
        sig_power = float(mag[top_idx[0]] ** 2) if len(top_idx) else 0.0
        noise_power = max(1e-12, float(np.sum(mag ** 2) - sig_power))
        snr_db = round(10.0 * math.log10(max(1e-12, sig_power) / noise_power), 2) if sig_power > 0 else 0.0

        png_url = None
        png_path_str = None
        if render_plot:
            png_path = CAPTURES_DIR / f"{capture_id}.png"
            self._render_dark_plot(t_rel, mat, names, measured_channel, fft_ch, freqs, mag, step_metrics, png_path)
            png_path_str = str(png_path)
            png_url = f"/captures/{capture_id}.png"

        return {
            "ok": True,
            "capture_id": capture_id,
            "samples": len(samples),
            "duration_ms": round(float(t_rel[-1] * 1000.0), 1),
            "effective_fs_hz": round(fs, 1),
            "csv_path": str(csv_path),
            "csv_url": f"/captures/{capture_id}.csv",
            "plot_path": png_path_str,
            "plot_url": png_url,
            "channel_stats": channel_stats,
            "step_response": step_metrics,
            "fft": {
                "channel": names[fft_ch],
                "dominant_freq_hz": dom_freq,
                "snr_db": snr_db,
                "top_harmonics": harmonics,
            },
        }

    @staticmethod
    def _render_dark_plot(
        t_rel: np.ndarray,
        mat: np.ndarray,
        names: list[str],
        meas_ch: int,
        fft_ch: int,
        freqs: np.ndarray,
        mag: np.ndarray,
        step_metrics: dict[str, Any],
        out_path: Any,
    ) -> None:
        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(8.2, 5.2), dpi=130, gridspec_kw={"height_ratios": [1.45, 1.0]})
        fig.patch.set_facecolor("#1e1e1e")
        for ax in (ax1, ax2):
            ax.set_facecolor("#181818")
            ax.tick_params(colors="#cccccc", labelsize=8)
            for spine in ax.spines.values():
                spine.set_color("#3c3c3c")
            ax.grid(True, color="#2d2d30", linestyle="--", linewidth=0.6)

        ax1.plot(t_rel * 1000.0, mat[:, 0], color="#4fc1ff", linewidth=1.2, linestyle="--", label=names[0])
        if meas_ch < mat.shape[1]:
            ax1.plot(t_rel * 1000.0, mat[:, meas_ch], color="#ffd23f", linewidth=1.5, label=names[meas_ch])
        ov = step_metrics.get("overshoot_pct")
        st_ms = step_metrics.get("settling_time_2pct_ms")
        title_extra = f" | Overshoot: {ov}% | Ts(2%): {st_ms} ms" if ov is not None and st_ms is not None else ""
        ax1.set_title(f"BlinkMaster Telemetry Capture{title_extra}", color="#e6e6e6", fontsize=10)
        ax1.set_xlabel("Time (ms)", color="#aaaaaa", fontsize=8)
        ax1.set_ylabel("Amplitude", color="#aaaaaa", fontsize=8)
        ax1.legend(facecolor="#252526", edgecolor="#3c3c3c", labelcolor="#e6e6e6", fontsize=8)

        ax2.plot(freqs, mag, color="#3fb950", linewidth=1.2)
        ax2.set_title(f"FFT Spectrum ({names[fft_ch]})", color="#e6e6e6", fontsize=9)
        ax2.set_xlabel("Frequency (Hz)", color="#aaaaaa", fontsize=8)
        ax2.set_ylabel("Magnitude", color="#aaaaaa", fontsize=8)
        fig.tight_layout(pad=1.2)
        fig.savefig(out_path, facecolor=fig.get_facecolor())
        plt.close(fig)
