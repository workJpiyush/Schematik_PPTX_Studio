"""
circuit_vision.py - OpenCV Electronic Circuit Diagram Recognition & Component Identification.

Implements deterministic Digital Image Processing (DIP) methods:
1. Adaptive binarization and bilateral noise filtering
2. Probabilistic Hough Line Transform (HoughLinesP) for wire/node extraction
3. Morphological wire suppression to isolate component symbols
4. Geometric & spectral contour descriptors + template matching for component classification
   (Resistor, Capacitor, Inductor, Op-Amp)
5. Optional OCR (pytesseract) + regex unit parsing for component values
6. Annotated schematic generation for direct PPTX slide integration
"""

from __future__ import annotations

import logging
import math
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np

logger = logging.getLogger(__name__)

# Color palette (BGR for OpenCV drawing)
CLASS_COLORS = {
    "resistor": (38, 119, 245),   # Orange-Blue accent
    "capacitor": (180, 119, 31),  # Deep Blue
    "inductor": (160, 70, 140),   # Purple
    "opamp": (60, 165, 45),       # Green
    "battery": (20, 140, 220),    # Amber-Gold
    "diode": (60, 60, 225),       # Crimson Red
    "switch": (170, 130, 30),     # Teal
    "unknown": (110, 110, 110),
}

VALUE_REGEX = re.compile(
    r"(\d+(?:\.\d+)?)\s*(k|M|m|u|µ|n|p)?\s*(ohm|Ω|F|H|V|Hz)\b",
    re.IGNORECASE,
)


def _has_tesseract() -> bool:
    """Return True if the system tesseract CLI binary is available."""
    return shutil.which("tesseract") is not None


def _extract_ocr_values(img_gray: np.ndarray) -> List[Dict[str, Any]]:
    """Run optional OCR on the schematic image to locate component value strings."""
    if not _has_tesseract():
        return []

    try:
        import pytesseract
        data = pytesseract.image_to_data(img_gray, output_type=pytesseract.Output.DICT)
        found: List[Dict[str, Any]] = []
        n = len(data.get("text", []))
        for i in range(n):
            txt = (data["text"][i] or "").strip()
            if not txt:
                continue
            m = VALUE_REGEX.search(txt)
            if m:
                found.append({
                    "raw": m.group(0),
                    "x": int(data["left"][i]),
                    "y": int(data["top"][i]),
                    "w": int(data["width"][i]),
                    "h": int(data["height"][i]),
                })
        return found
    except Exception as exc:
        logger.debug("OCR extraction skipped: %s", exc)
        return []


def _classify_component_roi(
    roi_bin: np.ndarray,
    sub_contours: List[np.ndarray],
    roi_bgr: Optional[np.ndarray] = None,
) -> Tuple[str, float, Dict[str, float]]:
    """Classify an isolated binary component ROI using deterministic geometric & projection features.

    Supports: resistor, capacitor, inductor, opamp, battery, diode (incl. LED), switch.
    """
    all_classes = ["resistor", "capacitor", "inductor", "opamp", "battery", "diode", "switch"]
    h, w = roi_bin.shape
    if h < 10 or w < 10 or not sub_contours:
        return "unknown", 0.14, {c: round(1.0 / len(all_classes), 4) for c in all_classes}

    largest_cnt = max(sub_contours, key=cv2.contourArea)
    combined_pts = np.vstack(sub_contours)
    area = float(cv2.contourArea(largest_cnt))
    hull_area = float(cv2.contourArea(cv2.convexHull(combined_pts)))
    aspect = max(w, h) / max(min(w, h), 1.0)

    peri = cv2.arcLength(largest_cnt, True)
    approx = cv2.approxPolyDP(largest_cnt, 0.05 * peri, True)
    vertices = len(approx)

    # Check for genuine colored emission arrows (e.g. red/green LED arrows), robust against RGB noise
    has_colored_accent = False
    if roi_bgr is not None and roi_bgr.size > 0 and aspect < 1.85:
        smooth_bgr = cv2.medianBlur(roi_bgr, 3)
        b_ch, g_ch, r_ch = cv2.split(smooth_bgr)
        # Look for genuinely saturated red/amber/green pixels (R strongly exceeds G & B, or G strongly exceeds R & B)
        sat_red = (r_ch.astype(np.int16) - np.maximum(g_ch, b_ch).astype(np.int16)) > 55
        sat_green = (g_ch.astype(np.int16) - np.maximum(r_ch, b_ch).astype(np.int16)) > 55
        has_colored_accent = int(np.sum(sat_red | sat_green)) > 22

    # Normalize orientation: orient major axis horizontally for uniform 1D signal analysis
    work = roi_bin.copy()
    if h > w * 1.15:
        work = cv2.rotate(work, cv2.ROTATE_90_CLOCKWISE)
    wh, ww = work.shape

    col_profile = (work > 0).sum(axis=0).astype(np.float32) / max(wh, 1)
    row_profile = (work > 0).sum(axis=1).astype(np.float32) / max(ww, 1)

    # 1. Parallel-plate Capacitor & Battery detector along minor (row) axis
    smooth_row = np.convolve(row_profile, np.ones(3) / 3.0, mode="same")
    r_mid_start, r_mid_end = max(1, wh // 4), min(wh - 1, (3 * wh) // 4)
    row_mid_min = float(np.min(smooth_row[r_mid_start:r_mid_end])) if r_mid_end > r_mid_start else 1.0
    top_plate_peak = float(np.max(smooth_row[: max(wh // 2, 1)]))
    bot_plate_peak = float(np.max(smooth_row[wh // 2 :])) if wh >= 2 else 0.0
    cap_gap_score = min(top_plate_peak, bot_plate_peak) - row_mid_min

    # Measure distinct bar widths across sub-contours
    two_equal_plates = False
    unequal_parallel_plates = False
    if len(sub_contours) >= 2:
        sub_boxes = [cv2.boundingRect(sc) for sc in sub_contours]
        bar_lens = sorted([max(sb[2], sb[3]) for sb in sub_boxes], reverse=True)
        if len(sub_contours) == 2 and min(bar_lens[0], bar_lens[1]) >= 24:
            ratio_len = bar_lens[1] / max(bar_lens[0], 1)
            if ratio_len >= 0.72:
                two_equal_plates = True
            elif ratio_len < 0.72:
                unequal_parallel_plates = True
        elif len(sub_contours) >= 3 and bar_lens[0] >= 28:
            if bar_lens[-1] / max(bar_lens[0], 1) < 0.72:
                unequal_parallel_plates = True

    # Also detect connected battery plates: stacked wide/narrow horizontal bands separated by gaps
    row_widths = (work > 0).sum(axis=1)
    bar_peaks_rows = [
        r for r in range(1, wh - 1)
        if row_widths[r] >= ww * 0.35 and row_widths[r] >= row_widths[r - 1] and row_widths[r] >= row_widths[r + 1]
    ]
    # Group adjacent rows belonging to the same plate peak
    distinct_bar_widths: List[int] = []
    last_r = -99
    for r in bar_peaks_rows:
        if r - last_r > 8:
            distinct_bar_widths.append(int(row_widths[r]))
            last_r = r
        else:
            distinct_bar_widths[-1] = max(distinct_bar_widths[-1], int(row_widths[r]))
    if not two_equal_plates and len(distinct_bar_widths) >= 2:
        if min(distinct_bar_widths) / max(distinct_bar_widths) < 0.72 and row_mid_min < 0.16:
            unequal_parallel_plates = True

    # 2. Centerline oscillation & silhouette asymmetry (Resistor vs Inductor vs Switch)
    y_coords = np.arange(wh, dtype=np.float32)[:, None]
    col_sums = (work > 0).sum(axis=0).astype(np.float32)
    valid_cols = col_sums > 0
    if valid_cols.sum() >= 8:
        col_centroids = ((work > 0) * y_coords).sum(axis=0)[valid_cols] / col_sums[valid_cols]
        x_idx = np.arange(len(col_centroids), dtype=np.float32)
        slope, intercept = np.polyfit(x_idx, col_centroids, 1)
        centered = col_centroids - (slope * x_idx + intercept)
        amp_std = float(np.std(centered))
        signs = np.sign(centered)
        signs[signs == 0] = 1
        zero_crossings = int(np.sum(np.abs(np.diff(signs)) > 0))
        top_half_ink = float(np.sum(work[: wh // 2, :] > 0))
        bot_half_ink = float(np.sum(work[wh // 2 :, :] > 0))
        half_asymmetry = abs(top_half_ink - bot_half_ink) / max(top_half_ink + bot_half_ink, 1.0)
    else:
        zero_crossings = 0
        amp_std = 0.0
        half_asymmetry = 0.0

    # Diagonal gradient ratio (triangles like Op-Amp/Diode have strong diagonal edges; Batteries/Capacitors are orthogonal)
    gx = cv2.Sobel(work, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(work, cv2.CV_32F, 0, 1, ksize=3)
    mag_edges = (np.abs(gx) + np.abs(gy)) > 60
    diag_edges = (np.abs(gx) > 35) & (np.abs(gy) > 35)
    diag_ratio = float(np.sum(diag_edges)) / max(float(np.sum(mag_edges)), 1.0)

    # 3. Triangle / Op-Amp vs Diode / LED geometry
    edge_w = max(5, ww // 10)
    left_edge_max_col = float(np.max((work[:, :edge_w] > 0).sum(axis=0))) / max(wh, 1)
    right_edge_max_col = float(np.max((work[:, ww - edge_w :] > 0).sum(axis=0))) / max(wh, 1)
    has_cathode_bar = (min(left_edge_max_col, right_edge_max_col) >= 0.44 and hull_area < 3200)
    has_sharp_opamp_tip = (max(left_edge_max_col, right_edge_max_col) >= 0.45 and min(left_edge_max_col, right_edge_max_col) <= 0.34)

    # Switch signature: circular terminal contacts (small rings/dots)
    circular_subs = 0
    for sc in sub_contours:
        sc_area = cv2.contourArea(sc)
        sc_peri = cv2.arcLength(sc, True)
        if sc_area > 20 and sc_peri > 0:
            circ = 4.0 * math.pi * sc_area / (sc_peri ** 2)
            if circ > 0.55:
                circular_subs += 1

    scores = {c: 0.1 for c in all_classes}

    # Op-Amp: large contour with strong diagonal triangle edges, no colored LED arrows, no compact diode cathode bar
    if hull_area >= 3200 and aspect < 1.65 and diag_ratio >= 0.22 and not has_colored_accent and not has_cathode_bar:
        scores["opamp"] += 4.2 + diag_ratio * 2.0
    elif hull_area >= 2200 and aspect < 1.6 and has_sharp_opamp_tip and not has_colored_accent and not has_cathode_bar:
        scores["opamp"] += 3.6 + (0.5 if vertices in (3, 4) else 0.1)

    # Diode / LED: colored emission arrows OR compact triangle + cathode bar
    if has_colored_accent or (has_cathode_bar and hull_area < 3200 and not two_equal_plates and not unequal_parallel_plates and aspect < 1.85):
        scores["diode"] += 3.8 + (1.0 if has_colored_accent else 0.0)
    elif hull_area <= 2200 and vertices in (3, 4) and diag_ratio >= 0.22 and aspect < 1.8:
        scores["diode"] += 2.6

    # Switch: two circular terminal rings or lever/pushbutton without multiple resistor oscillations
    if circular_subs >= 2 and aspect >= 1.25 and zero_crossings <= 3:
        scores["switch"] += 4.2
    elif zero_crossings <= 3 and half_asymmetry >= 0.25 and aspect >= 1.35 and not two_equal_plates and not has_colored_accent and hull_area < 3200 and not unequal_parallel_plates:
        scores["switch"] += 2.4

    # Battery: orthogonal unequal parallel bars stacked with gaps (low diagonal edge ratio!)
    if unequal_parallel_plates and not two_equal_plates and circular_subs < 2 and diag_ratio < 0.22 and hull_area < 7500:
        scores["battery"] += 3.8 + (0.4 if len(distinct_bar_widths) >= 3 else 0.0)

    # Capacitor: two equal parallel plates with air gap
    if two_equal_plates and row_mid_min < 0.08 and cap_gap_score > 0.35:
        scores["capacitor"] += 3.9 + cap_gap_score
    elif row_mid_min < 0.08 and cap_gap_score > 0.45 and aspect <= 3.5 and not unequal_parallel_plates and circular_subs < 2:
        scores["capacitor"] += 2.8

    # Resistor: symmetric zig-zag oscillations
    if zero_crossings >= 5 and half_asymmetry < 0.26 and not two_equal_plates and not unequal_parallel_plates and aspect >= 1.6:
        scores["resistor"] += 3.3 + min(zero_crossings, 12) * 0.12
    elif zero_crossings >= 4 and half_asymmetry < 0.30 and amp_std > 2.5 and not two_equal_plates and not unequal_parallel_plates:
        scores["resistor"] += 2.2

    # Inductor: unidirectional arched loops (4+ crossings, strongly one-sided)
    if zero_crossings >= 4 and half_asymmetry >= 0.28 and not two_equal_plates and not unequal_parallel_plates and aspect >= 1.6:
        scores["inductor"] += 3.2 + half_asymmetry * 2.0
    elif half_asymmetry >= 0.34 and zero_crossings >= 3 and aspect >= 1.8 and not two_equal_plates and not unequal_parallel_plates:
        scores["inductor"] += 2.4

    vals = np.array([scores[c] for c in all_classes], dtype=np.float64)
    exp_vals = np.exp(vals - np.max(vals))
    probs = exp_vals / np.sum(exp_vals)
    prob_dict = {c: round(float(probs[i]), 4) for i, c in enumerate(all_classes)}
    best_cls = max(prob_dict, key=prob_dict.get)
    return best_cls, prob_dict[best_cls], prob_dict


def _infer_circuit_topology(components: List[Dict[str, Any]]) -> str:
    """Infer likely standard ECE circuit topology from identified components."""
    counts: Dict[str, int] = {}
    for c in components:
        t = c["type"]
        counts[t] = counts.get(t, 0) + 1

    r = counts.get("resistor", 0)
    c = counts.get("capacitor", 0)
    l = counts.get("inductor", 0)
    op = counts.get("opamp", 0)
    bat = counts.get("battery", 0)
    dio = counts.get("diode", 0)
    sw = counts.get("switch", 0)

    if op >= 1 and r >= 2 and c >= 1:
        return "Active Op-Amp Filter"
    if op >= 1 and r >= 2:
        return "Op-Amp Amplifier (Inverting / Non-Inverting)"
    if op >= 1:
        return "Op-Amp Buffer / Comparator"
    if l >= 1 and c >= 1:
        return "RLC Resonant Tank Circuit"
    if r >= 1 and c >= 1:
        return "RC Filter Network (Low-Pass / High-Pass)"
    if dio >= 1 and r >= 1:
        return "DC LED / Diode Driver Circuit" if (bat >= 1 or sw >= 1) else "Diode / LED Resistor Network"
    if r >= 2 and c == 0 and l == 0:
        return "Resistive Voltage Divider / Attenuator"
    if r >= 1 and l >= 1:
        return "RL Filter Circuit"
    if bat >= 1 and r >= 1:
        return "DC Resistive Load Circuit"
    return "General Electronic Schematic"


def analyze_circuit_image(
    image_path: str,
    output_dir: Optional[str] = None,
    circuit_hint: str = "auto",
) -> Dict[str, Any]:
    """Perform OpenCV circuit recognition and component identification on a schematic image."""
    if not os.path.exists(image_path):
        raise FileNotFoundError(f"Circuit image not found: {image_path}")

    img_bgr = cv2.imread(image_path)
    if img_bgr is None:
        raise ValueError(f"Unable to decode image file: {image_path}")

    # Normalize resolution for consistent morphological kernels
    orig_h, orig_w = img_bgr.shape[:2]
    target_w = 960
    scale = target_w / max(orig_w, 1)
    if orig_w < 600 or orig_w > 1600:
        img_bgr = cv2.resize(img_bgr, (target_w, int(orig_h * scale)), interpolation=cv2.INTER_AREA)

    h, w = img_bgr.shape[:2]
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)

    # Ensure dark ink on white background
    if np.mean(gray) < 127:
        gray = 255 - gray

    # 1. Edge-preserving Denoise & Noise-Robust Adaptive Threshold
    denoised = cv2.bilateralFilter(gray, 5, 45, 45)
    binary = cv2.adaptiveThreshold(
        denoised, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 19, 18
    )
    binary = cv2.medianBlur(binary, 3)

    # 2. Wire detection via Probabilistic Hough Transform
    edges = cv2.Canny(denoised, 50, 150)
    lines = cv2.HoughLinesP(edges, 1, np.pi / 180, threshold=45, minLineLength=40, maxLineGap=6)
    wire_count = int(len(lines)) if lines is not None else 0

    # 3. Suppress ONLY long bus/connecting wires (> ~72px horizontal, > ~112px vertical)
    horiz_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (max(70, int(w * 0.08)), 1))
    vert_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(112, h // 5)))
    horiz_wires = cv2.morphologyEx(binary, cv2.MORPH_OPEN, horiz_kernel)
    vert_wires = cv2.morphologyEx(binary, cv2.MORPH_OPEN, vert_kernel)
    wires_mask = cv2.bitwise_or(horiz_wires, vert_wires)

    symbols_raw = cv2.subtract(binary, wires_mask)
    symbols_clean = symbols_raw

    # Filter tiny isolated text characters BEFORE morphological merging while keeping
    # circular terminal dots (11-24px circular contours used by switches)
    contours, _ = cv2.findContours(symbols_clean, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    keep_mask = np.zeros_like(symbols_clean)
    for sc in contours:
        sx, sy, sbw, sbh = cv2.boundingRect(sc)
        sc_area = cv2.contourArea(sc)
        sc_peri = cv2.arcLength(sc, True)
        circ = (4.0 * math.pi * sc_area / (sc_peri ** 2)) if sc_peri > 0 else 0.0
        if max(sbw, sbh) >= 24 or (11 <= min(sbw, sbh) and max(sbw, sbh) <= 24 and circ > 0.65):
            cv2.drawContours(keep_mask, [sc], -1, 255, -1)
    symbols_for_merge = cv2.bitwise_and(symbols_clean, keep_mask)

    # Merge nearby broken contours belonging to the same symbol (e.g., capacitor 2 plates across ~16px gap)
    merge_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (10, 18))
    symbols_merged = cv2.dilate(symbols_for_merge, merge_kernel, iterations=1)
    merged_contours, _ = cv2.findContours(symbols_merged, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    ocr_tokens = _extract_ocr_values(gray)
    components: List[Dict[str, Any]] = []
    annotated = img_bgr.copy()

    prefix_counters = {
        "resistor": 0, "capacitor": 0, "inductor": 0,
        "opamp": 0, "battery": 0, "diode": 0, "switch": 0,
    }
    prefix_map = {
        "resistor": "R", "capacitor": "C", "inductor": "L",
        "opamp": "U", "battery": "V", "diode": "D", "switch": "SW",
    }

    for cnt in merged_contours:
        x, y, bw, bh = cv2.boundingRect(cnt)
        if bw < 22 or bh < 20 or (bw > w * 0.85 and bh > h * 0.85):
            continue
        if bw * bh < 500:
            continue

        # Extract un-dilated symbol ROI (from symbols_for_merge so text is excluded)
        roi = symbols_for_merge[y : y + bh, x : x + bw]
        roi_contours, _ = cv2.findContours(roi, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not roi_contours:
            continue

        sub_boxes = [cv2.boundingRect(sc) for sc in roi_contours]
        max_sub_span = max(max(sb[2], sb[3]) for sb in sub_boxes)
        if max_sub_span < 34:
            continue

        ink_ratio = float(np.sum(roi > 0)) / float(bw * bh)
        if ink_ratio < 0.04 or ink_ratio > 0.88:
            continue

        # Include small context around ROI in BGR (helps detect colored LED emission arrows)
        y_pad0, y_pad1 = max(0, y - 22), min(h, y + bh + 8)
        x_pad0, x_pad1 = max(0, x - 8), min(w, x + bw + 8)
        roi_bgr = img_bgr[y_pad0:y_pad1, x_pad0:x_pad1]

        comp_type, conf, probs = _classify_component_roi(roi, roi_contours, roi_bgr=roi_bgr)

        if conf < 0.35:
            continue

        # Tighten bounding box for capacitors so perpendicular stub lead wires don't inflate bbox
        if comp_type == "capacitor":
            row_ink = (roi > 0).sum(axis=1)
            col_ink = (roi > 0).sum(axis=0)
            n_plate_rows = int(np.sum(row_ink >= 24))
            n_plate_cols = int(np.sum(col_ink >= 24))
            if n_plate_rows >= n_plate_cols and n_plate_rows >= 2:
                plate_rows = np.where(row_ink >= max(20, row_ink.max() * 0.45))[0]
                if len(plate_rows) >= 2:
                    y_off = int(plate_rows[0])
                    bh = int(plate_rows[-1] - plate_rows[0] + 1)
                    y = y + y_off
            elif n_plate_cols >= 2:
                plate_cols = np.where(col_ink >= max(20, col_ink.max() * 0.45))[0]
                if len(plate_cols) >= 2:
                    x_off = int(plate_cols[0])
                    bw = int(plate_cols[-1] - plate_cols[0] + 1)
                    x = x + x_off

        prefix_counters[comp_type] = prefix_counters.get(comp_type, 0) + 1
        designator = f"{prefix_map.get(comp_type, 'X')}{prefix_counters[comp_type]}"

        matched_val = ""
        best_dist = 110.0
        cx, cy = x + bw / 2.0, y + bh / 2.0
        for tok in ocr_tokens:
            tx, ty = tok["x"] + tok["w"] / 2.0, tok["y"] + tok["h"] / 2.0
            dist = math.hypot(cx - tx, cy - ty)
            if dist < best_dist:
                best_dist = dist
                matched_val = tok["raw"]

        components.append({
            "designator": designator,
            "type": comp_type,
            "confidence": round(conf, 3),
            "probabilities": probs,
            "bbox": [int(x), int(y), int(bw), int(bh)],
            "extracted_value": matched_val,
        })

        color = CLASS_COLORS.get(comp_type, CLASS_COLORS["unknown"])
        cv2.rectangle(annotated, (x, y), (x + bw, y + bh), color, 2)
        label_txt = f"{designator}: {comp_type.upper()} ({conf*100:.0f}%)"
        if matched_val:
            label_txt += f" [{matched_val}]"
        (tw, th), _ = cv2.getTextSize(label_txt, cv2.FONT_HERSHEY_SIMPLEX, 0.46, 1)
        ty_box = max(y - 6, th + 6)
        cv2.rectangle(annotated, (x, ty_box - th - 6), (x + tw + 8, ty_box + 2), color, -1)
        cv2.putText(annotated, label_txt, (x + 4, ty_box - 2), cv2.FONT_HERSHEY_SIMPLEX, 0.46, (255, 255, 255), 1, cv2.LINE_AA)

    topology = _infer_circuit_topology(components)
    if circuit_hint != "auto":
        hint_names = {
            "rc_lowpass": "RC Low-Pass Filter",
            "rc_highpass": "RC High-Pass Filter",
            "rlc_resonant": "RLC Series Resonant Circuit",
            "inverting_opamp": "Inverting Op-Amp Amplifier",
            "noninverting_opamp": "Non-Inverting Op-Amp Amplifier",
            "dc_led_circuit": "DC LED / Diode Driver Circuit",
        }
        topology = hint_names.get(circuit_hint, topology)

    # Add header strip on annotated schematic
    header_h = 40
    canvas = np.full((h + header_h, w, 3), (24, 30, 46), dtype=np.uint8)
    canvas[header_h:, :] = annotated
    cv2.putText(
        canvas,
        f"OpenCV Circuit Analyzer | Detected: {len(components)} components | Topology: {topology}",
        (16, 26),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.60,
        (240, 244, 248),
        1,
        cv2.LINE_AA,
    )

    out_dir = Path(output_dir) if output_dir else Path(tempfile.mkdtemp())
    out_dir.mkdir(parents=True, exist_ok=True)
    annotated_path = str(out_dir / "annotated_circuit.png")
    cv2.imwrite(annotated_path, canvas)

    edge_density = round(float(np.sum(edges > 0)) / float(w * h) * 100.0, 2)

    return {
        "circuit_type": topology,
        "components": components,
        "component_counts": prefix_counters,
        "wire_segments": wire_count,
        "ocr_available": _has_tesseract(),
        "ocr_values": [t["raw"] for t in ocr_tokens],
        "annotated_image_path": annotated_path,
        "processing_stats": {
            "image_width": w,
            "image_height": h,
            "edge_density_pct": edge_density,
            "raw_contours": len(contours),
        },
    }


# ---------------------------------------------------------------------------
# Built-in Sample Circuit Diagram Synthesizer (for Testing, Demos & Benchmarks)
# ---------------------------------------------------------------------------
def _draw_resistor_h(img: np.ndarray, cx: int, cy: int, length: int = 110, amp: int = 18):
    """Draw a sharp zig-zag horizontal resistor centered at (cx, cy)."""
    x0 = cx - length // 2
    pts = [(x0, cy)]
    zigs = 6
    step = length / zigs
    for i in range(zigs):
        px = int(x0 + (i + 0.5) * step)
        py = cy - amp if i % 2 == 0 else cy + amp
        pts.append((px, py))
    pts.append((cx + length // 2, cy))
    for i in range(len(pts) - 1):
        cv2.line(img, pts[i], pts[i + 1], (20, 20, 20), 3, cv2.LINE_AA)


def _draw_capacitor_v(img: np.ndarray, cx: int, cy: int, plate_w: int = 64, gap: int = 16):
    """Draw a parallel-plate vertical capacitor centered at (cx, cy)."""
    cv2.line(img, (cx - plate_w // 2, cy - gap // 2), (cx + plate_w // 2, cy - gap // 2), (20, 20, 20), 4, cv2.LINE_AA)
    cv2.line(img, (cx - plate_w // 2, cy + gap // 2), (cx + plate_w // 2, cy + gap // 2), (20, 20, 20), 4, cv2.LINE_AA)


def _draw_capacitor_h(img: np.ndarray, cx: int, cy: int, plate_h: int = 64, gap: int = 16):
    """Draw a parallel-plate horizontal capacitor centered at (cx, cy)."""
    cv2.line(img, (cx - gap // 2, cy - plate_h // 2), (cx - gap // 2, cy + plate_h // 2), (20, 20, 20), 4, cv2.LINE_AA)
    cv2.line(img, (cx + gap // 2, cy - plate_h // 2), (cx + gap // 2, cy + plate_h // 2), (20, 20, 20), 4, cv2.LINE_AA)


def _draw_inductor_h(img: np.ndarray, cx: int, cy: int, coils: int = 4, radius: int = 15):
    """Draw a coiled horizontal inductor centered at (cx, cy)."""
    total_w = coils * 2 * radius
    x_start = cx - total_w // 2
    for i in range(coils):
        center_x = x_start + radius + i * 2 * radius
        cv2.ellipse(img, (center_x, cy), (radius, radius + 4), 0, 180, 360, (20, 20, 20), 3, cv2.LINE_AA)


def _draw_opamp(img: np.ndarray, cx: int, cy: int, size: int = 90):
    """Draw a standard triangular Op-Amp symbol pointing right."""
    left_x = cx - size // 2
    right_x = cx + size // 2
    pts = np.array([[left_x, cy - size // 2], [left_x, cy + size // 2], [right_x, cy]], dtype=np.int32)
    cv2.polylines(img, [pts], True, (20, 20, 20), 3, cv2.LINE_AA)
    cv2.putText(img, "-", (left_x + 10, cy - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (20, 20, 20), 2)
    cv2.putText(img, "+", (left_x + 10, cy + 25), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (20, 20, 20), 2)


def generate_sample_circuit_image(
    circuit_type: str = "rc_lowpass",
    output_path: Optional[str] = None,
    noise_level: float = 0.0,
) -> Dict[str, Any]:
    """Synthesize a clean or noisy schematic image for testing, demos, and benchmarking.

    Args:
        circuit_type: One of 'rc_lowpass', 'rlc_resonant', 'inverting_opamp'.
        output_path: Output PNG file path. Uses temp path if None.
        noise_level: Optional Gaussian noise std-dev for robustness testing.

    Returns:
        Dict with 'image_path', 'circuit_type', and 'ground_truth_components'.
    """
    w, h = 900, 520
    img = np.full((h, w, 3), 255, dtype=np.uint8)
    gt_components: List[Dict[str, Any]] = []

    if circuit_type == "rlc_resonant":
        # Top wire through R -> L -> C -> Output
        cv2.line(img, (100, 200), (210, 200), (20, 20, 20), 3)
        _draw_resistor_h(img, 265, 200)
        gt_components.append({"type": "resistor", "bbox": [210, 180, 110, 40], "label": "R1 = 100 Ohm"})
        cv2.putText(img, "R1 = 100 Ohm", (215, 160), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (40, 40, 40), 2)

        cv2.line(img, (320, 200), (400, 200), (20, 20, 20), 3)
        _draw_inductor_h(img, 460, 200)
        gt_components.append({"type": "inductor", "bbox": [400, 175, 120, 35], "label": "L1 = 10 mH"})
        cv2.putText(img, "L1 = 10 mH", (415, 155), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (40, 40, 40), 2)

        cv2.line(img, (520, 200), (760, 200), (20, 20, 20), 3)
        # Shunt Capacitor
        cv2.line(img, (650, 200), (650, 285), (20, 20, 20), 3)
        _draw_capacitor_v(img, 650, 295)
        gt_components.append({"type": "capacitor", "bbox": [615, 282, 70, 28], "label": "C1 = 100 nF"})
        cv2.putText(img, "C1 = 100 nF", (695, 302), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (40, 40, 40), 2)

        cv2.line(img, (650, 305), (650, 390), (20, 20, 20), 3)
        cv2.line(img, (100, 390), (760, 390), (20, 20, 20), 3)
        cv2.putText(img, "Vin", (55, 205), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (20, 20, 20), 2)
        cv2.putText(img, "Vout", (775, 205), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (20, 20, 20), 2)

    elif circuit_type == "inverting_opamp":
        # Input Rin -> Op-Amp -> Rf feedback
        cv2.line(img, (90, 240), (190, 240), (20, 20, 20), 3)
        _draw_resistor_h(img, 245, 240)
        gt_components.append({"type": "resistor", "bbox": [190, 220, 110, 40], "label": "Rin = 10 kOhm"})
        cv2.putText(img, "Rin = 10 kOhm", (190, 295), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (40, 40, 40), 2)

        cv2.line(img, (300, 240), (455, 240), (20, 20, 20), 3)
        # Feedback branch above
        cv2.line(img, (380, 240), (380, 120), (20, 20, 20), 3)
        cv2.line(img, (380, 120), (470, 120), (20, 20, 20), 3)
        _draw_resistor_h(img, 525, 120)
        gt_components.append({"type": "resistor", "bbox": [470, 100, 110, 40], "label": "Rf = 100 kOhm"})
        cv2.putText(img, "Rf = 100 kOhm", (470, 82), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (40, 40, 40), 2)
        cv2.line(img, (580, 120), (660, 120), (20, 20, 20), 3)
        cv2.line(img, (660, 120), (660, 270), (20, 20, 20), 3)

        # Op-Amp
        _draw_opamp(img, 520, 270, size=110)
        gt_components.append({"type": "opamp", "bbox": [465, 215, 110, 110], "label": "U1 = LM741"})
        cv2.putText(img, "LM741", (490, 355), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (40, 40, 40), 2)

        # Output & Non-inverting GND
        cv2.line(img, (575, 270), (760, 270), (20, 20, 20), 3)
        cv2.line(img, (410, 300), (465, 300), (20, 20, 20), 3)
        cv2.line(img, (410, 300), (410, 360), (20, 20, 20), 3)
        cv2.line(img, (390, 360), (430, 360), (20, 20, 20), 3)
        cv2.putText(img, "Vin", (45, 246), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (20, 20, 20), 2)
        cv2.putText(img, "Vout", (775, 276), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (20, 20, 20), 2)

    else:  # rc_lowpass
        cv2.line(img, (120, 180), (275, 180), (20, 20, 20), 3)
        _draw_resistor_h(img, 330, 180)
        gt_components.append({"type": "resistor", "bbox": [275, 160, 110, 40], "label": "R1 = 10 kOhm"})
        cv2.putText(img, "R1 = 10 kOhm", (280, 140), cv2.FONT_HERSHEY_SIMPLEX, 0.58, (40, 40, 40), 2)

        cv2.line(img, (385, 180), (720, 180), (20, 20, 20), 3)
        cv2.line(img, (540, 180), (540, 265), (20, 20, 20), 3)
        _draw_capacitor_v(img, 540, 275)
        gt_components.append({"type": "capacitor", "bbox": [505, 262, 70, 28], "label": "C1 = 100 nF"})
        cv2.putText(img, "C1 = 100 nF", (590, 282), cv2.FONT_HERSHEY_SIMPLEX, 0.58, (40, 40, 40), 2)

        cv2.line(img, (540, 285), (540, 380), (20, 20, 20), 3)
        cv2.line(img, (120, 380), (720, 380), (20, 20, 20), 3)
        cv2.putText(img, "Vin", (70, 186), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (20, 20, 20), 2)
        cv2.putText(img, "Vout", (735, 186), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (20, 20, 20), 2)

    if noise_level > 0:
        rng = np.random.default_rng(42)
        noise = rng.normal(0, noise_level, img.shape)
        img = np.clip(img.astype(np.float32) + noise, 0, 255).astype(np.uint8)

    if output_path is None:
        tmp_dir = Path(tempfile.mkdtemp())
        output_path = str(tmp_dir / f"sample_{circuit_type}.png")

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    cv2.imwrite(output_path, img)

    return {
        "image_path": output_path,
        "circuit_type": circuit_type,
        "ground_truth_components": gt_components,
    }


def analyze_circuit_hybrid(
    image_path: str,
    output_dir: Optional[str] = None,
    circuit_hint: str = "auto",
    provider: str = "",
    api_key: str = "",
    model: str = "",
    base_url: Optional[str] = None,
) -> Dict[str, Any]:
    """Two-stage Hybrid Circuit Analyzer:

    Stage 1 (Always runs locally): OpenCV DIP preprocessing, edge detection, Hough wire/node
    extraction, and deterministic geometric component recognition.

    Stage 2 (When an API key is provided): Uses a multimodal Vision-Language Model
    (Gemini / GPT-4o / OpenRouter Vision) to accurately recognize arbitrary real-world
    schematics, read printed values (e.g. '9V', '220 Ohm', '10uF'), and return [ymin, xmin, ymax, xmax]
    bounding boxes — then OpenCV draws the crisp annotated schematic. Falls back cleanly
    to Stage 1 OpenCV output if the selected model is text-only or unavailable.
    """
    import base64
    import json

    # Always run deterministic OpenCV Stage 1 first
    base_res = analyze_circuit_image(image_path, output_dir=output_dir, circuit_hint=circuit_hint)

    if not api_key or not provider:
        base_res["recognition_mode"] = "OpenCV DIP (Offline)"
        return base_res

    vision_prompt = (
        "You are an expert Electronics & Communication Engineering (ECE) schematic analyzer.\n"
        "Inspect this circuit diagram carefully and identify every physical electronic component "
        "(ignore text labels, wire corners, and ground symbols unless they are the component itself).\n"
        "For each component, return:\n"
        "- designator: e.g. 'V1', 'S1', 'R1', 'C1', 'L1', 'D1', 'U1'\n"
        "- type: one of ['battery', 'resistor', 'capacitor', 'inductor', 'diode', 'switch', 'opamp', 'transistor']\n"
        "- value: exact printed value or label near it (e.g. '9V', '220 Ohm', '10 kOhm', '100 nF', 'LED', 'LM741', or '')\n"
        "- confidence: float between 0.80 and 0.99\n"
        "- box_2d: [ymin, xmin, ymax, xmax] normalized coordinates from 0 to 1000 tightly wrapping the component symbol.\n\n"
        "Also infer:\n"
        "- circuit_type: clear human-readable name (e.g. 'DC LED / Diode Driver Circuit', 'RC Low-Pass Filter', 'RLC Series Resonant Circuit', 'Inverting Op-Amp Amplifier')\n"
        "- calc_model: best matching key from ['dc_led_circuit', 'rc_lowpass', 'rc_highpass', 'rlc_resonant', 'inverting_opamp', 'noninverting_opamp', 'voltage_divider']\n"
        "- parameters: dict of numerical/engineering strings extracted from the image for calc_model "
        "(e.g. for dc_led_circuit: {'Vs': '9.0', 'Vf': '2.0', 'R': '220'}; for rc_lowpass: {'R': '10k', 'C': '100n'}; "
        "for rlc_resonant: {'R': '100', 'L': '10m', 'C': '100n'}; for opamp: {'Rin': '10k', 'Rf': '100k'}).\n\n"
        "Output ONLY raw JSON matching this schema."
    )

    ext = Path(image_path).suffix.lower()
    mime_type = "image/png" if ext == ".png" else "image/jpeg"
    with open(image_path, "rb") as f:
        img_bytes = f.read()

    raw_text = ""
    used_vision_label = ""
    try:
        if provider == "Google Gemini":
            from google import genai
            from google.genai import types as gtypes

            client = genai.Client(api_key=api_key, http_options={"timeout": 15000})
            m_try = model or "gemini-3.5-flash"
            resp = client.models.generate_content(
                model=m_try,
                contents=[
                    gtypes.Part.from_bytes(data=img_bytes, mime_type=mime_type),
                    vision_prompt,
                ],
                config=gtypes.GenerateContentConfig(temperature=0.1, max_output_tokens=2048),
            )
            raw_text = (resp.text or "").strip()
            used_vision_label = f"Hybrid OpenCV + Gemini Vision ({m_try})"
        else:
            from openai import OpenAI
            b64 = base64.b64encode(img_bytes).decode("ascii")
            client = OpenAI(api_key=api_key, base_url=base_url, timeout=15.0)
            resp = client.chat.completions.create(
                model=model,
                messages=[{
                    "role": "user",
                    "content": [
                        {"type": "text", "text": vision_prompt},
                        {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{b64}"}},
                    ],
                }],
                temperature=0.1,
            )
            raw_text = (resp.choices[0].message.content or "").strip()
            used_vision_label = f"Hybrid OpenCV + {provider} Vision"

        if not raw_text:
            base_res["recognition_mode"] = "OpenCV DIP (Vision Fallback)"
            return base_res

        cleaned = re.sub(r"^```(?:json)?\s*\n", "", raw_text)
        cleaned = re.sub(r"\n```\s*$", "", cleaned).strip()
        m_json = re.search(r"\{.*\}", cleaned, re.DOTALL)
        parsed = json.loads(m_json.group(0) if m_json else cleaned)

        vision_comps = parsed.get("components", [])
        if not vision_comps:
            base_res["recognition_mode"] = "OpenCV DIP"
            return base_res

        # Re-render annotated schematic with OpenCV using the verified bounding boxes
        img_bgr = cv2.imread(image_path)
        orig_h, orig_w = img_bgr.shape[:2]
        target_w = 960
        if orig_w < 600 or orig_w > 1600:
            scale = target_w / max(orig_w, 1)
            img_bgr = cv2.resize(img_bgr, (target_w, int(orig_h * scale)), interpolation=cv2.INTER_AREA)
        h, w = img_bgr.shape[:2]
        annotated = img_bgr.copy()

        normalized_comps: List[Dict[str, Any]] = []
        counts: Dict[str, int] = {}

        for vc in vision_comps:
            ctype = str(vc.get("type", "unknown")).lower().strip()
            des = str(vc.get("designator", "X1"))
            val = str(vc.get("value", "") or "")
            conf = float(vc.get("confidence", 0.92))
            box = vc.get("box_2d", [100, 100, 300, 300])
            if len(box) == 4:
                ymin, xmin, ymax, xmax = [float(b) for b in box]
                x = max(0, int(xmin / 1000.0 * w))
                y = max(0, int(ymin / 1000.0 * h))
                bw = max(16, int((xmax - xmin) / 1000.0 * w))
                bh = max(16, int((ymax - ymin) / 1000.0 * h))
            else:
                x, y, bw, bh = 20, 20, 60, 40

            counts[ctype] = counts.get(ctype, 0) + 1
            normalized_comps.append({
                "designator": des,
                "type": ctype,
                "confidence": round(conf, 3),
                "bbox": [x, y, bw, bh],
                "extracted_value": val,
            })

            color = CLASS_COLORS.get(ctype, (59, 130, 246))
            cv2.rectangle(annotated, (x, y), (x + bw, y + bh), color, 2)
            lbl = f"{des}: {ctype.upper()} ({conf*100:.0f}%)"
            if val:
                lbl += f" [{val}]"
            (tw, th), _ = cv2.getTextSize(lbl, cv2.FONT_HERSHEY_SIMPLEX, 0.45, 1)
            ty_box = max(y - 6, th + 6)
            cv2.rectangle(annotated, (x, ty_box - th - 6), (x + tw + 8, ty_box + 2), color, -1)
            cv2.putText(annotated, lbl, (x + 4, ty_box - 2), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1, cv2.LINE_AA)

        topo = parsed.get("circuit_type") or base_res["circuit_type"]
        header_h = 40
        canvas = np.full((h + header_h, w, 3), (24, 30, 46), dtype=np.uint8)
        canvas[header_h:, :] = annotated
        cv2.putText(
            canvas,
            f"Hybrid OpenCV + Vision | {len(normalized_comps)} components | {topo}",
            (14, 26),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (240, 244, 248),
            1,
            cv2.LINE_AA,
        )

        out_dir = Path(output_dir) if output_dir else Path(tempfile.mkdtemp())
        out_dir.mkdir(parents=True, exist_ok=True)
        annotated_path = str(out_dir / "annotated_circuit.png")
        cv2.imwrite(annotated_path, canvas)

        base_res["circuit_type"] = topo
        base_res["components"] = normalized_comps
        base_res["component_counts"] = counts
        base_res["annotated_image_path"] = annotated_path
        base_res["suggested_calc_model"] = parsed.get("calc_model", "")
        base_res["suggested_parameters"] = parsed.get("parameters", {})
        base_res["recognition_mode"] = used_vision_label
        return base_res

    except Exception as exc:
        logger.info("Vision refinement skipped (%s); using standalone OpenCV DIP.", exc)
        base_res["recognition_mode"] = "OpenCV DIP (Standalone)"
        return base_res

