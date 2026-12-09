"""
server.py - FastAPI Backend for Schematik-Style Hardware & Presentation Studio.

Serves the responsive mobile + desktop web application (`web/`) and exposes
clean REST endpoints for:
1. PCB Design Semantics (Prompt -> Diagram PDF/Image -> 2-Layer PCB Layout + KiCad)
   with a dedicated, separate BYOK VLM / Image Model API configuration
2. ECE Labs (Hybrid OpenCV+Vision Circuit Recognition, SciPy Signal DSP, IC Datasheet Matrix)
3. Agentic PPTX Slide Generation (`UnifiedDirector`) with its own separate BYOK LLM API
4. Vector Asset Catalog (2,450+ SVG Icons & Character Poses)
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))
load_dotenv(PROJECT_ROOT / ".env")

from ece_engine.circuit_calculator import calculate_circuit_parameters
from ece_engine.circuit_vision import analyze_circuit_hybrid, generate_sample_circuit_image
from ece_engine.datasheet_analyzer import compare_datasheets, create_sample_datasheet_pdfs
from ece_engine.pcb_semantic_designer import design_pcb_from_requirement
from ece_engine.signal_dsp import analyze_waveform_signal, generate_sample_signal
from generator.template_engine import list_available_templates
from generator.unified_director import PROVIDER_DEFAULTS, UnifiedDirector
from parsers.document_parser import parse_document
from parsers.youtube_parser import extract_youtube_transcript

WEB_DIR = PROJECT_ROOT / "web"
SESSIONS_ROOT = Path(tempfile.gettempdir()) / "schematik_pptx_sessions"
SESSIONS_ROOT.mkdir(parents=True, exist_ok=True)

# In-memory per-session ECE / PCB context so user can attach lab outputs directly into PPTX slides
SESSION_STORE: Dict[str, Dict[str, Any]] = {}

app = FastAPI(title="Schematik × PresentX Hardware & Presentation Studio", version="2.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

if WEB_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")


def _safe_session_dir(session_id: Optional[str]) -> Tuple[str, Path]:
    sid = re.sub(r"[^a-zA-Z0-9_-]", "", session_id or "") or uuid.uuid4().hex[:12]
    sdir = SESSIONS_ROOT / sid
    sdir.mkdir(parents=True, exist_ok=True)
    SESSION_STORE.setdefault(sid, {})
    return sid, sdir


def _file_url(sid: str, path_str: Optional[str]) -> Optional[str]:
    if not path_str or not os.path.exists(path_str):
        return None
    return f"/api/files/{sid}/{Path(path_str).name}"


def _resolve_key(user_key: str, provider: str) -> str:
    """Use user-supplied session BYOK key; only fall back to server env if user left blank."""
    cleaned = (user_key or "").strip()
    if cleaned:
        return cleaned
    if "Gemini" in provider:
        return os.getenv("GEMINI_API_KEY", "").strip()
    if "OpenRouter" in provider:
        return os.getenv("OPENROUTER_API_KEY", "").strip()
    if "OpenAI" in provider:
        return os.getenv("OPENAI_API_KEY", "").strip()
    if "Anthropic" in provider:
        return os.getenv("ANTHROPIC_API_KEY", "").strip()
    if "Groq" in provider:
        return os.getenv("GROQ_API_KEY", "").strip()
    return ""


def _provider_base_url(provider: str, custom_url: str = "") -> Optional[str]:
    if (custom_url or "").strip():
        return custom_url.strip()
    if "OpenRouter" in provider:
        return "https://openrouter.ai/api/v1"
    if "OpenAI" in provider:
        return "https://api.openai.com/v1"
    if "Groq" in provider:
        return "https://api.groq.com/openai/v1"
    return None


@app.get("/", response_class=HTMLResponse)
def serve_home():
    index_path = WEB_DIR / "index.html"
    if not index_path.exists():
        return HTMLResponse("<h1>Schematik Studio UI not found. Build web/index.html first.</h1>", status_code=404)
    return HTMLResponse(index_path.read_text(encoding="utf-8"))


@app.get("/api/health")
def api_health():
    return {
        "status": "ok",
        "templates": list_available_templates(),
        "llm_providers": list(PROVIDER_DEFAULTS.keys()),
        "vlm_providers": [
            "Offline Deterministic",
            "Google Gemini (Image & Vision)",
            "OpenAI (GPT Image & Vision)",
            "Anthropic (Claude Vision)",
            "OpenRouter (Multi-VLM)",
        ],
    }


@app.get("/api/assets")
def api_assets(query: str = "", limit: int = 36):
    catalog_path = PROJECT_ROOT / "assets" / "catalog.json"
    if not catalog_path.exists():
        return {"characters": [], "icons": []}
    data = json.loads(catalog_path.read_text(encoding="utf-8"))
    raw_chars = data.get("characters", [])
    raw_icons = data.get("icons", [])

    def _matches(item: Any, q: str) -> bool:
        if isinstance(item, str):
            return q in item.lower()
        hay = " ".join([
            str(item.get("name", "")),
            str(item.get("description", "")),
            " ".join(item.get("tags", [])),
        ]).lower()
        return q in hay

    def _name(item: Any) -> str:
        return item if isinstance(item, str) else str(item.get("name", ""))

    q = query.strip().lower()
    chars = [_name(c) for c in raw_chars if (not q or _matches(c, q))]
    icons = [_name(i) for i in raw_icons if (not q or _matches(i, q))]
    return {
        "total_characters": len(raw_chars),
        "total_icons": len(raw_icons),
        "characters": chars[:18],
        "icons": icons[: max(12, min(limit, 72))],
    }


@app.get("/api/assets/svg/{category}/{name}")
def api_asset_svg(category: str, name: str):
    if category not in ("characters", "icons"):
        raise HTTPException(status_code=400, detail="Invalid asset category")
    safe_name = re.sub(r"[^a-zA-Z0-9_-]", "", name)
    svg_path = PROJECT_ROOT / "assets" / category / f"{safe_name}.svg"
    if not svg_path.exists():
        raise HTTPException(status_code=404, detail="SVG asset not found")
    return FileResponse(str(svg_path), media_type="image/svg+xml")


@app.get("/api/files/{session_id}/{filename}")
def api_get_file(session_id: str, filename: str, download: int = 0):
    sid = re.sub(r"[^a-zA-Z0-9_-]", "", session_id)
    safe_file = Path(filename).name
    fpath = SESSIONS_ROOT / sid / safe_file
    if not fpath.exists() or not fpath.is_file():
        raise HTTPException(status_code=404, detail="Generated file not found")

    if download or fpath.suffix.lower() in (".pptx", ".kicad_pcb", ".json"):
        return FileResponse(str(fpath), filename=safe_file)
    return FileResponse(str(fpath))


# ---------------------------------------------------------------------------
# Endpoint 1: PCB Design Semantics (Prompt -> Diagram PDF -> PCB Board Design)
# ---------------------------------------------------------------------------

@app.post("/api/pcb/design")
async def api_pcb_design(
    prompt: str = Form(""),
    session_id: str = Form(""),
    vlm_provider: str = Form("Offline Deterministic"),
    vlm_model: str = Form(""),
    vlm_api_key: str = Form(""),
    vlm_base_url: str = Form(""),
    spec_file: Optional[UploadFile] = File(None),
):
    sid, sdir = _safe_session_dir(session_id)
    pcb_dir = sdir

    ref_path: Optional[str] = None
    if spec_file and spec_file.filename:
        safe_name = f"pcb_spec_{Path(spec_file.filename).name}"
        ref_path = str(pcb_dir / safe_name)
        Path(ref_path).write_bytes(await spec_file.read())

    effective_key = "" if vlm_provider.startswith("Offline") else _resolve_key(vlm_api_key, vlm_provider)
    base_url = _provider_base_url(vlm_provider, vlm_base_url)

    result = design_pcb_from_requirement(
        requirement_prompt=prompt,
        reference_file_path=ref_path,
        vlm_provider=vlm_provider,
        vlm_model=vlm_model,
        vlm_api_key=effective_key,
        vlm_base_url=base_url,
        output_dir=str(pcb_dir),
    )

    SESSION_STORE[sid]["pcb_design"] = result

    arts = result["artifacts"]
    return {
        "session_id": sid,
        "project_title": result["project_title"],
        "summary": result["summary"],
        "model_used": result["model_used"],
        "ai_image_status": result["ai_image_status"],
        "drc_summary": result["drc_summary"],
        "semantics": result["semantics"],
        "board_svg_data": result["board_svg_data"],
        "urls": {
            "schematic_png": _file_url(sid, arts.get("schematic_png")),
            "ai_diagram_png": _file_url(sid, arts.get("ai_diagram_png")),
            "diagram_pdf": _file_url(sid, arts.get("diagram_pdf")),
            "pcb_layout_png": _file_url(sid, arts.get("pcb_layout_png")),
            "pcb_package_pdf": _file_url(sid, arts.get("pcb_package_pdf")),
            "kicad_pcb": _file_url(sid, arts.get("kicad_pcb")),
            "semantics_json": _file_url(sid, arts.get("semantics_json")),
        },
    }


# ---------------------------------------------------------------------------
# Endpoint 2: ECE Circuit Recognition + Deterministic Calculator
# ---------------------------------------------------------------------------

@app.post("/api/ece/circuit")
async def api_ece_circuit(
    session_id: str = Form(""),
    use_sample: str = Form("true"),
    sample_type: str = Form("rc_lowpass"),
    circuit_hint: str = Form("auto"),
    vlm_provider: str = Form("Offline Deterministic"),
    vlm_model: str = Form(""),
    vlm_api_key: str = Form(""),
    vlm_base_url: str = Form(""),
    calc_model_override: str = Form(""),
    params_json: str = Form("{}"),
    circuit_image: Optional[UploadFile] = File(None),
):
    sid, sdir = _safe_session_dir(session_id)

    if circuit_image and circuit_image.filename:
        img_path = str(sdir / f"circuit_input_{Path(circuit_image.filename).name}")
        Path(img_path).write_bytes(await circuit_image.read())
    elif use_sample.lower() == "true":
        img_path = str(sdir / f"sample_{sample_type}.png")
        supported_sample = sample_type if sample_type in ("rc_lowpass", "rlc_resonant", "inverting_opamp") else "rc_lowpass"
        generate_sample_circuit_image(supported_sample, img_path, noise_level=8.0)
    else:
        raise HTTPException(status_code=400, detail="Upload a circuit schematic image or enable sample circuit.")

    effective_key = "" if vlm_provider.startswith("Offline") else _resolve_key(vlm_api_key, vlm_provider)
    vision_provider = ""
    if "Gemini" in vlm_provider and effective_key:
        vision_provider = "Google Gemini"
    elif "OpenAI" in vlm_provider and effective_key:
        vision_provider = "OpenAI"
    elif "OpenRouter" in vlm_provider and effective_key:
        vision_provider = "OpenRouter"

    vis_model = "gemini-3.8-flash" if ("Gemini" in vlm_provider and "image" in vlm_model) else vlm_model

    vision_res = analyze_circuit_hybrid(
        img_path,
        output_dir=str(sdir),
        circuit_hint=circuit_hint,
        provider=vision_provider,
        api_key=effective_key,
        model=vis_model,
        base_url=_provider_base_url(vlm_provider, vlm_base_url),
    )

    try:
        user_params = json.loads(params_json or "{}")
    except Exception:
        user_params = {}

    default_calc = "dc_led_circuit" if (use_sample.lower() == "true" and sample_type == "dc_led_circuit" and not circuit_image) else None
    calc_model = (calc_model_override or default_calc or vision_res.get("recommended_calc_model") or "rc_lowpass").strip()
    merged_params = {**(vision_res.get("suggested_params") or {}), **user_params}
    calc_res = calculate_circuit_parameters(calc_model, merged_params, output_dir=str(sdir))

    SESSION_STORE[sid]["circuit_vision"] = vision_res
    SESSION_STORE[sid]["circuit_calc"] = calc_res

    return {
        "session_id": sid,
        "vision": {
            "circuit_type": vision_res.get("circuit_type"),
            "recognition_mode": vision_res.get("recognition_mode"),
            "wire_segments": vision_res.get("wire_segments"),
            "components": vision_res.get("components", []),
            "recommended_calc_model": calc_model,
            "suggested_params": merged_params,
            "annotated_image_url": _file_url(sid, vision_res.get("annotated_image_path")),
            "input_image_url": _file_url(sid, img_path),
        },
        "calculator": {
            "circuit_type": calc_res.get("circuit_type"),
            "metrics": calc_res.get("metrics", {}),
            "equations": calc_res.get("equations", []),
            "bode_plot_url": _file_url(sid, calc_res.get("bode_plot_path")),
        },
    }


# ---------------------------------------------------------------------------
# Endpoint 3: ECE Signal & Waveform DSP
# ---------------------------------------------------------------------------

@app.post("/api/ece/signal")
async def api_ece_signal(
    session_id: str = Form(""),
    use_sample: str = Form("true"),
    cutoff_hz: float = Form(250.0),
    filter_order: int = Form(4),
    signal_file: Optional[UploadFile] = File(None),
):
    sid, sdir = _safe_session_dir(session_id)

    if signal_file and signal_file.filename:
        sig_path = str(sdir / f"signal_{Path(signal_file.filename).name}")
        Path(sig_path).write_bytes(await signal_file.read())
    elif use_sample.lower() == "true":
        sig_path = str(sdir / "sample_signal.csv")
        generate_sample_signal(output_csv_path=sig_path)
    else:
        raise HTTPException(status_code=400, detail="Upload a CSV/WAV signal or enable sample waveform.")

    dsp_res = analyze_waveform_signal(
        sig_path,
        cutoff_hz=float(cutoff_hz),
        filter_order=int(filter_order),
        output_dir=str(sdir),
    )
    SESSION_STORE[sid]["signal_dsp"] = dsp_res

    return {
        "session_id": sid,
        "metrics": {k: v for k, v in dsp_res.items() if k not in ("waveform_plot_path", "fft_plot_path")},
        "waveform_plot_url": _file_url(sid, dsp_res.get("waveform_plot_path")),
        "fft_plot_url": _file_url(sid, dsp_res.get("fft_plot_path")),
    }


# ---------------------------------------------------------------------------
# Endpoint 4: ECE IC Datasheet Matrix
# ---------------------------------------------------------------------------

@app.post("/api/ece/datasheet")
async def api_ece_datasheet(
    session_id: str = Form(""),
    use_sample: str = Form("true"),
    datasheet_files: List[UploadFile] = File(default=[]),
):
    sid, sdir = _safe_session_dir(session_id)
    pdf_paths: List[str] = []

    for f in datasheet_files:
        if f and f.filename:
            p = str(sdir / f"ds_{Path(f.filename).name}")
            Path(p).write_bytes(await f.read())
            pdf_paths.append(p)

    if not pdf_paths and use_sample.lower() == "true":
        pdf_paths = create_sample_datasheet_pdfs(str(sdir))

    if not pdf_paths:
        raise HTTPException(status_code=400, detail="Upload PDF datasheets or use sample ICs.")

    comp_res = compare_datasheets(pdf_paths)
    SESSION_STORE[sid]["datasheet_comparison"] = comp_res
    return {"session_id": sid, **comp_res}


# ---------------------------------------------------------------------------
# Endpoint 5: Presentation Synthesis (Separate BYOK LLM API)
# ---------------------------------------------------------------------------

@app.post("/api/pptx/generate")
async def api_pptx_generate(
    session_id: str = Form(""),
    prompt: str = Form(""),
    youtube_urls: str = Form(""),
    llm_provider: str = Form("Google Gemini"),
    llm_model: str = Form("gemini-3.8-flash"),
    llm_api_key: str = Form(""),
    llm_base_url: str = Form(""),
    theme: str = Form("BW_DOODLE"),
    synthesis_mode: str = Form("procedural"),
    template_name: str = Form(""),
    include_ece_session: str = Form("true"),
    doc_files: List[UploadFile] = File(default=[]),
):
    sid, sdir = _safe_session_dir(session_id)

    api_key = _resolve_key(llm_api_key, llm_provider)
    if not api_key:
        raise HTTPException(
            status_code=400,
            detail=f"Presentation LLM API Key required for {llm_provider}. Enter it in the Presentation LLM API section.",
        )

    # Parse YouTube URLs
    yt_data: List[Dict[str, Any]] = []
    for line in (youtube_urls or "").splitlines():
        url = line.strip()
        if url:
            yt_data.append(extract_youtube_transcript(url))

    # Parse uploaded documents
    doc_data: List[Dict[str, Any]] = []
    for f in doc_files:
        if f and f.filename:
            dp = str(sdir / f"doc_{Path(f.filename).name}")
            Path(dp).write_bytes(await f.read())
            doc_data.append(parse_document(dp))

    ece_data = SESSION_STORE.get(sid, {}) if include_ece_session.lower() == "true" else None
    if ece_data and not any(ece_data.get(k) for k in ("circuit_vision", "circuit_calc", "signal_dsp", "datasheet_comparison", "pcb_design")):
        ece_data = None

    if not prompt.strip() and not yt_data and not doc_data and not ece_data:
        raise HTTPException(status_code=400, detail="Provide a presentation topic, YouTube URL, document, or PCB/ECE lab output.")

    director = UnifiedDirector(
        provider=llm_provider,
        api_key=api_key,
        model=llm_model.strip(),
        base_url=_provider_base_url(llm_provider, llm_base_url),
    )

    out_pptx = str(sdir / "schematik_presentation.pptx")
    logs: List[str] = []

    if synthesis_mode == "template" and template_name:
        tpl_path = str(PROJECT_ROOT / "templates" / template_name)
        result = director.generate_template_slides(
            template_path=tpl_path,
            user_prompt=prompt or "Technical Hardware & Engineering Presentation",
            youtube_data=yt_data or None,
            document_data=doc_data or None,
            output_path=out_pptx,
            status_callback=lambda m: logs.append(m),
            ece_data=ece_data,
        )
    else:
        result = director.generate_procedural_slides(
            user_prompt=prompt or "Technical Hardware & Engineering Presentation",
            youtube_data=yt_data or None,
            document_data=doc_data or None,
            theme=theme,
            output_path=out_pptx,
            status_callback=lambda m: logs.append(m),
            ece_data=ece_data,
        )

    if not result.get("success"):
        raise HTTPException(status_code=500, detail=result.get("error") or "Presentation generation failed.")

    return {
        "session_id": sid,
        "success": True,
        "slide_count": result.get("slide_count", 0),
        "pptx_url": _file_url(sid, result.get("output_path")),
        "verification": result.get("verification"),
        "logs": logs,
        "code": result.get("code", ""),
    }


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8080"))
    uvicorn.run(app, host="0.0.0.0", port=port)
