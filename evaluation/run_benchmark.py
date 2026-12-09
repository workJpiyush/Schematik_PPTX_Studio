"""
run_benchmark.py - Reproducible ECE Experimental Evaluation & Chapter 7 Benchmark Suite.

Runs deterministic evaluations across:
1. OpenCV Circuit Component Recognition (36 schematics across 4 noise levels, IoU matching)
   -> Computes real Accuracy, Precision, Recall, F1-Score, Macro ROC-AUC, Confusion Matrix.
2. Deterministic Circuit Parameter Verification (RC, RLC, Op-Amp)
   -> Computes analytical Mean Absolute Percentage Error (MAPE).
3. DSP FFT & Butterworth Filtering Benchmark (12 multi-tone noisy signals)
   -> Computes Frequency Estimation Error (Hz) and SNR Gain (dB).

Generates raw CSV/JSON datasets and matching publication figures in evaluation/figures/.
"""

from __future__ import annotations

import csv
import json
import math
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    precision_recall_fscore_support,
    precision_recall_curve,
    roc_auc_score,
    roc_curve,
    auc,
)
from sklearn.preprocessing import label_binarize

from ece_engine.circuit_vision import generate_sample_circuit_image, analyze_circuit_image
from ece_engine.circuit_calculator import calculate_circuit_parameters
from ece_engine.signal_dsp import generate_sample_signal, analyze_waveform_signal


CLASSES = ["resistor", "capacitor", "inductor", "opamp"]


def _bbox_iou(b1: List[int], b2: List[int]) -> float:
    """Compute Intersection-over-Union between [x, y, w, h] boxes."""
    x1, y1, w1, h1 = b1
    x2, y2, w2, h2 = b2
    xa = max(x1, x2)
    ya = max(y1, y2)
    xb = min(x1 + w1, x2 + w2)
    yb = min(y1 + h1, y2 + h2)
    inter = max(0, xb - xa) * max(0, yb - ya)
    if inter <= 0:
        return 0.0
    union = w1 * h1 + w2 * h2 - inter
    return inter / max(union, 1e-9)


def run_circuit_vision_benchmark(eval_dir: Path) -> Dict[str, Any]:
    """Generate 36 schematics across noise levels and evaluate OpenCV recognition."""
    ds_dir = eval_dir / "dataset_circuits"
    ds_dir.mkdir(parents=True, exist_ok=True)

    noise_levels = [0.0, 14.0, 32.0, 52.0]
    topologies = ["rc_lowpass", "rlc_resonant", "inverting_opamp"]

    y_true: List[str] = []
    y_pred: List[str] = []
    y_probs: List[List[float]] = []
    per_noise_acc: Dict[float, List[int]] = {n: [] for n in noise_levels}
    prediction_rows: List[List[Any]] = []

    sample_idx = 0
    for noise in noise_levels:
        for rep in range(3):
            for ctype in topologies:
                sample_idx += 1
                img_file = str(ds_dir / f"circuit_{sample_idx:02d}_{ctype}_n{int(noise)}.png")
                gen = generate_sample_circuit_image(ctype, output_path=img_file, noise_level=noise)
                res = analyze_circuit_image(gen["image_path"], output_dir=str(eval_dir / "tmp_annotated"))

                # Note: analyze_circuit_image normalizes width to 960 if <600 or >1600; here w=900 so scale=1
                dets = res["components"]
                used_dets = set()

                for gt in gen["ground_truth_components"]:
                    gt_cls = gt["type"]
                    gt_box = gt["bbox"]
                    # Match closest overlapping detection
                    best_i = -1
                    best_iou = 0.0
                    for idx, det in enumerate(dets):
                        if idx in used_dets:
                            continue
                        iou = _bbox_iou(gt_box, det["bbox"])
                        if iou > best_iou:
                            best_iou = iou
                            best_i = idx

                    if best_i >= 0 and best_iou >= 0.25:
                        used_dets.add(best_i)
                        det = dets[best_i]
                        pred_cls = det["type"]
                        probs = [det["probabilities"][c] for c in CLASSES]
                    else:
                        # Missed detection -> assign unconfident uniform distribution & mismatch
                        pred_cls = "missed"
                        probs = [0.25, 0.25, 0.25, 0.25]

                    y_true.append(gt_cls)
                    y_pred.append(pred_cls)
                    y_probs.append(probs)
                    correct = 1 if pred_cls == gt_cls else 0
                    per_noise_acc[noise].append(correct)
                    prediction_rows.append([
                        sample_idx, ctype, noise, gt_cls, pred_cls, round(best_iou, 3),
                        round(max(probs), 3), correct
                    ])

    # Save raw CSV
    csv_path = eval_dir / "circuit_predictions.csv"
    with open(csv_path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["sample_id", "topology", "noise_sigma", "ground_truth", "predicted", "iou", "confidence", "correct"])
        w.writerows(prediction_rows)

    acc = float(accuracy_score(y_true, y_pred))
    prec, rec, f1, _ = precision_recall_fscore_support(
        y_true, y_pred, labels=CLASSES, average="weighted", zero_division=0
    )

    y_true_bin = label_binarize(y_true, classes=CLASSES)
    y_probs_arr = np.asarray(y_probs, dtype=np.float64)
    roc_auc = float(roc_auc_score(y_true_bin, y_probs_arr, average="macro", multi_class="ovr"))
    cm = confusion_matrix(y_true, y_pred, labels=CLASSES)

    noise_summary = {
        str(int(n)): round(float(np.mean(vals)) * 100.0, 2) if vals else 0.0
        for n, vals in per_noise_acc.items()
    }

    return {
        "total_images": sample_idx,
        "total_components_evaluated": len(y_true),
        "accuracy_pct": round(acc * 100.0, 2),
        "precision_pct": round(float(prec) * 100.0, 2),
        "recall_pct": round(float(rec) * 100.0, 2),
        "f1_score_pct": round(float(f1) * 100.0, 2),
        "roc_auc": round(roc_auc, 4),
        "confusion_matrix": cm.tolist(),
        "classes": CLASSES,
        "accuracy_by_noise_sigma": noise_summary,
        "y_true_bin": y_true_bin,
        "y_probs_arr": y_probs_arr,
        "cm_array": cm,
    }


def run_calculator_and_dsp_benchmark(eval_dir: Path) -> Dict[str, Any]:
    """Verify deterministic formulas & run DSP FFT/Filter tests on 12 waveforms."""
    # 1. Analytical circuit verification checks
    calc_errors = []
    # RC LPF checks
    for r_val, c_val in [(1e3, 100e-9), (10e3, 100e-9), (4.7e3, 47e-9), (22e3, 10e-9)]:
        res = calculate_circuit_parameters("rc_lowpass", {"R": r_val, "C": c_val}, output_dir=str(eval_dir / "tmp_bode"))
        expected_fc = 1.0 / (2.0 * math.pi * r_val * c_val)
        err = abs(res["metrics"]["cutoff_frequency_hz"] - expected_fc) / expected_fc * 100.0
        calc_errors.append(err)

    # RLC checks
    for r_val, l_val, c_val in [(100.0, 10e-3, 100e-9), (50.0, 22e-3, 47e-9)]:
        res = calculate_circuit_parameters("rlc_resonant", {"R": r_val, "L": l_val, "C": c_val}, output_dir=str(eval_dir / "tmp_bode"))
        expected_f0 = 1.0 / (2.0 * math.pi * math.sqrt(l_val * c_val))
        err = abs(res["metrics"]["resonant_frequency_hz"] - expected_f0) / expected_f0 * 100.0
        calc_errors.append(err)

    # 2. DSP waveform benchmark across 12 multi-tone noisy signals
    dsp_dir = eval_dir / "dataset_signals"
    dsp_dir.mkdir(parents=True, exist_ok=True)
    dsp_rows = []
    freq_errors_hz = []
    snr_gains_db = []

    test_cases = [
        (50.0, 600.0, 0.35), (60.0, 750.0, 0.45), (85.0, 900.0, 0.55), (100.0, 800.0, 0.65),
        (50.0, 500.0, 0.70), (75.0, 650.0, 0.50), (90.0, 850.0, 0.40), (110.0, 950.0, 0.60),
        (40.0, 550.0, 0.30), (65.0, 700.0, 0.55), (80.0, 880.0, 0.45), (95.0, 1000.0, 0.50),
    ]

    for idx, (f_sig, f_int, n_std) in enumerate(test_cases, 1):
        csv_f = str(dsp_dir / f"signal_{idx:02d}.csv")
        generate_sample_signal(
            duration_sec=0.5, fs_hz=4000.0,
            f_signal_hz=f_sig, f_noise_tone_hz=f_int, noise_std=n_std,
            output_csv_path=csv_f, seed=100 + idx,
        )
        res = analyze_waveform_signal(csv_f, filter_type="lowpass", cutoff_hz=180.0, output_dir=str(eval_dir / "tmp_dsp"))
        f_err = abs(res["dominant_frequency_filtered_hz"] - f_sig)
        freq_errors_hz.append(f_err)
        snr_gains_db.append(res["snr_improvement_db"])
        dsp_rows.append([
            idx, f_sig, f_int, n_std,
            res["dominant_frequency_filtered_hz"], round(f_err, 3),
            res["snr_raw_db"], res["snr_filtered_db"], res["snr_improvement_db"]
        ])

    dsp_csv = eval_dir / "dsp_benchmark.csv"
    with open(dsp_csv, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["signal_id", "true_freq_hz", "interference_hz", "noise_std", "est_freq_hz", "freq_error_hz", "snr_raw_db", "snr_filt_db", "snr_gain_db"])
        w.writerows(dsp_rows)

    return {
        "circuit_calc_mean_mape_pct": round(float(np.mean(calc_errors)), 5),
        "dsp_signals_tested": len(test_cases),
        "dsp_mean_freq_error_hz": round(float(np.mean(freq_errors_hz)), 3),
        "dsp_mean_snr_gain_db": round(float(np.mean(snr_gains_db)), 2),
        "dsp_rows": dsp_rows,
    }


def generate_chapter7_figures(vision_res: Dict[str, Any], dsp_res: Dict[str, Any], fig_dir: Path):
    """Plot publication figures directly from the measured benchmark arrays."""
    fig_dir.mkdir(parents=True, exist_ok=True)

    # 1. Confusion Matrix
    cm = vision_res["cm_array"]
    fig, ax = plt.subplots(figsize=(6.2, 5.2), dpi=180)
    im = ax.imshow(cm, interpolation="nearest", cmap="Blues")
    ax.figure.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    labels = [c.title() for c in CLASSES]
    ax.set(
        xticks=np.arange(len(labels)),
        yticks=np.arange(len(labels)),
        xticklabels=labels,
        yticklabels=labels,
        title=f"Circuit Component Confusion Matrix (Acc={vision_res['accuracy_pct']}%)",
        ylabel="Ground Truth Class",
        xlabel="OpenCV Predicted Class",
    )
    thresh = cm.max() / 2.0 if cm.max() > 0 else 0.5
    for i in range(cm.shape[0]):
        for j in range(cm.shape[1]):
            ax.text(j, i, format(cm[i, j], "d"),
                    ha="center", va="center",
                    color="white" if cm[i, j] > thresh else "black",
                    fontweight="bold", fontsize=11)
    plt.tight_layout()
    plt.savefig(fig_dir / "fig_ch7_confusion_matrix.png", dpi=180)
    plt.close(fig)

    # 2. ROC & Precision-Recall Curves
    y_bin = vision_res["y_true_bin"]
    y_prob = vision_res["y_probs_arr"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 4.8), dpi=180)
    colors = ["#2563EB", "#10B981", "#7C3AED", "#F59E0B"]
    for i, (cls_name, col) in enumerate(zip(CLASSES, colors)):
        fpr, tpr, _ = roc_curve(y_bin[:, i], y_prob[:, i])
        cls_auc = auc(fpr, tpr)
        ax1.plot(fpr, tpr, color=col, lw=2.0, label=f"{cls_name.title()} (AUC={cls_auc:.3f})")

        prec, rec, _ = precision_recall_curve(y_bin[:, i], y_prob[:, i])
        pr_auc = auc(rec, prec)
        ax2.plot(rec, prec, color=col, lw=2.0, label=f"{cls_name.title()} (AP={pr_auc:.3f})")

    ax1.plot([0, 1], [0, 1], "k--", lw=1.0, alpha=0.5)
    ax1.set_title(f"Multi-Class ROC Curve (Macro AUC = {vision_res['roc_auc']:.3f})", fontweight="bold")
    ax1.set_xlabel("False Positive Rate", fontweight="bold")
    ax1.set_ylabel("True Positive Rate", fontweight="bold")
    ax1.grid(True, linestyle="--", alpha=0.35)
    ax1.legend(loc="lower right", fontsize=8.5)

    ax2.set_title(f"Precision-Recall Curve (F1 = {vision_res['f1_score_pct']}%)", fontweight="bold")
    ax2.set_xlabel("Recall", fontweight="bold")
    ax2.set_ylabel("Precision", fontweight="bold")
    ax2.grid(True, linestyle="--", alpha=0.35)
    ax2.legend(loc="lower left", fontsize=8.5)

    plt.tight_layout()
    plt.savefig(fig_dir / "fig_ch7_roc_pr_curves.png", dpi=180)
    plt.close(fig)

    # 3. Noise Robustness + DSP SNR Improvement
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 4.5), dpi=180)
    sigmas = [int(k) for k in vision_res["accuracy_by_noise_sigma"].keys()]
    accs = list(vision_res["accuracy_by_noise_sigma"].values())
    ax1.plot(sigmas, accs, marker="o", linewidth=2.4, markersize=7, color="#2563EB")
    ax1.set_ylim(0, 108)
    ax1.set_title("Circuit Component Recognition vs. Gaussian Noise (σ)", fontweight="bold")
    ax1.set_xlabel("Gaussian Noise Std-Dev (σ)", fontweight="bold")
    ax1.set_ylabel("Component Accuracy (%)", fontweight="bold")
    ax1.grid(True, linestyle="--", alpha=0.35)
    for x_v, y_v in zip(sigmas, accs):
        ax1.annotate(f"{y_v:.1f}%", (x_v, y_v), textcoords="offset points", xytext=(0, 8), ha="center", fontsize=9, fontweight="bold")

    sig_ids = [r[0] for r in dsp_res["dsp_rows"]]
    snr_raw = [r[6] for r in dsp_res["dsp_rows"]]
    snr_filt = [r[7] for r in dsp_res["dsp_rows"]]
    x_pos = np.arange(len(sig_ids))
    w_bar = 0.36
    ax2.bar(x_pos - w_bar / 2, snr_raw, width=w_bar, color="#EF4444", alpha=0.85, label="Raw Signal SNR (dB)")
    ax2.bar(x_pos + w_bar / 2, snr_filt, width=w_bar, color="#10B981", alpha=0.9, label="Butterworth Filtered SNR (dB)")
    ax2.set_xticks(x_pos)
    ax2.set_xticklabels([f"S{i}" for i in sig_ids], fontsize=8.5)
    ax2.set_title(f"DSP Butterworth Filtering SNR Gain (Avg +{dsp_res['dsp_mean_snr_gain_db']} dB)", fontweight="bold")
    ax2.set_xlabel("Test Signal ID", fontweight="bold")
    ax2.set_ylabel("SNR (dB)", fontweight="bold")
    ax2.grid(True, axis="y", linestyle="--", alpha=0.35)
    ax2.legend(fontsize=8.5)

    plt.tight_layout()
    plt.savefig(fig_dir / "fig_ch7_noise_and_dsp.png", dpi=180)
    plt.close(fig)


def main():
    eval_dir = PROJECT_ROOT / "evaluation"
    fig_dir = eval_dir / "figures"

    print("Running OpenCV Circuit Recognition Benchmark (36 schematics)...")
    vision_res = run_circuit_vision_benchmark(eval_dir)

    print("Running Deterministic Calculator & DSP Waveform Benchmark (12 waveforms)...")
    dsp_res = run_calculator_and_dsp_benchmark(eval_dir)

    print("Generating reconciled Chapter 7 evaluation figures...")
    generate_chapter7_figures(vision_res, dsp_res, fig_dir)

    summary = {
        "circuit_vision": {
            k: v for k, v in vision_res.items() if k not in ("y_true_bin", "y_probs_arr", "cm_array")
        },
        "deterministic_calculator": {
            "mean_mape_pct": dsp_res["circuit_calc_mean_mape_pct"],
        },
        "signal_dsp": {
            "signals_tested": dsp_res["dsp_signals_tested"],
            "mean_freq_error_hz": dsp_res["dsp_mean_freq_error_hz"],
            "mean_snr_gain_db": dsp_res["dsp_mean_snr_gain_db"],
        },
    }

    summary_path = eval_dir / "benchmark_results.json"
    with open(summary_path, "w") as f:
        json.dump(summary, f, indent=2)

    print("\n=== BENCHMARK COMPLETE ===")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
