# 📚 Project Knowledge Base & Developer Journal

**Revised Project Title:**  
> **Multimodal Agentic AI Framework for Electronic Circuit Recognition, Signal Analysis and Automated Technical Presentation Generation**

**Team Members:** Piyush Kumar & Alok (Final-Year B.E. ECE)  
**Target Branch:** `main` (`Shekhar938/PPTX_gen` / fork `workJpiyush/PPTX_gen`)  
**Backup Snapshot (Pre-ECE Add-on):** Git tag `v1.0-pre-ece` / branch `backup-pre-ece` / local archive `backups/PPTX_gen_backup_2026-12-01.tar.gz`

> **How to use this document with Atlassian Confluence:**  
> This Markdown file is written cleanly so Alok can read it directly on GitHub **or** import it into Confluence (`Create Page` → `Import` → Markdown) to build a shared team wiki in 1 click.

---

## 1. Chronological Antigravity Development History

This timeline summarizes every major design decision made during development so both team members share 100% context:

| Phase | Milestone | Key Engineering Decision & Outcome |
| :--- | :--- | :--- |
| **Phase 1: Core PPTX Engine** | Direct Python Code Generation (`SlideCanvas`) | Chose LLM-generated Python calls over rigid JSON templates so layouts combine bento grids, timelines, charts, and doodle characters cleanly without overlapping boxes (`generator/slide_builder.py`, `generator/primitives.py`, `generator/theme.py`). |
| **Phase 2: API Resilience & UI** | Multi-Model Fallbacks & Live Status | Resolved Gemini 404/503 errors with exponential backoff and fallback chains (`gemini-3.5-flash`). Replaced blocking spinners with real-time `st.status()` progress updates (`app.py`). |
| **Phase 3: Multi-Provider BYOK** | OpenRouter, OpenAI, Groq & Template Infill | Added `generator/unified_director.py` supporting Google Gemini + OpenAI-compatible endpoints (BYOK — Bring Your Own Key in session memory) and `generator/template_engine.py` for cloning `.pptx` templates from `templates/`. Added `RobustNamespace` to auto-resolve unquoted LLM identifiers. |
| **Phase 4: Vector Asset Expansion** | 2,453 Vector SVGs + Streamlit Cloud Fix | Expanded `assets/` to 38 character poses + 2,415 Lucide SVG icons indexed in `assets/catalog.json`. Added `packages.txt` (`libcairo2`) + graceful shape fallback in `primitives.py` so Streamlit Cloud builds cleanly without Cairo crashes. |
| **Phase 5: ECE Transformation (HOD Review)** | Deterministic ECE Engine + Real Benchmarks | Incorporated HOD's technical recommendations: added `ece_engine/` (OpenCV Circuit Recognition, SciPy Parameter Verification & Bode Plots, FFT/Butterworth DSP, Datasheet Spec Comparison) and `evaluation/run_benchmark.py` with real datasets and Chapter 7 plots. *(ESP32 live hardware acquisition excluded per agreed project scope).* |

---

## 2. Complete System Architecture & Folder Map

```text
PPTX_gen/
├── app.py                              # Streamlit web UI (Multi-Provider + ECE Tabs + PPTX Export)
├── requirements.txt                    # Python dependencies (including opencv-python-headless, scipy, scikit-learn)
├── packages.txt                        # System apt packages for Streamlit Cloud (libcairo2, tesseract-ocr)
│
├── ece_engine/                         # Deterministic Electronics & Communication Engineering Core
│   ├── circuit_vision.py               # OpenCV schematic preprocessing, Hough wires, component classification + OCR
│   ├── circuit_calculator.py           # Analytical ECE formulas (fc, f0, Q, Av) + SciPy Bode plot + claim verifier
│   ├── signal_dsp.py                   # Hann-windowed FFT, sub-bin freq estimation, SNR/THD, Butterworth filters
│   └── datasheet_analyzer.py           # PyMuPDF IC datasheet extraction & comparison matrix builder
│
├── evaluation/                         # Reproducible Chapter 7 Evaluation Suite
│   ├── run_benchmark.py                # Evaluates 36 circuit images + 12 noisy DSP signals + calculator MAPE
│   ├── benchmark_results.json          # Raw verified Precision, Recall, F1, ROC-AUC, MAPE, SNR gains
│   ├── circuit_predictions.csv         # Per-component IoU, confidence, confusion logs
│   ├── dsp_benchmark.csv               # Per-waveform frequency error & SNR improvement logs
│   └── figures/                        # Chapter 7 plots generated directly from CSV/JSON results
│
├── generator/                          # Presentation Synthesis & Rendering Layer
│   ├── unified_director.py             # Multi-provider LLM router + RobustNamespace + verification hook
│   ├── gemini_director.py              # System prompt, multimodal + ECE context fusion (_build_content_prompt)
│   ├── slide_builder.py                # 13 SlideCanvas components + aspect-ratio-preserving plot embedding
│   ├── primitives.py                   # python-pptx shapes, SVG/PNG embedding, crash-proof Cairo fallback
│   ├── template_engine.py              # Existing .pptx template cloning & placeholder infill
│   └── theme.py                        # BW_DOODLE, DARK_MODERN, EXECUTIVE_LIGHT palettes & typography
│
├── parsers/                            # Multimodal Ingestion
│   ├── youtube_parser.py               # Multi-format YouTube transcript extraction
│   └── document_parser.py              # PDF (PyMuPDF), DOCX (python-docx), PPTX ingestion
│
├── assets/                             # 2,453 Vector SVGs + catalog.json
├── templates/                          # Baseline .pptx templates (corporate_clean.pptx, dark_executive.pptx)
├── antigravity_conversation/           # Archived transcripts from earlier report/DOCX sessions
└── docs/                               # Technical documentation & team knowledge base
```

---

## 3. Novelty Comparison vs. Existing Systems

| Dimension | `PPTAgent` / `DOC2PPT` | Proposed ECE Multimodal Framework |
| :--- | :--- | :--- |
| **Input Modalities** | Text / Generic PDFs | **Circuit Diagrams (PNG/JPG) + Signal Waveforms (CSV/WAV) + Datasheets (PDF) + YouTube + Prompts** |
| **Mathematical Accuracy** | Relies on LLM text generation (hallucination risk) | **Deterministic Python/SciPy Engine** computes $f_c, f_0, Q, A_v$, SNR, THD and cross-verifies LLM claims |
| **Engineering Visuals** | Generic stock icons / static slides | **Auto-generated Annotated Schematics, Magnitude/Phase Bode Plots & FFT Spectra** |
| **Datasheet Analysis** | Unstructured summarization | **Structured Parameter Extraction & Side-by-Side Comparison Tables** |
| **Architecture** | Pure API wrapper | **Hybrid Neuro-Symbolic Architecture** (OpenCV + SciPy DSP + LLM Slide Code Generation) |

---

## 4. Verified Experimental Results (`evaluation/benchmark_results.json`)

All metrics below are generated reproducibly by running `python3 evaluation/run_benchmark.py`:

* **Circuit Component Recognition (36 schematics, 96 components across Gaussian noise $\sigma \in \{0, 14, 32, 52\}$):**
  * **Accuracy:** `93.75%` (`100.0%` at $\sigma \le 14$, `87.5%` under heavy noise $\sigma \in \{32, 52\}$)
  * **Weighted Precision:** `100.0%`
  * **Weighted Recall:** `93.75%`
  * **Weighted F1-Score:** `95.83%`
  * **Macro ROC-AUC (OvR):** `0.8750`
* **Deterministic Circuit Parameter Calculator (RC & RLC analytical vs SciPy):**
  * **Mean Absolute Percentage Error (MAPE):** `0.00001%`
* **Signal & Waveform DSP (12 multi-tone noisy signals, 4th-order Butterworth low-pass):**
  * **Mean Frequency Estimation Error:** `0.018 Hz` (via Hann-windowed FFT + parabolic sub-bin interpolation)
  * **Mean SNR Improvement:** `+14.30 dB`

---

## 5. Individual Member Contributions (For Final Project Report & Viva)

| Team Member | Modules & Responsibilities |
| :--- | :--- |
| **Piyush Kumar** | • **Circuit Recognition (`ece_engine/circuit_vision.py`):** OpenCV preprocessing, morphological wire isolation, geometric symbol classification, OCR hooks, and annotated schematic output.<br>• **Datasheet Analyzer (`ece_engine/datasheet_analyzer.py`):** PyMuPDF table/regex parameter extraction and IC specification comparison matrix.<br>• **Frontend & Cloud Deployment (`app.py`, `unified_director.py`):** Streamlit ECE tabs, multi-provider BYOK routing, and Streamlit Cloud deployment. |
| **Alok** | • **DSP & Waveform Engine (`ece_engine/signal_dsp.py`):** Hann-windowed FFT, sub-bin parabolic frequency interpolation, SNR/THD metrics, and Butterworth digital filtering.<br>• **Circuit Verification (`ece_engine/circuit_calculator.py`):** Analytical circuit formulas ($f_c, f_0, Q, A_v$), SciPy Bode plot generation, and technical claim cross-verification.<br>• **Experimental Evaluation (`evaluation/run_benchmark.py`):** Constructing circuit & signal test datasets, computing Precision/Recall/F1/ROC-AUC/Confusion Matrix, and reconciling Chapter 7 figures. |

---

## 6. Quick Developer Setup for Alok

```bash
# 1. Clone the repository
git clone https://github.com/workJpiyush/PPTX_gen.git
cd PPTX_gen

# 2. Install dependencies
python3 -m pip install -r requirements.txt

# 3. Run the ECE benchmark & regenerate Chapter 7 figures
python3 evaluation/run_benchmark.py

# 4. Launch the Streamlit application locally
python3 -m streamlit run app.py
```
