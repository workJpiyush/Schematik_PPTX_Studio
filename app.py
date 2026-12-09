"""
app.py - Multimodal Agentic AI Framework for Electronic Circuit Recognition,
Signal Analysis and Automated Technical Presentation Generation.

Clean 3-step guided interface:
1. Content Inputs (Prompt, YouTube URLs, PDF/DOCX/PPTX documents)
2. Optional ECE Engineering Add-Ons:
   - Circuit Recognition (Hybrid OpenCV DIP + Vision AI) & Parameter Verification
   - Signal & Waveform Analysis (FFT Spectrum & Digital Filtering)
   - Component Datasheet Comparison
3. Automated Technical PPTX Synthesis & Download
"""

import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Project path setup
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

load_dotenv(PROJECT_ROOT / ".env")

from generator.unified_director import UnifiedDirector
from generator.template_engine import list_available_templates
from ece_engine.circuit_vision import analyze_circuit_hybrid, generate_sample_circuit_image
from ece_engine.circuit_calculator import calculate_circuit_parameters
from ece_engine.signal_dsp import analyze_waveform_signal, generate_sample_signal
from ece_engine.datasheet_analyzer import compare_datasheets, create_sample_datasheet_pdfs

# ---------------------------------------------------------------------------
# Page config & Session State
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="ECE Multimodal PPTX Generator",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)

if "ece_work_dir" not in st.session_state:
    st.session_state["ece_work_dir"] = tempfile.mkdtemp(prefix="ece_pptx_")
if "vision_cache" not in st.session_state:
    st.session_state["vision_cache"] = {}
ECE_WORK_DIR = st.session_state["ece_work_dir"]

# ---------------------------------------------------------------------------
# Adaptive Styling
# ---------------------------------------------------------------------------
st.markdown("""
<style>
    .status-pill {
        display: inline-block;
        padding: 4px 12px;
        border-radius: 20px;
        font-size: 13px;
        font-weight: 600;
    }
    .status-success { background: #166534; color: #DCFCE7; }
    .status-error   { background: #991B1B; color: #FEE2E2; }
    .status-info    { background: #1E40AF; color: #DBEAFE; }

    .hero {
        text-align: center;
        padding: 8px 0 16px 0;
    }
    .hero h1 {
        font-size: 1.95rem;
        font-weight: 800;
        margin-bottom: 4px;
    }
    .hero p {
        opacity: 0.82;
        font-size: 1.0rem;
    }
</style>
""", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Sidebar: AI Provider, Model & Style Configuration
# ---------------------------------------------------------------------------
with st.sidebar:
    st.markdown("## ⚙️ AI & Presentation Settings")
    st.markdown("---")

    provider_choice = st.selectbox(
        "🧠 AI Provider",
        options=["Google Gemini", "OpenRouter", "OpenAI", "Groq / Custom"],
        index=0,
        help="Choose which AI service generates your presentation.",
    )

    base_url = None
    if provider_choice == "Google Gemini":
        env_gemini = os.getenv("GEMINI_API_KEY", "")
        api_key = st.text_input(
            "🔑 Gemini API Key",
            value=env_gemini if env_gemini and not env_gemini.startswith("YOUR_") else "",
            type="password",
            help="Free key from https://aistudio.google.com/apikey",
        )
        model_choice = st.selectbox(
            "🤖 Model",
            options=["gemini-3.5-flash", "gemini-3.5-flash-lite", "gemini-3.8-flash"],
            index=0,
        )
    elif provider_choice == "OpenRouter":
        env_or = os.getenv("OPENROUTER_API_KEY", "")
        api_key = st.text_input(
            "🔑 OpenRouter API Key",
            value=env_or if env_or else "",
            type="password",
            help="Key from https://openrouter.ai/keys",
        )
        model_choice = st.selectbox(
            "🤖 Model",
            options=[
                "google/gemini-2.0-flash-001",
                "anthropic/claude-3.5-sonnet",
                "deepseek/deepseek-chat",
                "meta-llama/llama-3.3-70b-instruct",
            ],
            index=0,
            help="Gemini/Claude models support both slide generation and schematic image vision.",
        )
        base_url = "https://openrouter.ai/api/v1"
    elif provider_choice == "OpenAI":
        env_oai = os.getenv("OPENAI_API_KEY", "")
        api_key = st.text_input(
            "🔑 OpenAI API Key",
            value=env_oai if env_oai else "",
            type="password",
        )
        model_choice = st.selectbox("🤖 Model", options=["gpt-4o-mini", "gpt-4o"], index=0)
        base_url = "https://api.openai.com/v1"
    else:
        env_groq = os.getenv("GROQ_API_KEY", "")
        base_url = st.text_input("🌐 Base URL", value="https://api.groq.com/openai/v1")
        api_key = st.text_input("🔑 API Key", value=env_groq if env_groq else "", type="password")
        model_choice = st.text_input("🤖 Model Name", value="llama-3.3-70b-versatile")

    st.markdown("---")
    st.markdown("## 🎨 Slide Design")
    generation_mode = st.radio(
        "Mode",
        options=["Auto-Design Slides (From Scratch)", "Use Existing .pptx Template"],
        index=0,
    )

    if generation_mode.startswith("Auto-Design"):
        theme_choice = st.selectbox(
            "Theme",
            options=["Black & White Doodle", "Dark Modern Tech", "Executive Light"],
            index=0,
        )
        theme_map = {
            "Black & White Doodle": "bw_doodle",
            "Dark Modern Tech": "dark_modern",
            "Executive Light": "executive_light",
        }
        selected_theme = theme_map[theme_choice]
        selected_template_path = None
    else:
        available_templates = list_available_templates()
        template_names = [t["name"] for t in available_templates] + ["Upload Custom .pptx Template..."]
        chosen_tpl_name = st.selectbox("Select Template", options=template_names, index=0)
        if chosen_tpl_name == "Upload Custom .pptx Template...":
            tpl_upload = st.file_uploader("Upload .pptx file", type=["pptx"])
            if tpl_upload:
                tmp_tpl = tempfile.NamedTemporaryFile(delete=False, suffix=".pptx")
                tmp_tpl.write(tpl_upload.getvalue())
                selected_template_path = tmp_tpl.name
            else:
                selected_template_path = None
        else:
            matching = [t for t in available_templates if t["name"] == chosen_tpl_name]
            selected_template_path = matching[0]["path"] if matching else None

    st.markdown("---")
    st.caption("🔒 Keys stay in your active browser session only.")


# ---------------------------------------------------------------------------
# Hero Header
# ---------------------------------------------------------------------------
st.markdown(
    '<div class="hero">'
    '<h1>⚡ ECE Technical Presentation Generator</h1>'
    '<p>Analyze Circuits, Signals & Datasheets — then automatically build your PowerPoint deck</p>'
    '</div>',
    unsafe_allow_html=True,
)


# ---------------------------------------------------------------------------
# STEP 1: Topic, Video & Documents
# ---------------------------------------------------------------------------
st.markdown("### Step 1: Describe Your Topic or Attach Files")
col_left, col_right = st.columns([1, 1], gap="large")

with col_left:
    user_prompt = st.text_area(
        "Presentation Topic / Instructions",
        height=115,
        placeholder=(
            "e.g., Explain this circuit diagram, show the calculated parameters and "
            "Bode/load-line graph, and summarize the key takeaways."
        ),
    )
    youtube_urls = st.text_area(
        "YouTube Video Links (optional, one per line)",
        height=72,
        placeholder="https://youtu.be/fkxw0SrwVkA",
    )

with col_right:
    uploaded_files = st.file_uploader(
        "Reference Documents (optional: PDF, DOCX, PPTX)",
        type=["pdf", "docx", "pptx"],
        accept_multiple_files=True,
    )
    if uploaded_files:
        st.success(f"Attached {len(uploaded_files)} reference document(s): " + ", ".join(f.name for f in uploaded_files))


# ---------------------------------------------------------------------------
# STEP 2: Optional ECE Engineering Analysis Add-Ons
# ---------------------------------------------------------------------------
st.markdown("---")
st.markdown("### Step 2: Add ECE Engineering Analysis (Optional)")
st.caption("Turn on any engineering tool below — its verified results and graphs will automatically be added to your PowerPoint slides.")

ece_data: dict = {}

use_circuit = st.checkbox("🔌 Analyze a Circuit Diagram (Detect Components, Verify Math & Plot Response)", value=False)
if use_circuit:
    with st.container(border=True):
        c1, c2 = st.columns([2, 1])
        c_source = c1.radio(
            "Where is the circuit diagram?",
            options=["Upload my own image (PNG / JPG)", "Try a built-in sample circuit"],
            horizontal=True,
        )
        use_ai_vision = c2.checkbox(
            "Use AI Vision Assist",
            value=True,
            help="Combines OpenCV image processing with AI Vision to read real-world schematic symbols & printed values accurately.",
        )

        circuit_img_path = None
        sample_choice = "auto_detect"

        if c_source == "Try a built-in sample circuit":
            sample_choice = st.selectbox(
                "Choose a sample circuit",
                options=["rc_lowpass", "rlc_resonant", "inverting_opamp"],
                format_func=lambda x: {
                    "rc_lowpass": "RC Low-Pass Filter (R = 10 kΩ, C = 100 nF)",
                    "rlc_resonant": "RLC Series Resonant Circuit (R = 100 Ω, L = 10 mH, C = 100 nF)",
                    "inverting_opamp": "Inverting Op-Amp Amplifier (Rin = 10 kΩ, Rf = 100 kΩ)",
                }[x],
            )
            sample_gen = generate_sample_circuit_image(
                sample_choice,
                output_path=os.path.join(ECE_WORK_DIR, f"input_{sample_choice}.png"),
            )
            circuit_img_path = sample_gen["image_path"]
        else:
            circ_file = st.file_uploader("Upload Circuit Diagram", type=["png", "jpg", "jpeg"], key="circ_upload")
            if circ_file:
                circuit_img_path = os.path.join(ECE_WORK_DIR, circ_file.name)
                with open(circuit_img_path, "wb") as out_f:
                    out_f.write(circ_file.getvalue())

        if circuit_img_path and os.path.exists(circuit_img_path):
            with open(circuit_img_path, "rb") as rf:
                img_hash = hashlib.md5(rf.read()).hexdigest()

            # Check if we also have a fallback Gemini key in env if user's OpenRouter model is text-only
            vis_provider = provider_choice if use_ai_vision else ""
            vis_key = api_key if use_ai_vision else ""
            vis_model = model_choice
            vis_base = base_url
            if use_ai_vision and provider_choice == "OpenRouter" and "deepseek" in model_choice.lower():
                env_g = os.getenv("GEMINI_API_KEY", "")
                if env_g and not env_g.startswith("YOUR_"):
                    vis_provider, vis_key, vis_model, vis_base = "Google Gemini", env_g, "gemini-3.5-flash", None

            cache_key = f"{img_hash}|{c_source}|{sample_choice}|{vis_provider}|{vis_model}|{bool(vis_key)}"
            if cache_key not in st.session_state["vision_cache"]:
                with st.spinner("Analyzing circuit schematic..."):
                    hint = sample_choice if c_source == "Try a built-in sample circuit" else "auto"
                    st.session_state["vision_cache"][cache_key] = analyze_circuit_hybrid(
                        circuit_img_path,
                        output_dir=ECE_WORK_DIR,
                        circuit_hint=hint,
                        provider=vis_provider,
                        api_key=vis_key,
                        model=vis_model,
                        base_url=vis_base,
                    )
            vis_res = st.session_state["vision_cache"][cache_key]

            # Determine best verification math model
            suggested_model = vis_res.get("suggested_calc_model") or ""
            inferred_txt = vis_res.get("circuit_type", "").lower()
            if c_source == "Try a built-in sample circuit":
                default_calc = sample_choice
            elif suggested_model in ("dc_led_circuit", "rc_lowpass", "rc_highpass", "rlc_resonant", "inverting_opamp", "noninverting_opamp", "voltage_divider"):
                default_calc = suggested_model
            elif "led" in inferred_txt or "diode" in inferred_txt:
                default_calc = "dc_led_circuit"
            elif "rlc" in inferred_txt:
                default_calc = "rlc_resonant"
            elif "op-amp" in inferred_txt or "opamp" in inferred_txt:
                default_calc = "inverting_opamp"
            elif "divider" in inferred_txt:
                default_calc = "voltage_divider"
            else:
                default_calc = "rc_lowpass"

            calc_options = [
                "dc_led_circuit", "rc_lowpass", "rc_highpass",
                "rlc_resonant", "inverting_opamp", "noninverting_opamp", "voltage_divider",
            ]
            calc_labels = {
                "dc_led_circuit": "DC LED / Diode Driver (Vs, Vf, R)",
                "rc_lowpass": "RC Low-Pass Filter (R, C)",
                "rc_highpass": "RC High-Pass Filter (R, C)",
                "rlc_resonant": "RLC Series Resonant Circuit (R, L, C)",
                "inverting_opamp": "Inverting Op-Amp Amplifier (Rin, Rf)",
                "noninverting_opamp": "Non-Inverting Op-Amp Amplifier (R1, Rf)",
                "voltage_divider": "Resistive Voltage Divider (R1, R2, Vin)",
            }

            st.info(f"**Detected Circuit:** {vis_res['circuit_type']}  •  **Method:** {vis_res.get('recognition_mode', 'OpenCV DIP')}")

            col_img, col_tbl = st.columns([1.2, 1])
            with col_img:
                st.image(vis_res["annotated_image_path"], caption="Detected Components & Bounding Boxes", use_container_width=True)
            with col_tbl:
                st.markdown("**Identified Components**")
                comps = vis_res.get("components", [])
                if comps:
                    comp_df = pd.DataFrame([
                        {
                            "Part": c["designator"],
                            "Type": c["type"].title(),
                            "Value": c.get("extracted_value") or "—",
                            "Confidence": f"{c['confidence']*100:.0f}%",
                        }
                        for c in comps
                    ])
                    st.dataframe(comp_df, use_container_width=True, hide_index=True)
                else:
                    st.warning("No clear component symbols isolated. Try a higher-contrast white-background schematic or enable AI Vision Assist.")

            # Engineering Calculations & Verification
            sug_params = vis_res.get("suggested_parameters") or {}
            with st.expander("📐 Verify Circuit Parameters & Graph (Click to edit values)", expanded=True):
                active_calc = st.selectbox(
                    "Calculation Formula Model",
                    options=calc_options,
                    index=calc_options.index(default_calc),
                    format_func=lambda x: calc_labels[x],
                )
                p_cols = st.columns(3)
                calc_params = {}
                if active_calc in ("rc_lowpass", "rc_highpass"):
                    calc_params["R"] = p_cols[0].text_input("Resistor R (Ω)", value=str(sug_params.get("R", "10k")))
                    calc_params["C"] = p_cols[1].text_input("Capacitor C (F)", value=str(sug_params.get("C", "100n")))
                elif active_calc == "rlc_resonant":
                    calc_params["R"] = p_cols[0].text_input("Resistor R (Ω)", value=str(sug_params.get("R", "100")))
                    calc_params["L"] = p_cols[1].text_input("Inductor L (H)", value=str(sug_params.get("L", "10m")))
                    calc_params["C"] = p_cols[2].text_input("Capacitor C (F)", value=str(sug_params.get("C", "100n")))
                elif active_calc in ("inverting_opamp", "noninverting_opamp"):
                    calc_params["Rin"] = p_cols[0].text_input("Input Resistor (Ω)", value=str(sug_params.get("Rin", sug_params.get("R1", "10k"))))
                    calc_params["R1"] = calc_params["Rin"]
                    calc_params["Rf"] = p_cols[1].text_input("Feedback Resistor Rf (Ω)", value=str(sug_params.get("Rf", "100k")))
                    calc_params["GBWP"] = p_cols[2].text_input("Op-Amp GBWP (Hz)", value=str(sug_params.get("GBWP", "1M")))
                elif active_calc == "dc_led_circuit":
                    calc_params["Vs"] = p_cols[0].text_input("Battery / Source Vs (V)", value=str(sug_params.get("Vs", "9.0")))
                    calc_params["Vf"] = p_cols[1].text_input("LED Forward Drop Vf (V)", value=str(sug_params.get("Vf", "2.0")))
                    calc_params["R"] = p_cols[2].text_input("Series Resistor R (Ω)", value=str(sug_params.get("R", "220")))
                else:
                    calc_params["R1"] = p_cols[0].text_input("Resistor R1 (Ω)", value=str(sug_params.get("R1", "10k")))
                    calc_params["R2"] = p_cols[1].text_input("Resistor R2 (Ω)", value=str(sug_params.get("R2", "10k")))
                    calc_params["Vin"] = p_cols[2].text_input("Input Voltage Vin (V)", value=str(sug_params.get("Vin", "5.0")))

                calc_res = calculate_circuit_parameters(active_calc, calc_params, output_dir=ECE_WORK_DIR)

                # Show clean metric cards instead of raw JSON
                metrics = calc_res["metrics"]
                display_items = [(k.replace("_", " ").title(), str(v)) for k, v in metrics.items() if "display" in k or "gain" in k or "ma" in k or "mw" in k or "q" in k or "regime" in k]
                if not display_items:
                    display_items = [(k.replace("_", " ").title(), str(v)) for k, v in list(metrics.items())[:4]]
                m_cols = st.columns(min(len(display_items), 4))
                for idx, (lbl_m, val_m) in enumerate(display_items[:4]):
                    m_cols[idx].metric(lbl_m, val_m)

                st.image(calc_res["bode_plot_path"], caption=f"Verified Engineering Curve: {calc_res['circuit_type']}", use_container_width=True)

            ece_data["circuit_vision"] = vis_res
            ece_data["circuit_calc"] = calc_res


use_signal = st.checkbox("📈 Analyze a Signal / Waveform (FFT Spectrum & Noise Filtering)", value=False)
if use_signal:
    with st.container(border=True):
        s_source = st.radio(
            "Signal Data Source",
            options=["Try built-in noisy 50Hz + 600Hz test signal", "Upload my own .csv or .wav file"],
            horizontal=True,
        )
        sig_file_path = None
        if s_source.startswith("Try"):
            sig_gen = generate_sample_signal(
                output_csv_path=os.path.join(ECE_WORK_DIR, "sample_noisy_signal.csv")
            )
            sig_file_path = sig_gen["csv_path"]
        else:
            sig_upload = st.file_uploader("Upload CSV or WAV file", type=["csv", "wav"], key="sig_upload")
            if sig_upload:
                sig_file_path = os.path.join(ECE_WORK_DIR, sig_upload.name)
                with open(sig_file_path, "wb") as sf:
                    sf.write(sig_upload.getvalue())

        if sig_file_path and os.path.exists(sig_file_path):
            d_col1, d_col2, d_col3, d_col4 = st.columns(4)
            dsp_ftype = d_col1.selectbox("Filter Type", ["lowpass", "highpass", "bandpass"], index=0)
            dsp_fc = d_col2.number_input("Cutoff Freq (Hz)", min_value=1.0, max_value=20000.0, value=150.0, step=10.0)
            dsp_fc_high = d_col3.number_input("Upper Cutoff (Hz)", min_value=10.0, max_value=22000.0, value=500.0, step=20.0) if dsp_ftype == "bandpass" else None
            dsp_order = d_col4.slider("Butterworth Order", min_value=2, max_value=8, value=4)

            dsp_res = analyze_waveform_signal(
                sig_file_path,
                filter_type=dsp_ftype,
                cutoff_hz=dsp_fc,
                cutoff_high_hz=dsp_fc_high,
                filter_order=dsp_order,
                output_dir=ECE_WORK_DIR,
            )
            ece_data["signal_dsp"] = dsp_res

            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Peak Signal Frequency", f"{dsp_res['dominant_frequency_filtered_hz']} Hz")
            m2.metric("Raw SNR", f"{dsp_res['snr_raw_db']} dB")
            m3.metric("Filtered SNR", f"{dsp_res['snr_filtered_db']} dB", delta=f"{dsp_res['snr_improvement_db']:+.2f} dB")
            m4.metric("Total Harmonic Distortion", f"{dsp_res['thd_filtered_pct']} %")

            p1, p2 = st.columns(2)
            p1.image(dsp_res["waveform_plot_path"], caption="Time-Domain Waveform (Raw vs Filtered)", use_container_width=True)
            p2.image(dsp_res["fft_plot_path"], caption="Frequency-Domain FFT Spectrum", use_container_width=True)


use_datasheet = st.checkbox("📑 Compare Electronic Component Datasheets (PDF)", value=False)
if use_datasheet:
    with st.container(border=True):
        use_sample_ds = st.checkbox("Use built-in sample datasheets (LM741 vs LM358 Op-Amps)", value=True)
        ds_uploads = st.file_uploader("Upload component PDF datasheets", type=["pdf"], accept_multiple_files=True, key="ds_upload")

        ds_paths, ds_names = [], []
        if use_sample_ds:
            sample_paths = create_sample_datasheet_pdfs(os.path.join(ECE_WORK_DIR, "sample_datasheets"))
            ds_paths.extend(sample_paths)
            ds_names.extend([os.path.basename(p) for p in sample_paths])
        if ds_uploads:
            for df in ds_uploads:
                p = os.path.join(ECE_WORK_DIR, df.name)
                with open(p, "wb") as out_f:
                    out_f.write(df.getvalue())
                ds_paths.append(p)
                ds_names.append(df.name)

        if ds_paths:
            comp_res = compare_datasheets(ds_paths, filenames=ds_names)
            ece_data["datasheet_comparison"] = comp_res
            if comp_res["comparison_rows"]:
                st.dataframe(pd.DataFrame(comp_res["comparison_rows"], columns=comp_res["headers"]), use_container_width=True, hide_index=True)
            else:
                st.warning("PDFs parsed, but standard electrical parameters were not detected automatically.")


# ---------------------------------------------------------------------------
# Optional Asset Library Browser
# ---------------------------------------------------------------------------
with st.expander("🖼️ Browse Icon & Character Graphic Library (2,450+ Vector SVGs)", expanded=False):
    catalog_path = PROJECT_ROOT / "assets" / "catalog.json"
    if catalog_path.exists():
        with open(catalog_path, "r") as cf:
            catalog_data = json.load(cf)
        cat_col1, cat_col2 = st.columns([1, 2])
        with cat_col1:
            categories = ["All Categories", "Character Illustrations"] + sorted(list(catalog_data.get("categories", {}).keys()))
            selected_cat = st.selectbox("Category", categories, index=0)
        with cat_col2:
            search_query = st.text_input("Search Graphics", placeholder="e.g. rocket, brain, server, cloud, chip, battery...")

        if selected_cat == "Character Illustrations":
            items = catalog_data.get("characters", [])
        elif selected_cat == "All Categories":
            items = catalog_data.get("characters", []) + catalog_data.get("icons", [])
        else:
            items = [i for i in catalog_data.get("icons", []) if i.get("category") == selected_cat]

        if search_query:
            sq = search_query.lower().strip()
            items = [i for i in items if sq in i.get("name", "").lower() or sq in i.get("description", "").lower()]

        st.caption(f"Showing {min(len(items), 16)} of {len(items)} matching assets")
        grid_cols = st.columns(4)
        for idx, item in enumerate(items[:16]):
            with grid_cols[idx % 4]:
                st.markdown(f"**`{item['name']}`**")
                st.caption(item.get("description", ""))


# ---------------------------------------------------------------------------
# STEP 3: Generate PowerPoint
# ---------------------------------------------------------------------------
st.markdown("---")
st.markdown("### Step 3: Build & Download Presentation")
_, gen_col, _ = st.columns([1, 2, 1])
with gen_col:
    generate_btn = st.button(
        "🚀  Generate PowerPoint Presentation (.pptx)",
        type="primary",
        use_container_width=True,
        disabled=not api_key,
    )

if not api_key:
    st.info(f"👈 Enter your {provider_choice} API key in the sidebar to enable PowerPoint generation.")

if generate_btn and api_key:
    has_youtube = bool(youtube_urls and youtube_urls.strip())
    has_docs = bool(uploaded_files)
    has_prompt = bool(user_prompt and user_prompt.strip())
    has_ece = bool(ece_data)

    if not has_youtube and not has_docs and not has_prompt and not has_ece:
        st.error("Please enter a prompt, attach a document/YouTube link, or enable an ECE analysis module above.")
        st.stop()

    if generation_mode.startswith("Use Existing") and not selected_template_path:
        st.error("Please choose or upload a .pptx template.")
        st.stop()

    with st.status("🚀 Building your presentation...", expanded=True) as status_box:
        youtube_data = []
        if has_youtube:
            status_box.write("🎬 Extracting YouTube transcripts...")
            from parsers.youtube_parser import extract_youtube_transcript
            for url in [u.strip() for u in youtube_urls.strip().split("\n") if u.strip()]:
                try:
                    yt_res = extract_youtube_transcript(url)
                    youtube_data.append(yt_res)
                    status_box.write(f"  ✅ {yt_res.get('title', 'Video')}")
                except Exception as e:
                    status_box.write(f"  ⚠️ Skipped {url}: {e}")

        document_data = []
        if has_docs:
            status_box.write("📄 Parsing attached documents...")
            from parsers.document_parser import parse_document
            for uploaded_file in uploaded_files:
                suffix = Path(uploaded_file.name).suffix
                with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                    tmp.write(uploaded_file.getvalue())
                    tmp_path = tmp.name
                try:
                    doc_res = parse_document(tmp_path)
                    doc_res["filename"] = uploaded_file.name
                    document_data.append(doc_res)
                    status_box.write(f"  ✅ {uploaded_file.name}")
                except Exception as e:
                    status_box.write(f"  ⚠️ Could not parse {uploaded_file.name}: {e}")
                finally:
                    if os.path.exists(tmp_path):
                        os.unlink(tmp_path)

        if has_ece:
            status_box.write("⚡ Embedding verified ECE graphs & engineering calculations...")

        status_box.write(f"🧠 Designing slides with {provider_choice} ({model_choice})...")
        director = UnifiedDirector(
            provider=provider_choice,
            api_key=api_key,
            model=model_choice,
            base_url=base_url,
        )
        output_dir = tempfile.mkdtemp()
        output_path = os.path.join(output_dir, "ece_presentation.pptx")

        def on_status_update(message: str):
            status_box.write(f"  {message}")

        default_prompt = (
            "Create a clean, comprehensive ECE technical presentation including all analyzed "
            "circuit images, calculated parameters, Bode/load-line/FFT graphs, and datasheet comparison tables."
        )

        if generation_mode.startswith("Auto-Design"):
            result = director.generate_procedural_slides(
                user_prompt=user_prompt or default_prompt,
                youtube_data=youtube_data or None,
                document_data=document_data or None,
                theme=selected_theme,
                output_path=output_path,
                status_callback=on_status_update,
                ece_data=ece_data or None,
            )
        else:
            result = director.generate_template_slides(
                template_path=selected_template_path,
                user_prompt=user_prompt or default_prompt,
                youtube_data=youtube_data or None,
                document_data=document_data or None,
                output_path=output_path,
                status_callback=on_status_update,
                ece_data=ece_data or None,
            )

        if result["success"]:
            status_box.update(label=f"🎉 Done! {result['slide_count']} slides ready", state="complete", expanded=False)
        else:
            status_box.update(label="❌ Generation Failed", state="error", expanded=True)

    if result["success"]:
        st.markdown("---")
        col_info, col_dl = st.columns([2, 1])
        with col_info:
            st.markdown(f'<span class="status-pill status-success">READY</span> &nbsp; **{result["slide_count"]} slides created**', unsafe_allow_html=True)
            if result.get("verification"):
                v = result["verification"]
                if v["verified"]:
                    st.success("🔬 Verified: Slide engineering calculations match deterministic SciPy outputs.")
                else:
                    st.warning(f"⚠️ Math Check: {'; '.join(v['discrepancies'])}")
        with col_dl:
            with open(result["output_path"], "rb") as f:
                st.download_button(
                    label="⬇️ Download PowerPoint (.pptx)",
                    data=f.read(),
                    file_name="ece_technical_presentation.pptx",
                    mime="application/vnd.openxmlformats-officedocument.presentationml.presentation",
                    type="primary",
                    use_container_width=True,
                )
        if result.get("code"):
            with st.expander("🔍 View Generated Python Slide Code", expanded=False):
                st.code(result["code"], language="python")
    else:
        st.error(f"Error: {result.get('error', 'Unknown error')}")
