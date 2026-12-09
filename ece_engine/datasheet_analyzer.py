"""
datasheet_analyzer.py - Electronic Component Datasheet Extraction & Specification Comparison.

Reuses `parsers.document_parser.parse_pdf()` (PyMuPDF) to extract text and tables from
component PDF datasheets (e.g., LM741, LM358, TL072, NE555) and builds a structured
engineering specification comparison table ready for PPTX slides.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from parsers.document_parser import parse_pdf


# Deterministic regex patterns for common IC/component datasheet electrical parameters
SPEC_PATTERNS: Dict[str, List[str]] = {
    "Supply Voltage": [
        r"(?:supply\s+voltage)\s*[:=]\s*([^\n;]{2,35}?\bV\b(?:\s*(?:to|\-|–)\s*[±\d\.]+\s*V\b)?)",
        r"([±]?\d+(?:\.\d+)?\s*V\s*(?:to|\-|–)\s*[±]?\d+(?:\.\d+)?\s*V)",
        r"(?:vcc|vdd|operating\s+voltage)\s*[:=]\s*([^\n;]{2,35}?\bV\b)",
    ],
    "Input Offset Voltage": [
        r"(?:input\s+offset\s+voltage|vos|vio)[^\n:]{0,25}[:=]?\s*([\d\.]+\s*(?:mV|µV|uV))",
    ],
    "Slew Rate": [
        r"(?:slew\s+rate|sr)[^\n:]{0,25}[:=]?\s*([\d\.]+\s*V/[µu]s)",
    ],
    "Gain-Bandwidth (GBWP)": [
        r"(?:gain[\s\-]+bandwidth(?:\s+product)?|gbwp|unity[\s\-]+gain\s+bandwidth)[^\n:]{0,30}[:=]?\s*([\d\.]+\s*(?:MHz|kHz|Hz))",
    ],
    "Supply Current": [
        r"(?:supply\s+current|quiescent\s+current|icc|iq)[^\n:]{0,25}[:=]?\s*([\d\.]+\s*(?:mA|µA|uA))",
    ],
    "Input Bias Current": [
        r"(?:input\s+bias\s+current|ib)[^\n:]{0,25}[:=]?\s*([\d\.]+\s*(?:nA|pA|µA|uA))",
    ],
    "CMRR": [
        r"(?:cmrr|common[\s\-]+mode\s+rejection)[^\n:]{0,25}[:=]?\s*([\d\.]+\s*dB)",
    ],
    "Operating Temp Range": [
        r"(?:operating\s+temp(?:erature)?(?:\s+range)?|ta)[^\n:]{0,25}[:=]?\s*([\-−]?\d+\s*°?C?\s*(?:to|\-|–)\s*\+?\d+\s*°?C)",
    ],
    "Package": [
        r"(?:package[s]?|housing)[^\n:]{0,20}[:=]\s*([A-Z0-9,\-\s/]{4,40})",
        r"\b((?:DIP|SOIC|TSSOP|PDIP|TO-99|QFN)[-\s]?\d+)\b",
    ],
}


def _infer_part_name(filename: str, text: str, metadata: Dict[str, Any]) -> str:
    """Infer component part number from filename, PDF title, or early document text."""
    stem = Path(filename).stem
    # Look for standard IC part numbers in text header first
    header = text[:1000]
    m = re.search(r"\b(LM\d{3,4}[A-Z]?|TL\d{3}[A-Z]?|NE\d{3}|OP\d{2,3}|AD\d{3,4}|ESP32|STM32[A-Z0-9]+|2N\d{4}|BC\d{3})\b", header)
    if m:
        return m.group(1)
    if metadata.get("title"):
        return metadata["title"][:40]
    return stem.replace("_", " ").upper()


def _extract_from_tables(sections: List[Dict[str, Any]]) -> Dict[str, str]:
    """Scan extracted PyMuPDF tables for key specification rows."""
    found: Dict[str, str] = {}
    keywords = {
        "Supply Voltage": ["supply voltage", "vcc", "vdd"],
        "Input Offset Voltage": ["offset voltage", "vos", "vio"],
        "Slew Rate": ["slew rate"],
        "Gain-Bandwidth (GBWP)": ["bandwidth", "gbwp", "gbw"],
        "Supply Current": ["supply current", "quiescent", "icc"],
        "Input Bias Current": ["bias current"],
        "CMRR": ["cmrr", "common-mode rejection", "common mode rejection"],
        "Operating Temp Range": ["operating temp", "temperature range"],
        "Package": ["package"],
    }

    for sec in sections:
        for table in sec.get("tables", []):
            for row in table:
                if not row or len(row) < 2:
                    continue
                row_clean = [str(cell or "").strip() for cell in row]
                row_lower = " ".join(row_clean).lower()
                for spec_name, kws in keywords.items():
                    if spec_name in found:
                        continue
                    if any(kw in row_lower for kw in kws):
                        # Pick the most informative non-empty value cell (usually col 1, 2, or typ/max)
                        candidates = [c for c in row_clean[1:] if c and c.lower() not in ("min", "typ", "max", "unit", "-", "—")]
                        if candidates:
                            found[spec_name] = " / ".join(candidates[:2])
    return found


def extract_datasheet_specs(pdf_path: str, filename_override: Optional[str] = None) -> Dict[str, Any]:
    """Extract electrical specifications from a single component PDF datasheet.

    Args:
        pdf_path: Path to component datasheet PDF.
        filename_override: Original filename if loaded from temporary Streamlit buffer.

    Returns:
        Dict with 'part_name', 'pages', 'specs' dict, and 'summary'.
    """
    parsed = parse_pdf(pdf_path)
    text = parsed.get("text", "")
    metadata = parsed.get("metadata", {})
    sections = parsed.get("sections", [])
    fname = filename_override or os.path.basename(pdf_path)

    part_name = _infer_part_name(fname, text, metadata)

    # 1. Start with table-extracted specs
    specs = _extract_from_tables(sections)

    # 2. Fill missing specs with targeted regex patterns across text
    for spec_name, patterns in SPEC_PATTERNS.items():
        if spec_name in specs:
            continue
        for pat in patterns:
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                val = re.sub(r"\s+", " ", m.group(1)).strip()
                if val:
                    specs[spec_name] = val
                    break

    return {
        "part_name": part_name,
        "filename": fname,
        "pages": parsed.get("pages", 0),
        "specs": specs,
        "raw_text_excerpt": text[:4000],
    }


def compare_datasheets(datasheet_paths: List[str], filenames: Optional[List[str]] = None) -> Dict[str, Any]:
    """Extract and compare specifications across multiple component PDF datasheets.

    Returns:
        Dict with 'components' list, 'headers' list, and 'comparison_rows' list suitable
        for direct rendering in SlideCanvas.add_table() or Streamlit st.dataframe().
    """
    extracted: List[Dict[str, Any]] = []
    for i, path in enumerate(datasheet_paths):
        fname = filenames[i] if (filenames and i < len(filenames)) else None
        extracted.append(extract_datasheet_specs(path, filename_override=fname))

    # Build unified specification table
    all_params = list(SPEC_PATTERNS.keys())
    headers = ["Parameter"] + [c["part_name"] for c in extracted]
    rows: List[List[str]] = []

    for param in all_params:
        vals = [c["specs"].get(param, "N/A") for c in extracted]
        if any(v != "N/A" for v in vals):
            rows.append([param] + vals)

    return {
        "components": extracted,
        "headers": headers,
        "comparison_rows": rows,
        "component_count": len(extracted),
    }


def create_sample_datasheet_pdfs(output_dir: str) -> List[str]:
    """Create realistic LM741 and LM358 PDF datasheets using PyMuPDF for quick testing/demos."""
    import pymupdf

    os.makedirs(output_dir, exist_ok=True)
    samples = [
        {
            "filename": "LM741_Datasheet.pdf",
            "title": "LM741 General-Purpose Operational Amplifier",
            "lines": [
                "LM741 General-Purpose Operational Amplifier",
                "Features & Electrical Characteristics (TA = 25°C, VCC = ±15 V)",
                "",
                "Parameter | Typical / Rating",
                "Supply Voltage: ±5 V to ±18 V",
                "Input Offset Voltage: 1.0 mV",
                "Input Bias Current: 80 nA",
                "Slew Rate: 0.5 V/µs",
                "Gain-Bandwidth Product (GBWP): 1.0 MHz",
                "Supply Current: 1.7 mA",
                "CMRR: 90 dB",
                "Operating Temp Range: 0°C to +70°C",
                "Package: PDIP-8, SOIC-8, TO-99",
            ],
        },
        {
            "filename": "LM358_Datasheet.pdf",
            "title": "LM358 Dual Low-Power Operational Amplifier",
            "lines": [
                "LM358 Dual Low-Power Operational Amplifier",
                "Features & Electrical Characteristics (TA = 25°C, VCC = 5 V)",
                "",
                "Parameter | Typical / Rating",
                "Supply Voltage: 3 V to 32 V",
                "Input Offset Voltage: 2.0 mV",
                "Input Bias Current: 45 nA",
                "Slew Rate: 0.3 V/µs",
                "Gain-Bandwidth Product (GBWP): 0.7 MHz",
                "Supply Current: 0.7 mA",
                "CMRR: 85 dB",
                "Operating Temp Range: 0°C to +70°C",
                "Package: PDIP-8, SOIC-8, TSSOP-8",
            ],
        },
    ]

    paths: List[str] = []
    for item in samples:
        out_path = os.path.join(output_dir, item["filename"])
        doc = pymupdf.open()
        page = doc.new_page()
        y = 60
        for line in item["lines"]:
            page.insert_text((50, y), line, fontsize=12 if y == 60 else 10.5)
            y += 22
        doc.save(out_path)
        doc.close()
        paths.append(out_path)

    return paths
