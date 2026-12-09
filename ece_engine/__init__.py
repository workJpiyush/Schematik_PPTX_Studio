"""
ece_engine - Deterministic Electronics & Communication Engineering (ECE) Modules.

Provides non-LLM, mathematically verifiable algorithms for:
1. Circuit schematic image processing & component recognition (OpenCV)
2. Deterministic circuit parameter calculation & Bode plot generation (SciPy/NumPy)
3. Time- & frequency-domain signal/waveform DSP (FFT, SNR, THD, Butterworth filtering)
4. Electronic component datasheet extraction & specification comparison (PyMuPDF)
"""

from .circuit_vision import analyze_circuit_image, analyze_circuit_hybrid, generate_sample_circuit_image
from .circuit_calculator import calculate_circuit_parameters, verify_circuit_claims
from .signal_dsp import analyze_waveform_signal, generate_sample_signal
from .datasheet_analyzer import extract_datasheet_specs, compare_datasheets
from .pcb_semantic_designer import design_pcb_from_requirement

__all__ = [
    "analyze_circuit_image",
    "analyze_circuit_hybrid",
    "generate_sample_circuit_image",
    "calculate_circuit_parameters",
    "verify_circuit_claims",
    "analyze_waveform_signal",
    "generate_sample_signal",
    "extract_datasheet_specs",
    "compare_datasheets",
    "design_pcb_from_requirement",
]
