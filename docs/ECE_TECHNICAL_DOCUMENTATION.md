# ⚡ ECE Technical Architecture & API Reference

Detailed technical reference for the deterministic ECE algorithms in `ece_engine/` and their integration with the PPTX presentation builder.

---

## 1. Circuit Diagram Recognition (`ece_engine/circuit_vision.py`)

### Algorithm Pipeline
1. **Resolution & Polarity Normalization:** Resizes input images whose width is outside `[600, 1600]` px to `960 px` width while preserving aspect ratio; auto-inverts dark-mode schematics so traces are always dark-on-light.
2. **Edge-Preserving Denoising & Binarization:**
   * `cv2.bilateralFilter(gray, d=5, sigmaColor=45, sigmaSpace=45)` suppresses paper/scan noise while keeping wire edges sharp.
   * `cv2.adaptiveThreshold(..., blockSize=19, C=18)` + `cv2.medianBlur(binary, 3)` cleanly removes background speckle noise even at high Gaussian noise ($\sigma = 52$).
3. **Wire Extraction & Suppression:**
   * Probabilistic Hough Transform (`cv2.HoughLinesP`) counts routing wire segments.
   * Directional morphological opening (`horiz_kernel`, `vert_kernel`) isolates long bus wires without erasing capacitor plates (`~64 px`) or Op-Amp vertical edges.
4. **Text vs. Component Separation:** Contours composed of small disjoint character strokes (`max_sub_span < 42 px`) are filtered out as annotation text before symbol classification.
5. **Geometric & 1D Projection Classification:**
   * **Op-Amp (`opamp`):** Large convex hull area, `3–4` polygon vertices, and strong horizontal taper ratio between base and tip.
   * **Capacitor (`capacitor`):** Two parallel plate contours separated by a clean empty air gap along the perpendicular projection profile; bounding box is tightened around plates to strip stub lead wires.
   * **Resistor (`resistor`):** High-frequency symmetric zero-crossings along the detrended centerline centroid (`half_asymmetry < 0.26`).
   * **Inductor (`inductor`):** Periodic arched loops bulging predominantly to one side of the baseline (`half_asymmetry >= 0.28`).
6. **Optional OCR (`pytesseract`):** Extracts engineering values (`10kΩ`, `100nF`, `10mH`) when `tesseract-ocr` is installed on the host OS.

---

## 2. Deterministic Circuit Calculator & Verification (`ece_engine/circuit_calculator.py`)

### Supported Topologies & Exact Equations

| Topology Key | Governing Equations | Generated Figure |
| :--- | :--- | :--- |
| `rc_lowpass` | $f_c = \frac{1}{2\pi RC}$, $\tau = RC$, $H(s) = \frac{1}{1 + sRC}$ | Magnitude + Phase Bode plot marking $-3\text{ dB}$ $f_c$ |
| `rc_highpass` | $f_c = \frac{1}{2\pi RC}$, $H(s) = \frac{sRC}{1 + sRC}$ | Magnitude + Phase Bode plot marking $-3\text{ dB}$ $f_c$ |
| `rlc_resonant` | $f_0 = \frac{1}{2\pi\sqrt{LC}}$, $Q = \frac{1}{R}\sqrt{\frac{L}{C}}$, $BW = \frac{f_0}{Q}$, $\zeta = \frac{R}{2}\sqrt{\frac{C}{L}}$ | Bandpass resonance Bode plot marking $f_0$ |
| `inverting_opamp` | $A_v = -\frac{R_f}{R_{in}}$, $G_{\text{dB}} = 20\log_{10}|A_v|$, $f_{-3\text{dB}} = \frac{\text{GBWP}}{1 + |A_v|}$ | Closed-loop Op-Amp Bode response |
| `noninverting_opamp` | $A_v = 1 + \frac{R_f}{R_1}$, $G_{\text{dB}} = 20\log_{10}(A_v)$, $f_{-3\text{dB}} = \frac{\text{GBWP}}{A_v}$ | Closed-loop Op-Amp Bode response |
| `voltage_divider` | $V_{out} = V_{in}\frac{R_2}{R_1+R_2}$, $R_{th} = \frac{R_1 R_2}{R_1+R_2}$ | Linear $V_{out}$ vs $V_{in}$ sweep curve |

### Technical Verification Hook (`verify_circuit_claims`)
After the LLM synthesizes Python slide code, `UnifiedDirector.generate_procedural_slides()` scans the generated code for numerical frequency (`Hz/kHz/MHz`) and voltage gain (`V/V`) claims and checks them against deterministic outputs within a $5\%$ rounding tolerance.

---

## 3. Signal & Waveform DSP (`ece_engine/signal_dsp.py`)

1. **Ingestion:** Supports 1- or 2-column `.csv` oscilloscope exports, `.wav` PCM audio (`scipy.io.wavfile`), and a built-in synthetic multi-tone + AWGN generator (`generate_sample_signal`).
2. **Spectral Estimation:**
   * Mean-subtracted **Hann-windowed Real FFT** (`scipy.fft.rfft`, `rfftfreq`) with coherent gain compensation.
   * **Parabolic Sub-Bin Peak Interpolation** refines peak frequency estimates beyond the raw $f_s / N$ bin resolution (achieving `0.018 Hz` mean error across 12 test waveforms).
3. **Quality Metrics:** Computes single-tone **SNR (dB)** and harmonic **THD (%)** (2nd–5th harmonics).
4. **Digital Filtering:** Designs an $N$-th order **Butterworth IIR filter** in Second-Order Sections (`scipy.signal.butter(..., output='sos')`) and applies zero-phase forward-backward filtering (`scipy.signal.sosfiltfilt`) to prevent phase distortion.

---

## 4. Electronic Datasheet Analyzer (`ece_engine/datasheet_analyzer.py`)

1. Reuses `parsers.document_parser.parse_pdf()` (`PyMuPDF`) to extract full text and structured tables.
2. Parses key electrical parameters: `Supply Voltage`, `Input Offset Voltage`, `Slew Rate`, `Gain-Bandwidth (GBWP)`, `Supply Current`, `Input Bias Current`, `CMRR`, `Operating Temp Range`, and `Package`.
3. Produces a unified side-by-side comparison matrix (`headers`, `comparison_rows`) consumed directly by `SlideCanvas.add_table()` and Streamlit's `st.dataframe()`.
