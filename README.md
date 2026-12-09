# ⚡ Multimodal Agentic AI Framework for Electronic Circuit Recognition, Signal Analysis and Automated Technical Presentation Generation

A hybrid neuro-symbolic B.E. Final-Year ECE engineering framework that combines deterministic **OpenCV circuit schematic recognition**, **SciPy/NumPy analytical parameter verification & DSP waveform analysis**, and **PyMuPDF electronic datasheet comparison** with multi-provider LLM orchestration (**Google Gemini, OpenRouter, OpenAI, Groq**) to generate editable PowerPoint presentations (`python-pptx`).

> **📚 Team Knowledge Base & Antigravity History:** See [`docs/PROJECT_KNOWLEDGE_BASE.md`](docs/PROJECT_KNOWLEDGE_BASE.md) and [`docs/ECE_TECHNICAL_DOCUMENTATION.md`](docs/ECE_TECHNICAL_DOCUMENTATION.md) (also Confluence-ready for import).

---

## ✨ Key Capabilities

### ⚡ Deterministic ECE Engineering Modules (`ece_engine/`)
- **🔌 Circuit Diagram Recognition (`circuit_vision.py`):** OpenCV bilateral denoising, adaptive thresholding, Hough Line wire detection, morphological wire separation, geometric/projection classification (`Resistor`, `Capacitor`, `Inductor`, `Op-Amp`), and optional OCR (`pytesseract`) with annotated bounding-box export.
- **📐 Engineering Verification & Bode Plots (`circuit_calculator.py`):** Deterministic calculation of cutoff frequency ($f_c$), resonant frequency ($f_0$), Quality Factor ($Q$), Bandwidth ($BW$), Damping Ratio ($\zeta$), and Voltage Gain ($A_v$), plus automated Magnitude/Phase Bode plots and LLM claim verification (`verify_circuit_claims`).
- **📈 Signal & Waveform DSP (`signal_dsp.py`):** Ingests `.csv` / `.wav` waveforms, runs Hann-windowed FFT with sub-bin parabolic frequency interpolation, computes SNR (dB) & THD (%), applies zero-phase IIR Butterworth digital filters (`lowpass`, `highpass`, `bandpass`), and generates time/frequency plots.
- **📑 Component Datasheet Comparison (`datasheet_analyzer.py`):** Extracts electrical ratings and tables from IC PDF datasheets (e.g., `LM741` vs `LM358`) and builds side-by-side comparison matrices.

### 🎨 Multimodal Presentation Synthesis (`generator/` & `parsers/`)
- **🤖 Multi-Provider BYOK AI Support:** Google Gemini (`gemini-3.5-flash`), OpenRouter (`deepseek`, `claude`, `llama`), OpenAI (`gpt-4o`), and Groq/Ollama.
- **🎬 Multimodal Ingestion:** YouTube transcripts, PDFs, DOCX, PPTX, plus verified ECE plots & tables.
- **🖼️ 2,453 Vector SVG Assets:** 38 doodle character poses + 2,415 Lucide line icons indexed in `assets/catalog.json`.
- **📋 Dual Rendering Modes:** Procedural `SlideCanvas` (13 visual layouts + native charts) or Template Infill cloning `.pptx` files in `templates/`.

---

## 🚀 Quick Start

### 1. Install Dependencies

```bash
python3 -m pip install -r requirements.txt
```

### 2. (Optional) Configure `.env` or Enter Key in UI

Copy `.env.example` to `.env` or paste your Gemini / OpenRouter / OpenAI key directly into the frontend sidebar (BYOK).

### 3. Run the ECE Benchmark & Generate Chapter 7 Figures

```bash
python3 evaluation/run_benchmark.py
```

### 4. Launch the Web Application

```bash
python3 -m streamlit run app.py
```

Open **http://localhost:8501** in your browser.

---

## 📁 Project Structure

```text
PPTX_gen/
├── app.py                              # Streamlit web UI with ECE engineering tabs
├── requirements.txt                    # Python dependencies
├── packages.txt                        # System packages for Streamlit Cloud (libcairo2, tesseract-ocr)
├── ece_engine/                         # Deterministic ECE modules (OpenCV, SciPy, NumPy, PyMuPDF)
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
