"""
signal_dsp.py - Digital Signal Processing (DSP) & Waveform Analysis Module.

Implements deterministic signal analysis using NumPy and SciPy:
1. Waveform ingestion from CSV, WAV, or built-in synthetic multi-tone AWGN testbench
2. Hann-windowed Real FFT (rfft) spectral analysis & peak frequency estimation
3. Total Harmonic Distortion (THD %) and Signal-to-Noise Ratio (SNR dB) computation
4. Zero-phase IIR Butterworth digital filtering (lowpass, highpass, bandpass)
5. Publication-ready Time-Domain and Frequency-Domain figure generation for PPTX slides
"""

from __future__ import annotations

import csv
import math
import os
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy import signal
from scipy.fft import rfft, rfftfreq
from scipy.io import wavfile


def generate_sample_signal(
    duration_sec: float = 0.25,
    fs_hz: float = 4000.0,
    f_signal_hz: float = 50.0,
    f_noise_tone_hz: float = 600.0,
    noise_std: float = 0.45,
    output_csv_path: Optional[str] = None,
    seed: int = 42,
) -> Dict[str, Any]:
    """Synthesize a realistic noisy ECE signal (fundamental + harmonic + high-freq interference + AWGN)."""
    rng = np.random.default_rng(seed)
    n_samples = int(duration_sec * fs_hz)
    t = np.linspace(0.0, duration_sec, n_samples, endpoint=False)

    clean = (
        1.5 * np.sin(2.0 * np.pi * f_signal_hz * t)
        + 0.25 * np.sin(2.0 * np.pi * (3.0 * f_signal_hz) * t)
    )
    interference = 0.85 * np.sin(2.0 * np.pi * f_noise_tone_hz * t)
    awgn = rng.normal(0.0, noise_std, size=n_samples)
    noisy = clean + interference + awgn

    if output_csv_path is None:
        tmp_dir = Path(tempfile.mkdtemp())
        output_csv_path = str(tmp_dir / "sample_waveform.csv")

    os.makedirs(os.path.dirname(os.path.abspath(output_csv_path)), exist_ok=True)
    with open(output_csv_path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["time_sec", "voltage_v"])
        for ti, vi in zip(t, noisy):
            writer.writerow([f"{ti:.6f}", f"{vi:.6f}"])

    return {
        "csv_path": output_csv_path,
        "fs_hz": fs_hz,
        "duration_sec": duration_sec,
        "true_fundamental_hz": f_signal_hz,
        "true_interference_hz": f_noise_tone_hz,
        "sample_count": n_samples,
    }


def _load_waveform(file_path: str, default_fs_hz: float = 4000.0) -> Tuple[np.ndarray, np.ndarray, float]:
    """Load time & amplitude arrays from a .csv or .wav file."""
    ext = Path(file_path).suffix.lower()

    if ext == ".wav":
        fs, data = wavfile.read(file_path)
        if data.ndim > 1:
            data = data[:, 0]
        y = data.astype(np.float64)
        # Normalize integer PCM to [-1, 1]
        if np.issubdtype(data.dtype, np.integer):
            max_int = float(np.iinfo(data.dtype).max)
            y = y / max_int
        t = np.arange(len(y), dtype=np.float64) / float(fs)
        return t, y, float(fs)

    # CSV parsing (supports optional header, 1 column [amplitude] or 2 columns [time, amplitude])
    times: List[float] = []
    amps: List[float] = []
    with open(file_path, "r", encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        for row in reader:
            if not row:
                continue
            try:
                if len(row) >= 2:
                    t_val = float(row[0].strip())
                    a_val = float(row[1].strip())
                    times.append(t_val)
                    amps.append(a_val)
                else:
                    a_val = float(row[0].strip())
                    amps.append(a_val)
            except ValueError:
                continue  # Skip header rows

    if len(amps) < 16:
        raise ValueError("Waveform file must contain at least 16 numeric samples.")

    y = np.asarray(amps, dtype=np.float64)
    if len(times) == len(amps) and len(times) > 1:
        t = np.asarray(times, dtype=np.float64)
        dt = float(np.median(np.diff(t)))
        fs = (1.0 / dt) if dt > 0 else default_fs_hz
    else:
        fs = default_fs_hz
        t = np.arange(len(y), dtype=np.float64) / fs

    return t, y, fs


def _compute_fft(y: np.ndarray, fs: float) -> Tuple[np.ndarray, np.ndarray]:
    """Compute single-sided Hann-windowed magnitude spectrum."""
    n = len(y)
    y_zero = y - np.mean(y)
    win = np.hanning(n)
    coherent_gain = np.mean(win)
    yf = rfft(y_zero * win)
    mag = (2.0 / (n * max(coherent_gain, 1e-12))) * np.abs(yf)
    mag[0] *= 0.5
    xf = rfftfreq(n, 1.0 / fs)
    return xf, mag


def _estimate_snr_and_thd(xf: np.ndarray, mag: np.ndarray) -> Tuple[float, float, float]:
    """Estimate dominant frequency, SNR (dB), and THD (%) from magnitude spectrum."""
    if len(mag) < 4:
        return 0.0, 0.0, 0.0

    # Ignore DC bin
    mag_ac = mag.copy()
    mag_ac[0] = 0.0
    fund_idx = int(np.argmax(mag_ac))
    # Quadratic (parabolic) interpolation across neighboring bins for sub-bin frequency accuracy
    if 1 <= fund_idx < len(mag_ac) - 1:
        alpha = float(mag_ac[fund_idx - 1])
        beta = float(mag_ac[fund_idx])
        gamma = float(mag_ac[fund_idx + 1])
        denom = alpha - 2.0 * beta + gamma
        delta = 0.5 * (alpha - gamma) / denom if abs(denom) > 1e-12 else 0.0
        delta = max(-0.5, min(0.5, delta))
        df = float(xf[1] - xf[0]) if len(xf) > 1 else 1.0
        fund_freq = float(xf[fund_idx]) + delta * df
    else:
        fund_freq = float(xf[fund_idx])
    fund_amp = float(mag_ac[fund_idx])

    # Signal power (fundamental +/- 2 bins)
    lo = max(1, fund_idx - 2)
    hi = min(len(mag_ac), fund_idx + 3)
    power = mag_ac ** 2
    sig_power = float(np.sum(power[lo:hi]))
    total_power = float(np.sum(power[1:]))
    noise_power = max(total_power - sig_power, 1e-18)
    snr_db = 10.0 * math.log10(max(sig_power, 1e-18) / noise_power)

    # Harmonics (2f, 3f, 4f, 5f)
    harm_power = 0.0
    df = float(xf[1] - xf[0]) if len(xf) > 1 else 1.0
    if fund_freq > 0:
        for h in range(2, 6):
            target_f = h * fund_freq
            if target_f >= xf[-1]:
                break
            h_idx = int(round(target_f / df))
            h_lo = max(1, h_idx - 1)
            h_hi = min(len(mag_ac), h_idx + 2)
            harm_power += float(np.max(mag_ac[h_lo:h_hi]) ** 2)

    thd_pct = (math.sqrt(harm_power) / max(fund_amp, 1e-12)) * 100.0
    return fund_freq, snr_db, thd_pct


def analyze_waveform_signal(
    file_path: str,
    filter_type: str = "lowpass",
    cutoff_hz: float = 150.0,
    cutoff_high_hz: Optional[float] = None,
    filter_order: int = 4,
    default_fs_hz: float = 4000.0,
    output_dir: Optional[str] = None,
) -> Dict[str, Any]:
    """Run FFT, frequency estimation, SNR/THD computation, and Butterworth filtering.

    Args:
        file_path: Path to .csv or .wav waveform file.
        filter_type: 'lowpass', 'highpass', or 'bandpass'.
        cutoff_hz: Primary cutoff frequency in Hz (or low cutoff for bandpass).
        cutoff_high_hz: Upper cutoff frequency in Hz (only for bandpass).
        filter_order: Butterworth filter order (default 4).
        default_fs_hz: Fallback sampling frequency if CSV omits time column.
        output_dir: Directory to save generated waveform and FFT spectrum PNGs.

    Returns:
        Structured dictionary with signal statistics, dominant peaks, filter metrics,
        and paths to `waveform_comparison.png` and `fft_spectrum.png`.
    """
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Signal file not found: {file_path}")

    t, y_raw, fs = _load_waveform(file_path, default_fs_hz=default_fs_hz)
    nyq = 0.5 * fs

    # Clamp cutoff frequencies strictly within (0, nyq)
    fc_low = max(1.0, min(float(cutoff_hz), nyq * 0.92))
    ftype = filter_type.lower().strip()

    if ftype == "bandpass":
        fc_high = float(cutoff_high_hz) if cutoff_high_hz else min(nyq * 0.85, fc_low * 3.0)
        fc_high = max(fc_low + 5.0, min(fc_high, nyq * 0.95))
        sos = signal.butter(filter_order, [fc_low / nyq, fc_high / nyq], btype="bandpass", output="sos")
        cutoff_desc = f"{fc_low:.1f}–{fc_high:.1f} Hz"
    elif ftype == "highpass":
        sos = signal.butter(filter_order, fc_low / nyq, btype="highpass", output="sos")
        cutoff_desc = f"{fc_low:.1f} Hz"
    else:
        ftype = "lowpass"
        sos = signal.butter(filter_order, fc_low / nyq, btype="lowpass", output="sos")
        cutoff_desc = f"{fc_low:.1f} Hz"

    y_filt = signal.sosfiltfilt(sos, y_raw)

    # Pre- and post-filter FFT
    xf, mag_raw = _compute_fft(y_raw, fs)
    _, mag_filt = _compute_fft(y_filt, fs)

    f_dom_raw, snr_raw_db, thd_raw_pct = _estimate_snr_and_thd(xf, mag_raw)
    f_dom_filt, snr_filt_db, thd_filt_pct = _estimate_snr_and_thd(xf, mag_filt)

    # Top 3 spectral peaks from raw signal
    peak_indices, _ = signal.find_peaks(mag_raw, height=np.max(mag_raw) * 0.12, distance=max(2, len(xf) // 80))
    sorted_peaks = sorted(peak_indices, key=lambda idx: mag_raw[idx], reverse=True)[:5]
    top_peaks = [
        {"frequency_hz": round(float(xf[idx]), 2), "amplitude": round(float(mag_raw[idx]), 4)}
        for idx in sorted_peaks
    ]

    rms_raw = float(np.sqrt(np.mean(y_raw ** 2)))
    rms_filt = float(np.sqrt(np.mean(y_filt ** 2)))
    snr_gain_db = round(snr_filt_db - snr_raw_db, 2)

    out_dir = Path(output_dir) if output_dir else Path(tempfile.mkdtemp())
    out_dir.mkdir(parents=True, exist_ok=True)
    wave_plot_path = str(out_dir / "waveform_comparison.png")
    fft_plot_path = str(out_dir / "fft_spectrum.png")

    # 1. Time-Domain Plot (show first ~800 samples or full if shorter for crisp visualization)
    max_pts = min(len(t), 1200)
    fig1, ax = plt.subplots(figsize=(8.6, 4.2), dpi=160)
    fig1.patch.set_facecolor("#FFFFFF")
    ax.plot(t[:max_pts] * 1000.0, y_raw[:max_pts], color="#94A3B8", alpha=0.85, linewidth=1.1, label="Raw Noisy Signal")
    ax.plot(t[:max_pts] * 1000.0, y_filt[:max_pts], color="#2563EB", linewidth=2.0, label=f"Filtered ({ftype.title()}, fc={cutoff_desc})")
    ax.set_title(f"Time-Domain Waveform Analysis (fs = {fs:.0f} Hz | SNR Gain = {snr_gain_db:+.2f} dB)", fontsize=11.5, fontweight="bold", color="#0F172A")
    ax.set_xlabel("Time (ms)", fontweight="bold", color="#1E293B")
    ax.set_ylabel("Amplitude (V)", fontweight="bold", color="#1E293B")
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.legend(loc="upper right", fontsize=9)
    plt.tight_layout()
    plt.savefig(wave_plot_path, dpi=160, bbox_inches="tight")
    plt.close(fig1)

    # 2. Frequency-Domain FFT Spectrum Plot
    max_f_plot = min(nyq, max(fc_low * 5.0, f_dom_raw * 6.0, 800.0))
    mask = xf <= max_f_plot
    fig2, ax2 = plt.subplots(figsize=(8.6, 4.2), dpi=160)
    fig2.patch.set_facecolor("#FFFFFF")
    ax2.plot(xf[mask], mag_raw[mask], color="#EF4444", alpha=0.75, linewidth=1.4, label="Raw FFT Spectrum")
    ax2.plot(xf[mask], mag_filt[mask], color="#10B981", linewidth=2.0, label="Filtered FFT Spectrum")
    ax2.axvline(fc_low, color="#1E293B", linestyle="--", linewidth=1.3, label=f"Cutoff fc = {fc_low:.1f} Hz")
    if f_dom_filt > 0 and f_dom_filt <= max_f_plot:
        peak_val = float(np.max(mag_filt))
        ax2.annotate(
            f"Peak: {f_dom_filt:.1f} Hz",
            xy=(f_dom_filt, peak_val),
            xytext=(15, -12),
            textcoords="offset points",
            fontsize=8.5,
            fontweight="bold",
            color="#065F46",
            bbox=dict(boxstyle="round,pad=0.25", fc="#D1FAE5", ec="#10B981", lw=0.8),
        )
    ax2.set_title(f"FFT Frequency Spectrum (Dominant = {f_dom_filt:.2f} Hz | Filtered THD = {thd_filt_pct:.2f}%)", fontsize=11.5, fontweight="bold", color="#0F172A")
    ax2.set_xlabel("Frequency (Hz)", fontweight="bold", color="#1E293B")
    ax2.set_ylabel("Magnitude |X(f)|", fontweight="bold", color="#1E293B")
    ax2.grid(True, linestyle="--", alpha=0.35)
    ax2.legend(loc="upper right", fontsize=9)
    plt.tight_layout()
    plt.savefig(fft_plot_path, dpi=160, bbox_inches="tight")
    plt.close(fig2)

    return {
        "sampling_rate_hz": round(fs, 2),
        "sample_count": int(len(y_raw)),
        "duration_sec": round(float(t[-1] - t[0]), 4) if len(t) > 1 else 0.0,
        "filter_type": ftype,
        "filter_order": filter_order,
        "cutoff_hz": cutoff_desc,
        "dominant_frequency_raw_hz": round(f_dom_raw, 2),
        "dominant_frequency_filtered_hz": round(f_dom_filt, 2),
        "snr_raw_db": round(snr_raw_db, 2),
        "snr_filtered_db": round(snr_filt_db, 2),
        "snr_improvement_db": snr_gain_db,
        "thd_raw_pct": round(thd_raw_pct, 2),
        "thd_filtered_pct": round(thd_filt_pct, 2),
        "rms_raw": round(rms_raw, 4),
        "rms_filtered": round(rms_filt, 4),
        "top_spectral_peaks": top_peaks,
        "waveform_plot_path": wave_plot_path,
        "fft_plot_path": fft_plot_path,
    }
