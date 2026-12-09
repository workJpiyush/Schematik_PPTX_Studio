"""
circuit_calculator.py - Deterministic ECE Circuit Parameter Verification & Bode Plot Engine.

Computes exact analytical engineering parameters using NumPy and SciPy (never LLM guesses):
- RC Low-Pass / High-Pass Filters: Cutoff frequency fc, time constant tau, -3 dB Bode plot
- RLC Series Resonant Circuits: Resonant frequency f0, Q-factor, Bandwidth, Damping ratio
- Inverting & Non-Inverting Op-Amp Amplifiers: Voltage gain Av, dB gain, closed-loop BW Bode plot
- Resistive Voltage Dividers: Vout, Thevenin resistance, Attenuation (dB)
- Technical Verification Engine: Cross-checks LLM/report claims against analytical equations
"""

from __future__ import annotations

import math
import os
import re
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy import signal


SI_MULTIPLIERS = {
    "p": 1e-12,
    "n": 1e-9,
    "u": 1e-6,
    "µ": 1e-6,
    "m": 1e-3,
    "k": 1e3,
    "K": 1e3,
    "M": 1e6,
    "G": 1e9,
}


def parse_engineering_value(raw: Any, default: float = 1.0) -> float:
    """Parse an engineering string like '10k', '100nF', '4.7 uF', '10mH' into SI float."""
    if raw is None:
        return default
    if isinstance(raw, (int, float)):
        return float(raw)

    s = str(raw).strip()
    m = re.match(r"^\s*([+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)\s*([pnuµmkKMG])?", s)
    if not m:
        return default
    val = float(m.group(1))
    prefix = m.group(2)
    if prefix and prefix in SI_MULTIPLIERS:
        # Handle uppercase M vs lowercase m carefully (M=Mega, m=milli)
        val *= SI_MULTIPLIERS[prefix]
    return val


def format_si(val: float, unit: str = "Hz") -> str:
    """Format an SI float into human-readable engineering notation."""
    if val == 0:
        return f"0 {unit}"
    abs_v = abs(val)
    if abs_v >= 1e6:
        return f"{val/1e6:.2f} M{unit}"
    if abs_v >= 1e3:
        return f"{val/1e3:.2f} k{unit}"
    if abs_v >= 1.0:
        return f"{val:.2f} {unit}"
    if abs_v >= 1e-3:
        return f"{val*1e3:.2f} m{unit}"
    if abs_v >= 1e-6:
        return f"{val*1e6:.2f} µ{unit}"
    if abs_v >= 1e-9:
        return f"{val*1e9:.2f} n{unit}"
    return f"{val*1e12:.2f} p{unit}"


def _plot_bode(
    tf: signal.TransferFunction,
    title: str,
    marker_freq_hz: Optional[float],
    marker_label: str,
    output_path: str,
) -> str:
    """Generate a publication-grade Magnitude + Phase Bode plot PNG."""
    center = marker_freq_hz if (marker_freq_hz and marker_freq_hz > 0) else 1000.0
    f_min = max(1e-1, center / 1000.0)
    f_max = max(f_min * 1e6, center * 1000.0)
    freqs = np.logspace(np.log10(f_min), np.log10(f_max), 600)
    w = 2.0 * np.pi * freqs

    _, mag_db, phase_deg = signal.bode(tf, w=w)

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(8.4, 5.4), dpi=160, sharex=True)
    fig.patch.set_facecolor("#FFFFFF")

    # Magnitude plot
    ax1.semilogx(freqs, mag_db, color="#2563EB", linewidth=2.2, label="Magnitude |H(jω)|")
    ax1.grid(True, which="both", linestyle="--", alpha=0.35, color="#94A3B8")
    ax1.set_ylabel("Magnitude (dB)", fontsize=10, fontweight="bold", color="#1E293B")
    ax1.set_title(title, fontsize=12, fontweight="bold", color="#0F172A", pad=10)

    if marker_freq_hz and marker_freq_hz > 0:
        w_m = 2.0 * np.pi * marker_freq_hz
        _, mag_m, phase_m = signal.bode(tf, w=[w_m])
        ax1.axvline(marker_freq_hz, color="#DC2626", linestyle=":", linewidth=1.6)
        ax1.scatter([marker_freq_hz], [mag_m[0]], color="#DC2626", zorder=5, s=45)
        ax1.annotate(
            f"{marker_label}\n({format_si(marker_freq_hz, 'Hz')}, {mag_m[0]:.1f} dB)",
            xy=(marker_freq_hz, mag_m[0]),
            xytext=(12, -26),
            textcoords="offset points",
            fontsize=8.5,
            fontweight="bold",
            color="#991B1B",
            bbox=dict(boxstyle="round,pad=0.3", fc="#FEE2E2", ec="#DC2626", lw=0.8),
        )

    ax1.legend(loc="lower left", fontsize=8.5)

    # Phase plot
    ax2.semilogx(freqs, phase_deg, color="#7C3AED", linewidth=2.0, label="Phase ∠H(jω)")
    ax2.grid(True, which="both", linestyle="--", alpha=0.35, color="#94A3B8")
    ax2.set_xlabel("Frequency (Hz)", fontsize=10, fontweight="bold", color="#1E293B")
    ax2.set_ylabel("Phase (degrees)", fontsize=10, fontweight="bold", color="#1E293B")
    if marker_freq_hz and marker_freq_hz > 0:
        ax2.axvline(marker_freq_hz, color="#DC2626", linestyle=":", linewidth=1.6)
    ax2.legend(loc="lower left", fontsize=8.5)

    plt.tight_layout()
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    plt.savefig(output_path, dpi=160, bbox_inches="tight")
    plt.close(fig)
    return output_path


def calculate_circuit_parameters(
    circuit_type: str,
    params: Optional[Dict[str, Any]] = None,
    output_dir: Optional[str] = None,
) -> Dict[str, Any]:
    """Deterministically calculate circuit metrics and plot exact frequency response.

    Args:
        circuit_type: 'rc_lowpass', 'rc_highpass', 'rlc_resonant',
                      'inverting_opamp', 'noninverting_opamp', 'voltage_divider'
        params: Dictionary of component values (floats or engineering strings like '10k', '100nF').
        output_dir: Directory to write Bode plot PNG.

    Returns:
        Structured dictionary of equations, numerical outputs, formatted summary metrics,
        and path to generated Bode plot PNG.
    """
    params = params or {}
    out_dir = Path(output_dir) if output_dir else Path(tempfile.mkdtemp())
    out_dir.mkdir(parents=True, exist_ok=True)
    bode_path = str(out_dir / "bode_plot.png")

    ctype = circuit_type.lower().strip()

    if ctype in ("rc_lowpass", "rc_lpf", "rc filter network (low-pass / high-pass)"):
        R = max(parse_engineering_value(params.get("R", "10k"), 10e3), 1e-6)
        C = max(parse_engineering_value(params.get("C", "100n"), 100e-9), 1e-15)
        tau = R * C
        fc = 1.0 / (2.0 * math.pi * tau)
        wc = 2.0 * math.pi * fc
        # H(s) = 1 / (RCs + 1)
        tf = signal.TransferFunction([1.0], [tau, 1.0])
        _plot_bode(tf, f"RC Low-Pass Filter Bode Plot (R={format_si(R, 'Ω')}, C={format_si(C, 'F')})", fc, "Cutoff fc", bode_path)

        return {
            "circuit_type": "RC Low-Pass Filter",
            "inputs": {"R_ohms": R, "C_farads": C},
            "metrics": {
                "cutoff_frequency_hz": round(fc, 4),
                "cutoff_frequency_display": format_si(fc, "Hz"),
                "time_constant_sec": tau,
                "time_constant_display": format_si(tau, "s"),
                "angular_cutoff_rad_s": round(wc, 2),
                "passband_gain_db": 0.0,
                "rolloff_slope": "-20 dB/decade",
            },
            "equations": [
                "fc = 1 / (2π · R · C)",
                "τ = R · C",
                "H(jω) = 1 / (1 + jωRC)",
            ],
            "bode_plot_path": bode_path,
        }

    elif ctype in ("rc_highpass", "rc_hpf"):
        R = max(parse_engineering_value(params.get("R", "10k"), 10e3), 1e-6)
        C = max(parse_engineering_value(params.get("C", "100n"), 100e-9), 1e-15)
        tau = R * C
        fc = 1.0 / (2.0 * math.pi * tau)
        # H(s) = RCs / (RCs + 1)
        tf = signal.TransferFunction([tau, 0.0], [tau, 1.0])
        _plot_bode(tf, f"RC High-Pass Filter Bode Plot (R={format_si(R, 'Ω')}, C={format_si(C, 'F')})", fc, "Cutoff fc", bode_path)

        return {
            "circuit_type": "RC High-Pass Filter",
            "inputs": {"R_ohms": R, "C_farads": C},
            "metrics": {
                "cutoff_frequency_hz": round(fc, 4),
                "cutoff_frequency_display": format_si(fc, "Hz"),
                "time_constant_sec": tau,
                "time_constant_display": format_si(tau, "s"),
                "passband_gain_db": 0.0,
                "rolloff_slope": "+20 dB/decade (stopband)",
            },
            "equations": [
                "fc = 1 / (2π · R · C)",
                "τ = R · C",
                "H(jω) = jωRC / (1 + jωRC)",
            ],
            "bode_plot_path": bode_path,
        }

    elif ctype in ("rlc_resonant", "rlc", "rlc resonant tank circuit"):
        R = max(parse_engineering_value(params.get("R", "100"), 100.0), 1e-6)
        L = max(parse_engineering_value(params.get("L", "10m"), 10e-3), 1e-12)
        C = max(parse_engineering_value(params.get("C", "100n"), 100e-9), 1e-15)

        f0 = 1.0 / (2.0 * math.pi * math.sqrt(L * C))
        q_factor = (1.0 / R) * math.sqrt(L / C)
        bw = f0 / max(q_factor, 1e-9)
        zeta = (R / 2.0) * math.sqrt(C / L)
        regime = "Underdamped" if zeta < 1.0 else ("Critically Damped" if abs(zeta - 1.0) < 1e-3 else "Overdamped")

        # Bandpass voltage across R in series RLC: H(s) = (R/L)s / (s^2 + (R/L)s + 1/(LC))
        tf = signal.TransferFunction([R / L, 0.0], [1.0, R / L, 1.0 / (L * C)])
        _plot_bode(tf, f"RLC Series Resonant Response (R={format_si(R, 'Ω')}, L={format_si(L, 'H')}, C={format_si(C, 'F')})", f0, "Resonance f0", bode_path)

        return {
            "circuit_type": "RLC Series Resonant Circuit",
            "inputs": {"R_ohms": R, "L_henrys": L, "C_farads": C},
            "metrics": {
                "resonant_frequency_hz": round(f0, 4),
                "resonant_frequency_display": format_si(f0, "Hz"),
                "quality_factor_q": round(q_factor, 3),
                "bandwidth_hz": round(bw, 4),
                "bandwidth_display": format_si(bw, "Hz"),
                "damping_ratio_zeta": round(zeta, 4),
                "damping_regime": regime,
            },
            "equations": [
                "f0 = 1 / (2π · √(L · C))",
                "Q = (1 / R) · √(L / C)",
                "BW = f0 / Q = R / (2π · L)",
                "ζ = (R / 2) · √(C / L)",
            ],
            "bode_plot_path": bode_path,
        }

    elif ctype in ("inverting_opamp", "op-amp amplifier (inverting / non-inverting)"):
        Rin = max(parse_engineering_value(params.get("Rin", params.get("R1", "10k")), 10e3), 1e-6)
        Rf = max(parse_engineering_value(params.get("Rf", "100k"), 100e3), 1e-6)
        gbwp = max(parse_engineering_value(params.get("GBWP", "1M"), 1e6), 1.0)

        av = -(Rf / Rin)
        abs_av = abs(av)
        gain_db = 20.0 * math.log10(max(abs_av, 1e-12))
        noise_gain = 1.0 + abs_av
        bw_3db = gbwp / noise_gain

        # First-order closed-loop model: H(s) = |Av| / (1 + s / (2π*bw_3db))
        w3db = 2.0 * math.pi * bw_3db
        tf = signal.TransferFunction([abs_av], [1.0 / w3db, 1.0])
        _plot_bode(tf, f"Inverting Op-Amp Closed-Loop Response (Av={av:.2f} V/V, GBWP={format_si(gbwp, 'Hz')})", bw_3db, "-3dB BW", bode_path)

        return {
            "circuit_type": "Inverting Op-Amp Amplifier",
            "inputs": {"Rin_ohms": Rin, "Rf_ohms": Rf, "GBWP_hz": gbwp},
            "metrics": {
                "voltage_gain_linear": round(av, 4),
                "voltage_gain_magnitude": round(abs_av, 4),
                "voltage_gain_db": round(gain_db, 2),
                "phase_inversion_deg": 180,
                "closed_loop_bw_hz": round(bw_3db, 2),
                "closed_loop_bw_display": format_si(bw_3db, "Hz"),
                "input_impedance_display": format_si(Rin, "Ω"),
            },
            "equations": [
                "Av = -Rf / Rin",
                "Gain (dB) = 20 · log10(|Av|)",
                "f(-3dB) = GBWP / (1 + |Av|)",
            ],
            "bode_plot_path": bode_path,
        }

    elif ctype in ("noninverting_opamp",):
        R1 = max(parse_engineering_value(params.get("R1", "10k"), 10e3), 1e-6)
        Rf = max(parse_engineering_value(params.get("Rf", "47k"), 47e3), 1e-6)
        gbwp = max(parse_engineering_value(params.get("GBWP", "1M"), 1e6), 1.0)

        av = 1.0 + (Rf / R1)
        gain_db = 20.0 * math.log10(max(av, 1e-12))
        bw_3db = gbwp / av
        w3db = 2.0 * math.pi * bw_3db
        tf = signal.TransferFunction([av], [1.0 / w3db, 1.0])
        _plot_bode(tf, f"Non-Inverting Op-Amp Response (Av=+{av:.2f} V/V)", bw_3db, "-3dB BW", bode_path)

        return {
            "circuit_type": "Non-Inverting Op-Amp Amplifier",
            "inputs": {"R1_ohms": R1, "Rf_ohms": Rf, "GBWP_hz": gbwp},
            "metrics": {
                "voltage_gain_linear": round(av, 4),
                "voltage_gain_db": round(gain_db, 2),
                "phase_shift_deg": 0,
                "closed_loop_bw_hz": round(bw_3db, 2),
                "closed_loop_bw_display": format_si(bw_3db, "Hz"),
            },
            "equations": [
                "Av = 1 + (Rf / R1)",
                "Gain (dB) = 20 · log10(Av)",
                "f(-3dB) = GBWP / Av",
            ],
            "bode_plot_path": bode_path,
        }

    elif ctype in ("dc_led_circuit", "dc led / diode driver circuit", "diode / led resistor network"):
        Vs = max(parse_engineering_value(params.get("Vs", "9.0"), 9.0), 0.1)
        Vf = max(parse_engineering_value(params.get("Vf", "2.0"), 2.0), 0.0)
        R = max(parse_engineering_value(params.get("R", "220"), 220.0), 1e-3)

        i_amps = max(0.0, (Vs - Vf) / R)
        p_res_w = (i_amps ** 2) * R
        p_led_w = Vf * i_amps
        eff_pct = (Vf / Vs) * 100.0 if Vs > Vf else 0.0

        # Plot DC Load-Line & Diode I-V operating point
        v_sweep = np.linspace(0.0, Vs, 200)
        load_line_ma = ((Vs - v_sweep) / R) * 1000.0
        # Shockley-like smooth LED curve calibrated to pass through (Vf, I_op)
        vt_eff = 0.08
        i_diode_ma = np.where(v_sweep > 0.5, (i_amps * 1000.0) * np.exp((v_sweep - Vf) / vt_eff), 0.0)
        i_diode_ma = np.clip(i_diode_ma, 0.0, (Vs / R) * 1200.0)

        fig, ax = plt.subplots(figsize=(7.8, 4.4), dpi=160)
        fig.patch.set_facecolor("#FFFFFF")
        ax.plot(v_sweep, load_line_ma, color="#2563EB", linewidth=2.2, label=f"Resistor Load Line (Vs={Vs:.1f}V, R={format_si(R, 'Ω')})")
        ax.plot(v_sweep, i_diode_ma, color="#DC2626", linewidth=2.0, label=f"LED Forward I-V Curve (Vf≈{Vf:.1f}V)")
        ax.scatter([Vf], [i_amps * 1000.0], color="#10B981", s=70, zorder=6, label=f"Q-Point ({Vf:.2f}V, {i_amps*1000.0:.2f} mA)")
        ax.set_title(f"DC LED Driver Load-Line Analysis (I = {i_amps*1000.0:.2f} mA, P_R = {p_res_w*1000.0:.1f} mW)", fontweight="bold", color="#0F172A")
        ax.set_xlabel("Diode Voltage VD (V)", fontweight="bold")
        ax.set_ylabel("Loop Current ID (mA)", fontweight="bold")
        ax.grid(True, linestyle="--", alpha=0.35)
        ax.legend(fontsize=8.5)
        plt.tight_layout()
        plt.savefig(bode_path, dpi=160, bbox_inches="tight")
        plt.close(fig)

        return {
            "circuit_type": "DC LED / Diode Driver Circuit",
            "inputs": {"Vs_volts": Vs, "Vf_volts": Vf, "R_ohms": R},
            "metrics": {
                "loop_current_ma": round(i_amps * 1000.0, 3),
                "loop_current_display": format_si(i_amps, "A"),
                "resistor_power_mw": round(p_res_w * 1000.0, 2),
                "led_power_mw": round(p_led_w * 1000.0, 2),
                "driver_efficiency_pct": round(eff_pct, 2),
            },
            "equations": [
                "I = (Vs - Vf) / R",
                "P_R = I² · R",
                "P_LED = Vf · I",
            ],
            "bode_plot_path": bode_path,
        }

    else:  # voltage_divider
        R1 = max(parse_engineering_value(params.get("R1", "10k"), 10e3), 1e-6)
        R2 = max(parse_engineering_value(params.get("R2", "10k"), 10e3), 1e-6)
        Vin = parse_engineering_value(params.get("Vin", "5.0"), 5.0)
        ratio = R2 / (R1 + R2)
        Vout = Vin * ratio
        r_th = (R1 * R2) / (R1 + R2)
        att_db = 20.0 * math.log10(max(ratio, 1e-12))

        # Plot Vin vs Vout linear transfer characteristic
        vin_sweep = np.linspace(0, max(Vin * 1.5, 10.0), 100)
        vout_sweep = vin_sweep * ratio
        fig, ax = plt.subplots(figsize=(7.5, 4.2), dpi=150)
        ax.plot(vin_sweep, vout_sweep, color="#2563EB", linewidth=2.2, label=f"Vout = {ratio:.3f}·Vin")
        ax.scatter([Vin], [Vout], color="#DC2626", s=55, zorder=5, label=f"Operating Point ({Vin:.2f}V → {Vout:.2f}V)")
        ax.set_title(f"Voltage Divider Transfer Curve (R1={format_si(R1, 'Ω')}, R2={format_si(R2, 'Ω')})", fontweight="bold")
        ax.set_xlabel("Input Voltage Vin (V)", fontweight="bold")
        ax.set_ylabel("Output Voltage Vout (V)", fontweight="bold")
        ax.grid(True, linestyle="--", alpha=0.35)
        ax.legend()
        plt.tight_layout()
        plt.savefig(bode_path, dpi=150, bbox_inches="tight")
        plt.close(fig)

        return {
            "circuit_type": "Resistive Voltage Divider",
            "inputs": {"R1_ohms": R1, "R2_ohms": R2, "Vin_volts": Vin},
            "metrics": {
                "output_voltage_v": round(Vout, 4),
                "attenuation_ratio": round(ratio, 4),
                "attenuation_db": round(att_db, 2),
                "thevenin_resistance_display": format_si(r_th, "Ω"),
            },
            "equations": [
                "Vout = Vin · R2 / (R1 + R2)",
                "Rth = (R1 · R2) / (R1 + R2)",
            ],
            "bode_plot_path": bode_path,
        }


def verify_circuit_claims(calculated: Dict[str, Any], text_to_verify: str) -> Dict[str, Any]:
    """Cross-verify numerical claims in LLM-generated text against deterministic calculations.

    Returns:
        Dict with 'verified' bool, 'checks' list, and 'discrepancies' list.
    """
    metrics = calculated.get("metrics", {})
    checks: List[Dict[str, Any]] = []
    discrepancies: List[str] = []

    # Check cutoff / resonant frequency mentions
    target_freq = metrics.get("cutoff_frequency_hz") or metrics.get("resonant_frequency_hz")
    if target_freq:
        freq_matches = re.findall(r"(\d+(?:\.\d+)?)\s*(M|k|m)?\s*Hz\b", text_to_verify, re.IGNORECASE)
        parsed_freqs = []
        for num, pfx in freq_matches:
            val = float(num)
            if pfx == "k" or pfx == "K":
                val *= 1e3
            elif pfx == "M":
                val *= 1e6
            elif pfx == "m":
                val *= 1e-3
            parsed_freqs.append(val)

        if parsed_freqs:
            closest = min(parsed_freqs, key=lambda f: abs(f - target_freq))
            rel_err = abs(closest - target_freq) / max(target_freq, 1e-9)
            passed = rel_err <= 0.05  # Within 5% rounding tolerance
            checks.append({
                "parameter": "Frequency (Hz)",
                "expected": round(target_freq, 3),
                "found_in_text": round(closest, 3),
                "rel_error_pct": round(rel_err * 100, 2),
                "passed": passed,
            })
            if not passed:
                discrepancies.append(
                    f"Reported frequency {closest:.2f} Hz differs from deterministic value {target_freq:.2f} Hz."
                )

    # Check voltage gain mentions
    target_gain = metrics.get("voltage_gain_linear")
    if target_gain is not None:
        gain_matches = re.findall(r"gain[^0-9\-]*([+-]?\d+(?:\.\d+)?)\s*(?:V/V|x|dB)?", text_to_verify, re.IGNORECASE)
        if gain_matches:
            nums = [float(g) for g in gain_matches]
            closest_g = min(nums, key=lambda x: min(abs(x - target_gain), abs(x - abs(target_gain))))
            rel_err = min(abs(closest_g - target_gain), abs(closest_g - abs(target_gain))) / max(abs(target_gain), 1e-9)
            passed = rel_err <= 0.05
            checks.append({
                "parameter": "Voltage Gain (V/V)",
                "expected": target_gain,
                "found_in_text": closest_g,
                "rel_error_pct": round(rel_err * 100, 2),
                "passed": passed,
            })
            if not passed:
                discrepancies.append(
                    f"Reported voltage gain {closest_g} differs from deterministic gain {target_gain}."
                )

    return {
        "verified": len(discrepancies) == 0,
        "checks": checks,
        "discrepancies": discrepancies,
    }
