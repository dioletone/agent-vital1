"""
tools/hemodynamic_tools.py

Stub tools for fluid_response_monitoring task plan.
These return placeholder results so the pipeline runs end-to-end without crashing.
Each stub is clearly marked NOT_IMPLEMENTED so the agent knows the values
are not real and should not be used for clinical decisions.

Phase 2 work: replace stubs with real vitalDSP implementations.
"""

from __future__ import annotations
import numpy as np

try:
    from smolagents import tool
except ImportError:
    def tool(fn): return fn


@tool
def extract_ppg_ac_features(signal: list, fs: int = 100) -> dict:
    """
    Extract AC (pulsatile) component features from a PPG signal.

    Computes pulse amplitude variation (PAV), perfusion index (PI),
    and respiratory variation in pulse amplitude.

    Args:
        signal: PPG signal as list of floats.
        fs: Sampling frequency in Hz.

    Returns:
        dict with keys:
          - pulse_amplitude_variation: float (PAV, 0–1)
          - perfusion_index: float (AC/DC ratio)
          - respiratory_variation_pct: float
          - status: "ok" | "not_implemented"
          - note: str
    """
    # STUB — Phase 2: implement using vitalDSP AC/DC decomposition
    sig = np.array(signal)
    ac_amplitude = float(np.percentile(sig, 95) - np.percentile(sig, 5))
    dc_mean = float(np.mean(np.abs(sig)))
    pi = ac_amplitude / (dc_mean + 1e-8)

    return {
        "pulse_amplitude_variation": round(min(pi * 0.1, 1.0), 3),
        "perfusion_index": round(pi, 3),
        "respiratory_variation_pct": None,   # requires respiratory detection
        "status": "not_implemented",
        "note": "Stub result — respiratory variation not yet computed. Phase 2.",
    }


@tool
def compute_ptt(
    ecg_signal: list,
    ppg_signal: list,
    fs_ecg: int = 500,
    fs_ppg: int = 100,
) -> dict:
    """
    Compute Pulse Transit Time (PTT) from ECG R-peak to PPG systolic peak.

    PTT inversely correlates with blood pressure — shorter PTT = higher BP.
    Requires both ECG and PPG signals aligned in time.

    Args:
        ecg_signal: ECG signal as list of floats.
        ppg_signal: PPG signal as list of floats.
        fs_ecg: ECG sampling frequency in Hz.
        fs_ppg: PPG sampling frequency in Hz.

    Returns:
        dict with keys:
          - ptt_ms: float | None (mean pulse transit time in ms)
          - ptt_std_ms: float | None
          - n_beats: int
          - status: "ok" | "not_implemented"
    """
    # STUB — Phase 2: implement R-peak detection + PPG peak alignment
    return {
        "ptt_ms": None,
        "ptt_std_ms": None,
        "n_beats": 0,
        "status": "not_implemented",
        "note": "PTT computation requires R-peak / PPG peak alignment. Phase 2.",
    }


@tool
def extract_respiratory_features(signal: list, fs: int = 100) -> dict:
    """
    Detect respiratory rate and respiratory sinus arrhythmia from PPG.

    Uses amplitude modulation of the PPG pulsatile component as a
    surrogate respiratory signal.

    Args:
        signal: PPG signal as list of floats.
        fs: Sampling frequency in Hz.

    Returns:
        dict with keys:
          - respiratory_rate_bpm: float
          - rsa_ms: float | None (respiratory sinus arrhythmia amplitude)
          - status: "ok" | "not_implemented"
    """
    # STUB — Phase 2: implement FFT-based respiratory rate from PPG modulation
    sig = np.array(signal)
    duration_sec = len(sig) / fs

    # Rough estimate: count zero crossings in 0.1–0.5 Hz band as proxy
    # This is not clinically valid — placeholder only
    rough_rr = 15.0 if duration_sec > 30 else None

    return {
        "respiratory_rate_bpm": rough_rr,
        "rsa_ms": None,
        "status": "not_implemented",
        "note": "Respiratory rate is a rough stub estimate. Phase 2.",
    }


@tool
def estimate_fluid_responsiveness(
    pulse_amplitude_variation: float,
    respiratory_rate_bpm: float = None,
    ptt_ms: float = None,
) -> dict:
    """
    Estimate fluid responsiveness from PPG-derived indices.

    Uses pulse pressure variation (PPV) proxy from PPG amplitude variation.
    Score > 0.13 suggests fluid responsiveness in mechanically ventilated patients.

    Args:
        pulse_amplitude_variation: PAV from extract_ppg_ac_features.
        respiratory_rate_bpm: From extract_respiratory_features (optional).
        ptt_ms: Pulse transit time from compute_ptt (optional).

    Returns:
        dict with keys:
          - fluid_responsiveness_score: float (0–1)
          - fluid_responsive: bool (score > 0.13)
          - confidence: str
          - status: "ok" | "not_implemented"
    """
    # STUB — Phase 2: validated fluid responsiveness model
    # Using PAV as a direct proxy (not validated)
    score = float(pulse_amplitude_variation) if pulse_amplitude_variation else 0.0
    score = min(max(score, 0.0), 1.0)

    return {
        "fluid_responsiveness_score": round(score, 3),
        "fluid_responsive": score > 0.13,
        "confidence": "low",
        "status": "not_implemented",
        "note": "Score is a PAV proxy only — not clinically validated. Phase 2.",
    }
