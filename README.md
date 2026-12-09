# ⚡ Schematik × PresentX Studio — AI Hardware, PCB Semantics & PPTX Generator

A responsive (mobile + desktop) hardware-engineering and presentation studio combining a **Schematik.io-inspired blueprint workspace**, **Prompt → Diagram PDF → 2-Layer PCB Semantic Design** (`ece_engine/pcb_semantic_designer.py`), **OpenCV + Vision circuit recognition**, **SciPy Bode & FFT/Butterworth DSP**, **PyMuPDF datasheet comparison**, and **editable PowerPoint synthesis** (`python-pptx`) with **separate BYOK API slots** for Presentation LLMs and PCB Semantic Vision/Image VLMs.

---

## ✨ Key Capabilities

### 🧩 PCB Design Semantics (`ece_engine/pcb_semantic_designer.py`)
- **📄 Requirement → Diagram Image & Diagram PDF First:** Converts hardware requirements (plus optional uploaded PDF/DOCX/image specs) into verified vector block schematics, optional AI Vision/Image diagrams (`gemini-3.1-flash-image`, `gemini-3-pro-image`, `gpt-image-1`, `claude-sonnet-4-6`), and a multi-sheet **`schematic_diagram.pdf`** with BOM, Netlist, and ERC checks.
- **🟢 2-Layer FR-4 PCB Layout & KiCad Export:** Solves non-overlapping component footprints, IPC-2221 copper trace widths, 45°/Manhattan `F.Cu` & `B.Cu` routing, vias, and generates an interactive SVG layer viewer (`F.Cu`, `B.Cu`, `Pads/Vias`, `Silkscreen`), **`pcb_design_package.pdf`**, and **`board.kicad_pcb`**.

### 🔐 Separate Dual BYOK API Key Slots
- **API 1 — Presentation & Text LLM:** Dedicated BYOK configuration for Google Gemini, OpenRouter, OpenAI, and Groq driving `UnifiedDirector`.
- **API 2 — PCB Semantic & Diagram VLM / Image Model:** Independent BYOK configuration supporting Google Gemini Image/Vision, OpenAI GPT Image/Vision, Anthropic Claude Vision, and OpenRouter Multi-VLM (with full offline deterministic fallback).

### ⚡ Deterministic ECE Engineering Modules (`ece_engine/`)
- **🔌 Hybrid Circuit Recognition (`circuit_vision.py`):** OpenCV DIP + optional Multimodal Vision AI (`Resistor`, `Capacitor`, `Inductor`, `Op-Amp`, `Diode`, `Battery`, `Switch`).
- **📐 Engineering Verification & Bode Plots (`circuit_calculator.py`):** Deterministic calculation of $f_c, f_0, Q, BW, \zeta, A_v$, DC LED Q-point load-line, and LLM claim verification (`verify_circuit_claims`).
- **📈 Signal & Waveform DSP (`signal_dsp.py`):** Hann-windowed FFT, sub-bin peak interpolation, SNR/THD, and zero-phase Butterworth filtering.
- **📑 Datasheet Comparison (`datasheet_analyzer.py`):** Side-by-side IC spec matrix extraction.

---

## 🚀 Quick Start

### 1. Install Dependencies

```bash
python3 -m pip install -r requirements.txt
```

### 2. Launch the Responsive Schematik × PresentX Web Studio (Mobile & Laptop)

```bash
python3 server.py
```

Open **http://localhost:8080** on desktop or mobile. *(Legacy Streamlit UI is also preserved via `python3 -m streamlit run app.py`.)*

---

## 📁 Project Structure

```text
Schematik_PPTX_Studio/
├── server.py                           # FastAPI backend API & static web server
├── web/                                # Responsive Schematik-style frontend (mobile + desktop)
│   ├── index.html
│   ├── styles.css
│   └── app.js
├── app.py                              # Streamlit UI (retained for compatibility)
├── requirements.txt                    # Python dependencies (FastAPI, Anthropic, Gemini, OpenAI, ECE)
│   ├── circuit_vision.py
│   ├── circuit_calculator.py
│   ├── signal_dsp.py
│   └── datasheet_analyzer.py
├── evaluation/                         # Reproducible datasets, benchmarks & Chapter 7 figures
│   ├── run_benchmark.py
│   ├── benchmark_results.json
│   └── figures/
├── generator/                          # PPTX synthesis, multi-provider routing & verification
│   ├── unified_director.py
│   ├── gemini_director.py
│   ├── slide_builder.py
│   ├── primitives.py
│   ├── template_engine.py
│   └── theme.py
├── parsers/                            # YouTube & PDF/DOCX/PPTX ingestion
├── assets/                             # 2,453 vector SVGs + catalog.json
├── templates/                          # Pre-designed .pptx templates
└── docs/                               # Knowledge Base & ECE Technical Documentation
```

---

## 📊 Experimental Benchmark Summary (`evaluation/run_benchmark.py`)

| Module / Metric | Measured Result | Scope |
| :--- | :--- | :--- |
| **Circuit Component Accuracy** | **93.75%** | 36 schematics / 96 components ($\sigma \in \{0, 14, 32, 52\}$) |
| **Weighted Precision / Recall / F1** | **100.0% / 93.75% / 95.83%** | Resistor, Capacitor, Inductor, Op-Amp |
| **Macro ROC-AUC (OvR)** | **0.8750** | Calibrated deterministic geometric probabilities |
| **Circuit Calculation MAPE** | **0.00001%** | RC & RLC analytical formulas vs SciPy |
| **DSP Frequency Estimation Error** | **0.018 Hz** | 12 multi-tone noisy signals via sub-bin FFT |
| **DSP Mean SNR Gain** | **+14.30 dB** | 4th-order zero-phase Butterworth filtering |
