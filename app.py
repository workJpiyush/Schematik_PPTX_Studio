"""
app.py - Schematik × PresentX Studio (Streamlit Cloud Main Entrypoint).

Combines a Schematik.io-inspired warm paper-grid blueprint UI with:
- Separate BYOK API 1 (Presentation & Text LLM) and API 2 (PCB Semantics & Diagram VLM / Image)
- Prompt -> Diagram PDF / Image -> 2-Layer PCB Semantic Designer & KiCad Export
- Hybrid OpenCV + Vision AI Circuit Recognition & SciPy Parameter Verification
- Hann-Windowed FFT & Zero-Phase Butterworth Signal DSP
- PyMuPDF Electronic Component Datasheet Comparison Matrix
- Editable Native PowerPoint (.pptx) Synthesis via UnifiedDirector
"""

from __future__ import annotations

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

from ece_engine.circuit_calculator import calculate_circuit_parameters
from ece_engine.circuit_vision import analyze_circuit_hybrid, generate_sample_circuit_image
from ece_engine.datasheet_analyzer import compare_datasheets, create_sample_datasheet_pdfs
from ece_engine.pcb_semantic_designer import design_pcb_from_requirement
from ece_engine.signal_dsp import analyze_waveform_signal, generate_sample_signal
from generator.template_engine import list_available_templates
from generator.unified_director import UnifiedDirector
from parsers.document_parser import parse_document
from parsers.youtube_parser import extract_youtube_transcript

# ---------------------------------------------------------------------------
# Page Config & Session State
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="Schematik × PresentX — Hardware, PCB & PPTX Studio",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)

if "work_dir" not in st.session_state:
    st.session_state["work_dir"] = tempfile.mkdtemp(prefix="sx_streamlit_")
if "ece_session" not in st.session_state:
    st.session_state["ece_session"] = {}
if "vision_cache" not in st.session_state:
    st.session_state["vision_cache"] = {}
WORK_DIR = st.session_state["work_dir"]

# ---------------------------------------------------------------------------
# Schematik.io Warm Paper-Grid Aesthetic + Mobile/Desktop Responsive CSS
# ---------------------------------------------------------------------------
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@700;800&family=DM+Mono:wght@400;500&family=Inter:wght@400;500;600;700&display=swap');

.stApp {
    background-color: #F6F2EA;
    background-image:
        linear-gradient(to right, rgba(12, 10, 9, 0.05) 1px, transparent 1px),
        linear-gradient(to bottom, rgba(12, 10, 9, 0.05) 1px, transparent 1px);
    background-size: 24px 24px;
    font-family: 'Inter', sans-serif;
    color: #0C0A09;
}

section[data-testid="stSidebar"] {
    background-color: #FAF7F0;
    border-right: 1px solid rgba(12, 10, 9, 0.14);
}

/* Color-blocked Hero Banner */
.sx-hero-card {
    background: #FFFFFF;
    border: 1px solid rgba(12, 10, 9, 0.14);
    border-radius: 12px;
    padding: 18px 20px;
    margin-bottom: 14px;
    box-shadow: 0 8px 24px rgba(12, 10, 9, 0.05);
}
.sx-eyebrow {
    font-family: 'DM Mono', monospace;
    font-size: 11px;
    letter-spacing: 0.07em;
    color: #78716C;
    text-transform: uppercase;
    margin-bottom: 8px;
}
.sx-blocks {
    display: flex;
    flex-wrap: wrap;
    gap: 7px;
    align-items: center;
    margin-bottom: 10px;
}
.sx-word {
    font-family: 'Barlow Condensed', sans-serif;
    font-weight: 800;
    font-size: clamp(24px, 3vw, 36px);
    line-height: 0.95;
    padding: 4px 10px;
    text-transform: uppercase;
}
.sx-blue   { background: #60A5FA; color: #0C0A09; }
.sx-lime   { background: #BEF264; color: #134E4A; }
.sx-orange { background: #FB923C; color: #0C0A09; }
.sx-sub {
    margin: 0;
    color: #44403C;
    font-size: 14px;
}

.sx-pipeline-box {
    background: #FFFFFF;
    border: 1px solid rgba(12, 10, 9, 0.14);
    border-radius: 12px;
    padding: 14px 16px;
    margin-bottom: 14px;
}
.sx-stage-row {
    display: flex;
    align-items: center;
    gap: 10px;
    background: #F6F2EA;
    border: 1px solid rgba(12, 10, 9, 0.11);
    border-radius: 8px;
    padding: 7px 10px;
    margin-top: 6px;
    font-size: 12.5px;
}
.sx-num {
    font-family: 'DM Mono', monospace;
    font-weight: 700;
    font-size: 11px;
    padding: 2px 7px;
    border-radius: 4px;
}

/* Yellow Schematik Primary CTA */
div.stButton > button[kind="primary"] {
    background: #FDE047 !important;
    color: #0C0A09 !important;
    border: 1px solid #FACC15 !important;
    font-weight: 700 !important;
    border-radius: 8px !important;
}
div.stButton > button[kind="primary"]:hover {
    opacity: 0.92;
}

/* API Section Badges */
.api-badge-dark {
    display: inline-block;
    font-family: 'DM Mono', monospace;
    font-size: 11px;
    background: #0C0A09;
    color: #FFFFFF;
    padding: 3px 8px;
    border-radius: 4px;
    margin-bottom: 6px;
}
.api-badge-orange {
    display: inline-block;
    font-family: 'DM Mono', monospace;
    font-size: 11px;
    background: #FB923C;
    color: #0C0A09;
    font-weight: 600;
    padding: 3px 8px;
    border-radius: 4px;
    margin-bottom: 6px;
}
.erc-pill {
    padding: 7px 10px;
    border-radius: 7px;
    background: #F0FDF4;
    border: 1px solid #BBF7D0;
    color: #14532D;
    font-size: 12.5px;
    margin-bottom: 6px;
}
</style>
""", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _resolve_secret(env_name: str) -> str:
    val = os.getenv(env_name, "").strip()
    if val:
        return val
    try:
        return str(st.secrets.get(env_name, "")).strip()
    except Exception:
        return ""


def _resolve_key(user_key: str, provider: str) -> str:
    cleaned = (user_key or "").strip()
    if cleaned:
        return cleaned
    if "Gemini" in provider:
        return _resolve_secret("GEMINI_API_KEY")
    if "OpenRouter" in provider:
        return _resolve_secret("OPENROUTER_API_KEY")
    if "OpenAI" in provider:
        return _resolve_secret("OPENAI_API_KEY")
    if "Anthropic" in provider:
        return _resolve_secret("ANTHROPIC_API_KEY")
    if "Groq" in provider:
        return _resolve_secret("GROQ_API_KEY")
    return ""


def _provider_base_url(provider: str) -> str | None:
    if "OpenRouter" in provider:
        return "https://openrouter.ai/api/v1"
    if "OpenAI" in provider:
        return "https://api.openai.com/v1"
    if "Groq" in provider:
        return "https://api.groq.com/openai/v1"
    return None


def _render_interactive_svg_html(board_data: dict, show_fcu: bool, show_bcu: bool, show_pads: bool, show_silk: bool) -> str:
    bw = board_data["board_width_mm"]
    bh = board_data["board_height_mm"]
    pad = 6
    elems = [f'<rect x="0" y="0" width="{bw}" height="{bh}" rx="2" fill="#064E3B" stroke="#FACC15" stroke-width="0.6"/>']
    for hx, hy in board_data.get("mounting_holes", []):
        sy = bh - hy
        elems.append(f'<circle cx="{hx}" cy="{sy}" r="1.9" fill="#F59E0B"/>')
        elems.append(f'<circle cx="{hx}" cy="{sy}" r="1.2" fill="#0B1120"/>')
    if show_bcu:
        for tr in board_data.get("traces", []):
            if tr.get("layer") == "B.Cu":
                pts = " ".join(f"{x},{(bh - y):.2f}" for x, y in tr["points"])
                w = max(0.45, tr.get("width_mm", 0.25))
                elems.append(f'<polyline points="{pts}" fill="none" stroke="#3B82F6" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round" opacity="0.9"><title>{tr["net"]} (B.Cu)</title></polyline>')
    if show_fcu:
        for tr in board_data.get("traces", []):
            if tr.get("layer") != "B.Cu":
                pts = " ".join(f"{x},{(bh - y):.2f}" for x, y in tr["points"])
                w = max(0.5, tr.get("width_mm", 0.25))
                elems.append(f'<polyline points="{pts}" fill="none" stroke="#EF4444" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round" opacity="0.95"><title>{tr["net"]} (F.Cu)</title></polyline>')
    for c in board_data.get("components", []):
        x = c["cx_mm"] - c["w_mm"] / 2.0
        y = bh - c["cy_mm"] - c["h_mm"] / 2.0
        if show_silk:
            elems.append(f'<rect x="{x:.2f}" y="{y:.2f}" width="{c["w_mm"]}" height="{c["h_mm"]}" fill="rgba(15,23,42,0.75)" stroke="#F8FAFC" stroke-width="0.35"><title>{c["ref"]}: {c["part"]} ({c["value"]})</title></rect>')
            elems.append(f'<text x="{c["cx_mm"]}" y="{(bh - c["cy_mm"] + 0.8):.2f}" fill="#F8FAFC" font-size="2.3" font-family="monospace" font-weight="700" text-anchor="middle">{c["ref"]}</text>')
        if show_pads:
            for px, py in c.get("pads", []):
                elems.append(f'<rect x="{(px - 0.55):.2f}" y="{(bh - py - 0.42):.2f}" width="1.1" height="0.84" fill="#F59E0B" rx="0.15"/>')
    if show_pads:
        for v in board_data.get("vias", []):
            vy = bh - v["y_mm"]
            elems.append(f'<circle cx="{v["x_mm"]}" cy="{vy}" r="0.65" fill="#F59E0B"/>')
            elems.append(f'<circle cx="{v["x_mm"]}" cy="{vy}" r="0.25" fill="#0B1120"/>')
    return (
        f'<div style="background:#0B1120;padding:10px;border-radius:10px;border:1px solid #1E293B">'
        f'<svg viewBox="{-pad} {-pad} {bw + pad * 2} {bh + pad * 2}" style="width:100%;height:auto;display:block">'
        + "".join(elems)
        + "</svg></div>"
    )


# ---------------------------------------------------------------------------
# Sidebar: Dual Separate BYOK API Configurations
# ---------------------------------------------------------------------------
with st.sidebar:
    st.markdown("## ⚙️ Dual API & Studio Settings")
    st.caption("Presentation LLMs and PCB Semantic Vision/Image VLMs use separate BYOK key slots.")

    # API 1: Presentation & Text LLM
    st.markdown('<span class="api-badge-dark">API 1 · PRESENTATION & TEXT LLM</span>', unsafe_allow_html=True)
    llm_provider = st.selectbox(
        "LLM Provider (PPTX)",
        options=["Google Gemini", "OpenRouter", "OpenAI", "Groq / Custom"],
        index=0,
        key="llm_provider_sel",
    )
    llm_models = {
        "Google Gemini": ["gemini-3.8-flash", "gemini-3.5-flash", "gemini-3.5-flash-lite", "gemini-3.1-pro-preview"],
        "OpenRouter": ["deepseek/deepseek-chat", "anthropic/claude-sonnet-4-6", "meta-llama/llama-3.3-70b-instruct", "google/gemini-3.8-flash"],
        "OpenAI": ["gpt-4o-mini", "gpt-4o", "gpt-4.1"],
        "Groq / Custom": ["llama-3.3-70b-versatile", "mixtral-8x7b-32768"],
    }
    llm_model_choice = st.selectbox("LLM Model", options=llm_models[llm_provider], key="llm_model_sel")
    llm_custom_model = st.text_input("Custom LLM Model ID (optional)", key="llm_custom")
    llm_model = llm_custom_model.strip() or llm_model_choice
    llm_key_input = st.text_input("Presentation LLM API Key", type="password", placeholder="Paste LLM key (session only)", key="llm_key_box")
    effective_llm_key = _resolve_key(llm_key_input, llm_provider)
    if llm_key_input.strip():
        st.success("API 1: Session BYOK ready")
    elif effective_llm_key:
        st.info("API 1: Using server Secrets/.env")
    else:
        st.warning("API 1: Enter key for PPTX generation")

    st.markdown("---")

    # API 2: PCB Semantic & Diagram VLM / Image Model
    st.markdown('<span class="api-badge-orange">API 2 · PCB SEMANTIC VLM / IMAGE</span>', unsafe_allow_html=True)
    vlm_provider = st.selectbox(
        "VLM / Image Provider",
        options=[
            "Offline Deterministic",
            "Google Gemini (Image & Vision)",
            "OpenAI (GPT Image & Vision)",
            "Anthropic (Claude Vision)",
            "OpenRouter (Multi-VLM)",
        ],
        index=0,
        key="vlm_provider_sel",
    )
    vlm_models = {
        "Offline Deterministic": ["deterministic-opencv-ece"],
        "Google Gemini (Image & Vision)": [
            "gemini-3.1-flash-image",
            "gemini-3-pro-image",
            "gemini-3.1-flash-lite-image",
            "gemini-3.8-flash",
        ],
        "OpenAI (GPT Image & Vision)": ["gpt-image-1", "gpt-4o", "gpt-4.1"],
        "Anthropic (Claude Vision)": ["claude-sonnet-4-6", "claude-3-7-sonnet-latest", "claude-3-5-sonnet-latest"],
        "OpenRouter (Multi-VLM)": ["google/gemini-3.1-flash-image", "anthropic/claude-sonnet-4-6", "openai/gpt-4o"],
    }
    vlm_model_choice = st.selectbox("VLM / Image Model", options=vlm_models[vlm_provider], key="vlm_model_sel")
    vlm_custom_model = st.text_input("Custom VLM Model ID (optional)", key="vlm_custom")
    vlm_model = vlm_custom_model.strip() or vlm_model_choice
    vlm_key_input = st.text_input(
        "Semantic VLM / Image API Key",
        type="password",
        placeholder="Paste Gemini Image / OpenAI / Claude key",
        key="vlm_key_box",
        disabled=vlm_provider.startswith("Offline"),
    )
    effective_vlm_key = "" if vlm_provider.startswith("Offline") else _resolve_key(vlm_key_input, vlm_provider)
    if vlm_provider.startswith("Offline"):
        st.success("API 2: Offline ECE Engine Ready")
    elif vlm_key_input.strip():
        st.success("API 2: Session VLM BYOK ready")
    elif effective_vlm_key:
        st.info("API 2: Using server Secrets/.env")
    else:
        st.caption("API 2: Will fall back to Offline ECE if blank")


# ---------------------------------------------------------------------------
# Top 1-Look Hero + Output Pipeline Overview
# ---------------------------------------------------------------------------
col_hero_l, col_hero_r = st.columns([1.22, 0.78], gap="medium")

with col_hero_l:
    st.markdown("""
    <div class="sx-hero-card">
      <div class="sx-eyebrow">SCHEMATIK × PRESENTX · HARDWARE SEMANTICS &amp; PPTX STUDIO</div>
      <div class="sx-blocks">
        <span class="sx-word sx-blue">DESIGN</span>
        <span class="sx-word sx-lime">CIRCUITS &amp; PCBS</span>
        <span class="sx-word sx-orange">TO SLIDES</span>
      </div>
      <p class="sx-sub">
        Convert any hardware brief, circuit schematic, oscilloscope waveform, or IC datasheet into a verified
        <strong>Schematic Diagram PDF</strong>, <strong>2-Layer FR-4 PCB layout</strong>, and <strong>editable PowerPoint (.pptx)</strong>.
      </p>
    </div>
    """, unsafe_allow_html=True)

with col_hero_r:
    st.markdown("""
    <div class="sx-pipeline-box">
      <div class="sx-eyebrow">3-STAGE OUTPUT PIPELINE</div>
      <div class="sx-stage-row"><span class="sx-num sx-blue">01</span><span><strong>Diagram PDF</strong> — Vector schematic, BOM, netlist &amp; ERC</span></div>
      <div class="sx-stage-row"><span class="sx-num sx-lime">02</span><span><strong>2-Layer PCB</strong> — Footprints, F.Cu/B.Cu traces &amp; .kicad_pcb</span></div>
      <div class="sx-stage-row"><span class="sx-num sx-orange">03</span><span><strong>Editable PPTX</strong> — SciPy-verified diagrams &amp; slides</span></div>
    </div>
    """, unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# Main Workbench Tabs
# ---------------------------------------------------------------------------
tab_pcb, tab_circuit, tab_dsp, tab_datasheet, tab_pptx, tab_assets = st.tabs([
    "⚡ PCB Design Semantics",
    "🔬 Circuit Vision & Bode",
    "📡 Signal & DSP",
    "📑 Datasheet Matrix",
    "📊 PPTX Slide Studio",
    "🎨 2,450+ SVG Assets",
])

# ===========================================================================
# TAB 1: PCB DESIGN SEMANTICS (Prompt -> Diagram PDF -> 2-Layer PCB Layout)
# ===========================================================================
with tab_pcb:
    st.markdown("### Prompt → Schematic Diagram PDF → 2-Layer PCB Board Design")
    q_c1, q_c2 = st.columns(2)
    with q_c1:
        if st.button("⚡ Load Starter: ESP32-S3 IoT Sensor PCB", use_container_width=True):
            st.session_state["pcb_prompt_text"] = (
                "Design an ESP32-S3 IoT environmental monitor PCB with BME280 I2C sensor, "
                "0.96-inch OLED header, USB Type-C 5V-to-3.3V AMS1117 LDO, reverse polarity diode, "
                "reset switch, and status LED."
            )
    with q_c2:
        if st.button("🔌 Load Starter: STM32 Buck + MOSFET Driver PCB", use_container_width=True):
            st.session_state["pcb_prompt_text"] = (
                "Design a 24V-to-5V buck converter MOSFET motor driver PCB controlled by STM32 MCU "
                "with gate resistor, flyback protection, debug UART header, and power indicator LED."
            )

    left_rail, right_canvas = st.columns([0.92, 1.38], gap="medium")
    with left_rail:
        pcb_prompt = st.text_area(
            "Hardware & PCB Requirement Prompt",
            value=st.session_state.get(
                "pcb_prompt_text",
                "Design an ESP32-S3 IoT environmental monitor PCB with BME280 I2C sensor, 0.96-inch OLED header, USB Type-C 5V-to-3.3V AMS1117 LDO, reverse polarity diode, reset switch, and status LED.",
            ),
            height=130,
            key="pcb_prompt_input",
        )
        pcb_spec_file = st.file_uploader(
            "Optional Spec PDF / DOCX / TXT / Reference Image",
            type=["pdf", "docx", "txt", "png", "jpg", "jpeg"],
            key="pcb_spec_upload",
        )
        run_pcb_btn = st.button("⚡ Generate Diagram PDF & PCB Design", type="primary", use_container_width=True)

        if run_pcb_btn:
            ref_path = None
            if pcb_spec_file is not None:
                ref_path = os.path.join(WORK_DIR, f"pcb_spec_{pcb_spec_file.name}")
                with open(ref_path, "wb") as f:
                    f.write(pcb_spec_file.getvalue())
            with st.spinner(f"Synthesizing Schematic Diagram PDF & 2-Layer PCB via {vlm_provider}..."):
                pcb_res = design_pcb_from_requirement(
                    requirement_prompt=pcb_prompt,
                    reference_file_path=ref_path,
                    vlm_provider=vlm_provider,
                    vlm_model=vlm_model,
                    vlm_api_key=effective_vlm_key,
                    vlm_base_url=_provider_base_url(vlm_provider),
                    output_dir=WORK_DIR,
                )
            st.session_state["pcb_result"] = pcb_res
            st.session_state["ece_session"]["pcb_design"] = pcb_res
            st.success(f"Done ({pcb_res['model_used']}) — attached to PPTX session!")

        if st.session_state.get("pcb_result"):
            res = st.session_state["pcb_result"]
            drc = res["drc_summary"]
            m1, m2 = st.columns(2)
            m1.metric("Board Size", drc["board_size_mm"])
            m2.metric("Components / Nets", f"{drc['component_count']} / {drc['net_count']}")
            m3, m4 = st.columns(2)
            m3.metric("Power Trace", f"{drc['power_trace_mm']} mm")
            m4.metric("Vias / Clearance", f"{drc['via_count']} / {drc['min_clearance_mm']} mm")

            arts = res["artifacts"]
            if arts.get("diagram_pdf") and os.path.exists(arts["diagram_pdf"]):
                with open(arts["diagram_pdf"], "rb") as f:
                    st.download_button("📄 Download Diagram PDF", f.read(), "schematic_diagram.pdf", "application/pdf", use_container_width=True)
            if arts.get("pcb_package_pdf") and os.path.exists(arts["pcb_package_pdf"]):
                with open(arts["pcb_package_pdf"], "rb") as f:
                    st.download_button("📘 Download Full 3-Sheet PCB PDF", f.read(), "pcb_design_package.pdf", "application/pdf", use_container_width=True)
            if arts.get("kicad_pcb") and os.path.exists(arts["kicad_pcb"]):
                with open(arts["kicad_pcb"], "rb") as f:
                    st.download_button("🧩 Download KiCad (.kicad_pcb)", f.read(), "board.kicad_pcb", "text/plain", use_container_width=True)
            if arts.get("semantics_json") and os.path.exists(arts["semantics_json"]):
                with open(arts["semantics_json"], "rb") as f:
                    st.download_button("{ } Download Netlist JSON", f.read(), "pcb_semantics.json", "application/json", use_container_width=True)

    with right_canvas:
        res = st.session_state.get("pcb_result")
        if not res:
            st.info("Click **Generate Diagram PDF & PCB Design** on the left to inspect your Schematic PDF, interactive 2-Layer PCB copper/silkscreen layers, BOM, and netlist.")
        else:
            sub_board, sub_diag, sub_bom = st.tabs(["🟢 2-Layer PCB Board", "📄 Schematic & AI Diagram", "📋 BOM, Netlist & ERC"])
            arts = res["artifacts"]

            with sub_board:
                lc1, lc2, lc3, lc4 = st.columns(4)
                s_fcu = lc1.checkbox("Top Cu (Red)", value=True)
                s_bcu = lc2.checkbox("Bottom Cu (Blue)", value=True)
                s_pads = lc3.checkbox("Pads & Vias", value=True)
                s_silk = lc4.checkbox("Silkscreen", value=True)
                st.markdown(_render_interactive_svg_html(res["board_svg_data"], s_fcu, s_bcu, s_pads, s_silk), unsafe_allow_html=True)
                if arts.get("pcb_layout_png") and os.path.exists(arts["pcb_layout_png"]):
                    st.image(arts["pcb_layout_png"], caption="Rendered 2-Layer FR-4 PCB Layout", use_container_width=True)

            with sub_diag:
                if arts.get("schematic_png") and os.path.exists(arts["schematic_png"]):
                    st.image(arts["schematic_png"], caption="Verified Engineering Schematic & Net Map", use_container_width=True)
                if arts.get("ai_diagram_png") and os.path.exists(arts["ai_diagram_png"]):
                    st.image(arts["ai_diagram_png"], caption=f"AI VLM Diagram ({res.get('ai_image_status', '')})", use_container_width=True)

            with sub_bom:
                for erc in res["semantics"].get("erc_checks", []):
                    st.markdown(f'<div class="erc-pill"><strong>[{erc.get("status","PASS")}] {erc.get("rule","")}:</strong> {erc.get("detail","")}</div>', unsafe_allow_html=True)
                st.markdown("**Bill of Materials (BOM)**")
                bom_df = pd.DataFrame(res["semantics"].get("components", []))
                if not bom_df.empty:
                    cols = [c for c in ["ref", "part", "value", "package", "block", "pins"] if c in bom_df.columns]
                    st.dataframe(bom_df[cols], use_container_width=True, hide_index=True)
                st.markdown("**Electrical Netlist & IPC-2221 Trace Widths**")
                net_rows = [
                    {
                        "Net": n.get("name"),
                        "Class": n.get("net_class"),
                        "Width (mm)": n.get("trace_width_mm"),
                        "Layer": n.get("layer"),
                        "Connected Refs": " → ".join(n.get("nodes", [])),
                    }
                    for n in res["semantics"].get("nets", [])
                ]
                if net_rows:
                    st.dataframe(pd.DataFrame(net_rows), use_container_width=True, hide_index=True)


# ===========================================================================
# TAB 2: CIRCUIT VISION & BODE CALCULATOR
# ===========================================================================
with tab_circuit:
    c_left, c_right = st.columns([0.9, 1.3], gap="medium")
    with c_left:
        st.markdown("### Hybrid OpenCV + VLM Circuit Analysis")
        sample_topo = st.selectbox("Sample Topology", ["rc_lowpass", "rlc_resonant", "inverting_opamp", "dc_led_circuit"])
        circ_upload = st.file_uploader("Or Upload Schematic (PNG/JPG)", type=["png", "jpg", "jpeg"], key="circ_up")
        if st.button("🔬 Analyze Schematic & Plot Response", type="primary", use_container_width=True):
            if circ_upload is not None:
                c_img = os.path.join(WORK_DIR, f"circ_{circ_upload.name}")
                with open(c_img, "wb") as f:
                    f.write(circ_upload.getvalue())
                calc_hint = None
            else:
                c_img = os.path.join(WORK_DIR, f"sample_{sample_topo}.png")
                supp = sample_topo if sample_topo in ("rc_lowpass", "rlc_resonant", "inverting_opamp") else "rc_lowpass"
                generate_sample_circuit_image(supp, c_img, noise_level=8.0)
                calc_hint = "dc_led_circuit" if sample_topo == "dc_led_circuit" else None

            vis_prov = "Google Gemini" if ("Gemini" in vlm_provider and effective_vlm_key) else (
                "OpenAI" if ("OpenAI" in vlm_provider and effective_vlm_key) else (
                    "OpenRouter" if ("OpenRouter" in vlm_provider and effective_vlm_key) else ""
                )
            )
            vis_mod = "gemini-3.8-flash" if ("Gemini" in vlm_provider and "image" in vlm_model) else vlm_model
            with st.spinner("Running OpenCV + Vision recognition..."):
                vres = analyze_circuit_hybrid(
                    c_img, output_dir=WORK_DIR, provider=vis_prov,
                    api_key=effective_vlm_key, model=vis_mod, base_url=_provider_base_url(vlm_provider),
                )
            model_key = calc_hint or vres.get("recommended_calc_model") or "rc_lowpass"
            cres = calculate_circuit_parameters(model_key, vres.get("suggested_params") or {}, output_dir=WORK_DIR)
            st.session_state["circ_view"] = {"vision": vres, "calc": cres, "model_key": model_key}
            st.session_state["ece_session"]["circuit_vision"] = vres
            st.session_state["ece_session"]["circuit_calc"] = cres

        if st.session_state.get("circ_view"):
            cv = st.session_state["circ_view"]
            st.markdown("**Verify / Edit Component Values**")
            edited = {}
            for k, v in (cv["vision"].get("suggested_params") or {}).items():
                edited[k] = st.text_input(f"{k}", value=str(v), key=f"cparam_{k}")
            if st.button("Recalculate Deterministic Plot", use_container_width=True):
                cres2 = calculate_circuit_parameters(cv["model_key"], edited, output_dir=WORK_DIR)
                cv["calc"] = cres2
                st.session_state["ece_session"]["circuit_calc"] = cres2

    with c_right:
        cv = st.session_state.get("circ_view")
        if not cv:
            st.info("Analyze a schematic on the left to inspect OpenCV/Vision detections and Bode / Load-Line curves.")
        else:
            st.success(f"Detected: **{cv['calc']['circuit_type']}** ({cv['vision'].get('recognition_mode', 'OpenCV DIP')})")
            ci1, ci2 = st.columns(2)
            if cv["vision"].get("annotated_image_path"):
                ci1.image(cv["vision"]["annotated_image_path"], caption="Annotated Schematic", use_container_width=True)
            if cv["calc"].get("bode_plot_path"):
                ci2.image(cv["calc"]["bode_plot_path"], caption="Deterministic SciPy Plot", use_container_width=True)
            st.json(cv["calc"].get("metrics", {}))


# ===========================================================================
# TAB 3: SIGNAL & WAVEFORM DSP
# ===========================================================================
with tab_dsp:
    d_left, d_right = st.columns([0.9, 1.3], gap="medium")
    with d_left:
        st.markdown("### Hann FFT & Zero-Phase Butterworth DSP")
        cutoff_hz = st.number_input("Cutoff Frequency (Hz)", 10.0, 20000.0, 250.0, step=10.0)
        filt_order = st.number_input("Filter Order", 1, 8, 4)
        sig_up = st.file_uploader("Upload CSV or WAV (optional)", type=["csv", "wav"], key="sig_up")
        if st.button("📡 Run FFT & Digital Filter", type="primary", use_container_width=True):
            if sig_up is not None:
                spath = os.path.join(WORK_DIR, f"sig_{sig_up.name}")
                with open(spath, "wb") as f:
                    f.write(sig_up.getvalue())
            else:
                spath = os.path.join(WORK_DIR, "sample_signal.csv")
                generate_sample_signal(output_csv_path=spath)
            dres = analyze_waveform_signal(spath, cutoff_hz=float(cutoff_hz), filter_order=int(filt_order), output_dir=WORK_DIR)
            st.session_state["dsp_view"] = dres
            st.session_state["ece_session"]["signal_dsp"] = dres

    with d_right:
        dres = st.session_state.get("dsp_view")
        if not dres:
            st.info("Run the DSP analyzer on the left to inspect Time-Domain + Hann FFT plots and SNR/THD gains.")
        else:
            dm1, dm2, dm3 = st.columns(3)
            dm1.metric("Raw Peak", f"{dres.get('raw_dominant_freq_hz')} Hz")
            dm2.metric("SNR Gain", f"+{dres.get('snr_improvement_db')} dB")
            dm3.metric("THD", f"{dres.get('thd_percent')}%")
            di1, di2 = st.columns(2)
            if dres.get("waveform_plot_path"):
                di1.image(dres["waveform_plot_path"], caption="Time-Domain Waveform", use_container_width=True)
            if dres.get("fft_plot_path"):
                di2.image(dres["fft_plot_path"], caption="Hann FFT Spectrum", use_container_width=True)


# ===========================================================================
# TAB 4: DATASHEET MATRIX
# ===========================================================================
with tab_datasheet:
    st.markdown("### IC Datasheet Specification Comparison Matrix")
    ds_files = st.file_uploader("Upload 2+ IC PDF Datasheets (or leave blank for sample Op-Amp ICs)", type=["pdf"], accept_multiple_files=True)
    if st.button("📑 Compare Datasheets", type="primary"):
        paths = []
        for uf in ds_files or []:
            p = os.path.join(WORK_DIR, f"ds_{uf.name}")
            with open(p, "wb") as f:
                f.write(uf.getvalue())
            paths.append(p)
        if not paths:
            paths = create_sample_datasheet_pdfs(WORK_DIR)
        comp = compare_datasheets(paths)
        st.session_state["ds_view"] = comp
        st.session_state["ece_session"]["datasheet_comparison"] = comp

    if st.session_state.get("ds_view"):
        ds = st.session_state["ds_view"]
        df = pd.DataFrame(ds["comparison_rows"], columns=ds["headers"])
        st.dataframe(df, use_container_width=True, hide_index=True)


# ===========================================================================
# TAB 5: PPTX SLIDE STUDIO (Uses API 1 LLM)
# ===========================================================================
with tab_pptx:
    p_left, p_right = st.columns([1.0, 1.1], gap="medium")
    with p_left:
        st.markdown("### Synthesize Editable PowerPoint Deck (API 1 LLM)")
        pptx_prompt = st.text_area(
            "Presentation Topic / Technical Brief",
            value="Hardware Architecture & PCB Design Review" if st.session_state.get("pcb_result") else "",
            placeholder="e.g. ESP32-S3 IoT PCB Architecture, Schematic Verification & Signal DSP Review",
            height=110,
        )
        yt_urls = st.text_area("YouTube URLs (1 per line, optional)", height=68)
        doc_uploads = st.file_uploader("Upload PDF / DOCX / PPTX (optional)", type=["pdf", "docx", "pptx"], accept_multiple_files=True)
        c_th, c_md = st.columns(2)
        theme_choice = c_th.selectbox("Visual Theme", ["BW_DOODLE", "EXECUTIVE_LIGHT", "DARK_MODERN"])
        synth_mode = c_md.selectbox("Synthesis Mode", ["Procedural Canvas", "Corporate Template Infill"])
        tpl_choice = None
        if synth_mode == "Corporate Template Infill":
            tpls = list_available_templates()
            if tpls:
                tpl_map = {f"{t['name']} ({t['filename']})": t["path"] for t in tpls}
                sel_label = st.selectbox("Select Template", list(tpl_map.keys()))
                tpl_choice = tpl_map[sel_label]

        include_ece = st.checkbox("Embed PCB Diagrams, BOM & ECE Lab Results from this session", value=True)
        gen_pptx_btn = st.button("📊 Generate Editable .PPTX", type="primary", use_container_width=True)

    with p_right:
        if gen_pptx_btn:
            if not effective_llm_key:
                st.error(f"Please enter your **API 1 ({llm_provider})** key in the left sidebar.")
            else:
                yt_data = [extract_youtube_transcript(u.strip()) for u in yt_urls.splitlines() if u.strip()]
                doc_data = []
                for df_up in doc_uploads or []:
                    dp = os.path.join(WORK_DIR, f"doc_{df_up.name}")
                    with open(dp, "wb") as f:
                        f.write(df_up.getvalue())
                    doc_data.append(parse_document(dp))

                ece_ctx = st.session_state["ece_session"] if (include_ece and st.session_state["ece_session"]) else None
                director = UnifiedDirector(
                    provider=llm_provider,
                    api_key=effective_llm_key,
                    model=llm_model,
                    base_url=_provider_base_url(llm_provider),
                )
                out_pptx = os.path.join(WORK_DIR, "schematik_presentation.pptx")
                logs = []
                with st.status("Synthesizing PowerPoint deck...", expanded=True) as status:
                    def _cb(msg: str):
                        logs.append(msg)
                        st.write(msg)

                    if synth_mode == "Corporate Template Infill" and tpl_choice:
                        res_p = director.generate_template_slides(
                            template_path=tpl_choice,
                            user_prompt=pptx_prompt or "Technical Hardware & Engineering Presentation",
                            youtube_data=yt_data or None,
                            document_data=doc_data or None,
                            output_path=out_pptx,
                            status_callback=_cb,
                            ece_data=ece_ctx,
                        )
                    else:
                        res_p = director.generate_procedural_slides(
                            user_prompt=pptx_prompt or "Technical Hardware & Engineering Presentation",
                            youtube_data=yt_data or None,
                            document_data=doc_data or None,
                            theme=theme_choice,
                            output_path=out_pptx,
                            status_callback=_cb,
                            ece_data=ece_ctx,
                        )
                    status.update(label="Presentation Ready!" if res_p.get("success") else "Generation Failed", state="complete" if res_p.get("success") else "error")

                if res_p.get("success") and os.path.exists(res_p["output_path"]):
                    st.session_state["pptx_res"] = res_p
                elif res_p.get("error"):
                    st.error(res_p["error"])

        if st.session_state.get("pptx_res"):
            pr = st.session_state["pptx_res"]
            st.success(f"Built {pr.get('slide_count', 0)} editable slides!")
            with open(pr["output_path"], "rb") as f:
                st.download_button(
                    "⬇ Download Editable PowerPoint (.pptx)",
                    f.read(),
                    "schematik_presentation.pptx",
                    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
                    type="primary",
                    use_container_width=True,
                )
            with st.expander("View Generated SlideBuilder Python Code"):
                st.code(pr.get("code", ""), language="python")
        else:
            st.info("Configure **API 1** in the sidebar and click **Generate Editable .PPTX** to synthesize your slides.")


# ===========================================================================
# TAB 6: VECTOR ASSET BROWSER (2,450+ SVG ICONS & CHARACTERS)
# ===========================================================================
with tab_assets:
    import base64 as _b64

    st.markdown("### Embedded Vector SVG Library (2,450+ Icons & Character Poses)")
    q_asset = st.text_input("Search icons or poses (e.g. cpu, circuit, brain, zap)", "")
    cat_path = PROJECT_ROOT / "assets" / "catalog.json"
    if cat_path.exists():
        cat = json.loads(cat_path.read_text(encoding="utf-8"))
        q_low = q_asset.strip().lower()
        chars = [
            c for c in cat.get("characters", [])
            if not q_low or q_low in f"{c.get('name','')} {c.get('description','')} {' '.join(c.get('tags',[]))}".lower()
        ][:6]
        icons = [
            i for i in cat.get("icons", [])
            if not q_low or q_low in f"{i.get('name','')} {i.get('description','')} {' '.join(i.get('tags',[]))}".lower()
        ][:24]
        combined = chars + icons
        cols = st.columns(6)
        for idx, item in enumerate(combined):
            svg_file = PROJECT_ROOT / item["path"]
            if svg_file.exists():
                svg_b64 = _b64.b64encode(svg_file.read_bytes()).decode("ascii")
                with cols[idx % 6]:
                    st.markdown(
                        f'<div style="background:#FFFFFF;border:1px solid rgba(12,10,9,0.12);border-radius:8px;padding:10px 6px;text-align:center;margin-bottom:8px">'
                        f'<img src="data:image/svg+xml;base64,{svg_b64}" width="36" height="36" alt="{item["name"]}" style="display:block;margin:0 auto 6px"/>'
                        f'<div style="font-family:monospace;font-size:11px;color:#57534E;word-break:break-all">{item["name"]}</div>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )
