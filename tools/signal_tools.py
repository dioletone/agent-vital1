"""
tools/signal_tools.py

vitalDSP wrappers exposed as agent tools.
Each function has a clear docstring — the agent uses these docstrings
to understand what the tool does and when to call it.

Tool pattern:
  - Accept simple types (str, int, float, list) not raw numpy arrays
    so the LLM can reason about arguments easily.
  - Return dicts (JSON-serializable) so results can be stored in memory
    and passed between steps.
  - Never crash silently — raise with a clear message so the agent
    can decide to retry, skip, or abort.
"""

from __future__ import annotations
import json
import numpy as np
import pandas as pd
from pathlib import Path
from typing import Optional


# ---------------------------------------------------------------------------
# Smolagents tool decorator (swap for your framework if not using smolagents)
# ---------------------------------------------------------------------------
try:
    from smolagents import tool
except ImportError:
    # Fallback: plain decorator that does nothing, for testing without smolagents
    def tool(fn):
        return fn


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------

@tool
def load_signal_file(signal_path: str, column: str = "ppg", fs: int = 100) -> tuple:
    """
    Load a physiological signal from a CSV or Parquet file.

    Args:
        signal_path: Path to the signal file. Supports .csv and .parquet.
        column: Column name containing the signal values.
                For multi-channel files use comma-separated names e.g. "red,ir".
        fs: Sampling frequency in Hz. Used to build time axis.

    Returns:
        Tuple of (signal, metadata):
          - signal: list of float (single channel) or dict of lists (multi-channel)
          - metadata: dict with keys fs, n_samples, duration_sec,
                      columns_available, signal_path

    Example:
        signal, metadata = load_signal_file("data/raw/ppg_clean.csv", column="ppg", fs=100)
        print(metadata["duration_sec"])   # e.g. 300.0
    """
    path = Path(signal_path)
    if not path.exists():
        raise FileNotFoundError(f"Signal file not found: {signal_path}")

    if path.suffix == ".parquet":
        df = pd.read_parquet(path)
    elif path.suffix in (".csv", ".txt"):
        df = pd.read_csv(path)
    else:
        raise ValueError(f"Unsupported file format: {path.suffix}. Use .csv or .parquet")

    columns = [c.strip() for c in column.split(",")]
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise ValueError(
            f"Columns {missing} not found in file. "
            f"Available columns: {list(df.columns)}"
        )

    if len(columns) == 1:
        signal = df[columns[0]].dropna().tolist()
    else:
        signal = {c: df[c].dropna().tolist() for c in columns}

    n_samples = len(df[columns[0]])
    metadata = {
        "fs": fs,
        "n_samples": n_samples,
        "duration_sec": round(n_samples / fs, 2),
        "columns_available": list(df.columns),
        "signal_path": str(signal_path),
    }
    return signal, metadata


# ---------------------------------------------------------------------------
# Preprocessing
# ---------------------------------------------------------------------------

@tool
def preprocess_ppg(signal: list, fs: int = 100, signal_type: str = "ppg") -> dict:
    """
    Preprocess a raw PPG or ECG signal using vitalDSP.

    Steps:
      1. Bandpass filter:
         - PPG: 0.5–8 Hz (removes baseline wander and high-freq noise)
         - ECG: 0.5–40 Hz (keeps QRS energy, removes baseline + muscle noise)
      2. Normalize to zero mean, unit variance
      3. Peak detection (systolic peaks for PPG / R-peaks for ECG)

    Args:
        signal: Raw signal as list of floats.
        fs: Sampling frequency in Hz.
        signal_type: "ppg" or "ecg". Controls preprocessing bandpass.

    Returns:
        A single dict (NOT a tuple). Always assign as: result = preprocess_ppg(...)
        Keys:
          - filtered_signal: list of float
          - peaks_indices: list of int (sample indices of detected peaks)
          - rr_intervals_ms: list of float (inter-peak intervals in ms)
          - heart_rate_bpm: float (mean HR from peaks)
          - n_peaks: int

    Example:
        result = preprocess_ppg(signal, fs=100)
        rr_ms  = result["rr_intervals_ms"]
        hr     = result["heart_rate_bpm"]
    """
    from vitalDSP.preprocess.preprocess_operations import preprocess_signal
    from vitalDSP.physiological_features.beat_to_beat import BeatToBeatAnalysis
    from scipy.signal import find_peaks

    sig = np.array(signal)
    st = (signal_type or "ppg").lower().strip()
    if st not in ("ppg", "ecg"):
        raise ValueError(f"signal_type must be 'ppg' or 'ecg' (got: {signal_type!r})")

    highcut = 40.0 if st == "ecg" else 8.0
    filtered = preprocess_signal(sig, sampling_rate=fs, lowcut=0.5, highcut=highcut)
    filtered = (filtered - np.mean(filtered)) / (np.std(filtered) + 1e-8)

    min_dist = max(int(fs * 0.4), 1)   # min 0.4s between peaks (≤150 bpm)
    peaks, _ = find_peaks(filtered, distance=min_dist, height=0)

    rr_ms = np.diff(peaks).astype(float) / fs * 1000
    hr = float(60000 / np.mean(rr_ms)) if len(rr_ms) > 0 else None

    return {
        "filtered_signal": filtered.tolist(),
        "peaks_indices": peaks.tolist(),
        "rr_intervals_ms": rr_ms.tolist(),
        "heart_rate_bpm": round(hr, 1) if hr else None,
        "n_peaks": len(peaks),
    }


# ---------------------------------------------------------------------------
# HRV feature extraction
# ---------------------------------------------------------------------------

@tool
def extract_hrv_features(
    rr_intervals_ms: Optional[list] = None,
    fs: int = 100,
    signal: Optional[list] = None,   # alias: accepts preprocess_ppg() dict or RR list
) -> dict:
    """
    Extract HRV (Heart Rate Variability) features from RR interval series.

    Computes time-domain and frequency-domain HRV metrics using vitalDSP.

    Args:
        rr_intervals_ms: List of RR intervals in milliseconds, OR the dict
            returned by preprocess_ppg() — rr_intervals_ms will be extracted
            automatically in that case.
        fs: Original signal sampling frequency (used for freq-domain HRV).
        signal: Alias for rr_intervals_ms. Accepts the same types. Use
            either rr_intervals_ms or signal, not both.

    Returns:
        A single dict (NOT a tuple). Always assign as: result = extract_hrv_features(...)
        Keys (time domain):
            - mean_rr_ms, sdnn_ms, rmssd_ms, pnn50_pct, mean_hr_bpm
        Keys (frequency domain — may be None if signal too short):
            - lf_power, hf_power, lf_hf_ratio, vlf_power
        Other keys:
          - n_intervals: int
          - analysis_duration_sec: float

    Example:
        preprocessed = preprocess_ppg(signal, fs=100)
        result = extract_hrv_features(preprocessed)      # pass the full dict
        # OR: result = extract_hrv_features(preprocessed["rr_intervals_ms"])
        sdnn = result["sdnn_ms"]
    """
    # Resolve alias: signal= is accepted as an alternative to rr_intervals_ms=
    data = signal if signal is not None else rr_intervals_ms
    # If caller passed the full preprocess_ppg() output dict, unwrap it
    if isinstance(data, dict):
        data = data.get("rr_intervals_ms", [])
    rr_intervals_ms = data
    from vitalDSP.physiological_features.beat_to_beat import BeatToBeatAnalysis
    from vitalDSP.physiological_features.hrv_analysis import HRVFeatures

    rr = np.array(rr_intervals_ms)
    if len(rr) < 2:
        return {"error": "Too few RR intervals for HRV analysis (need ≥ 2).",
                "n_intervals": len(rr)}

    # Reconstruct a dummy peak array from RR intervals (cumulative sum in samples)
    cumulative_samples = np.concatenate([[0], np.cumsum(rr / 1000 * fs)]).astype(int)
    dummy_signal = np.zeros(cumulative_samples[-1] + 1)
    dummy_signal[cumulative_samples] = 1.0

    bba = BeatToBeatAnalysis(dummy_signal, r_peaks=cumulative_samples, fs=fs,
                             signal_type="PPG")
    sdnn  = bba.compute_sdnn()
    rmssd = bba.compute_rmssd()
    pnn50 = bba.compute_pnn50()
    hr_vals = bba.compute_hr()

    # Frequency domain via HRVFeatures
    try:
        hrv_feat = HRVFeatures(dummy_signal, nn_intervals=rr, fs=fs)
        freq = hrv_feat.compute_all_features()
        lf_power   = freq.get("lf_power")
        hf_power   = freq.get("hf_power")
        lf_hf      = freq.get("lf_hf_ratio")
        vlf_power  = freq.get("vlf_power")
    except Exception:
        lf_power = hf_power = lf_hf = vlf_power = None

    hr_bpm = round(float(np.mean(hr_vals)), 1) if hasattr(hr_vals, '__len__') else round(float(hr_vals), 1)
    return {
        "mean_rr_ms":      round(float(np.mean(rr)), 2),
        "sdnn_ms":         round(float(sdnn), 2),
        "rmssd_ms":        round(float(rmssd), 2),
        "pnn50_pct":       round(float(pnn50), 2),
        "mean_hr_bpm":     hr_bpm,
        "heart_rate_bpm":  hr_bpm,    # alias — matches LLM's natural key access
        "lf_power":        lf_power,
        "hf_power":        hf_power,
        "lf_hf_ratio":     lf_hf,
        "vlf_power":       vlf_power,
        "n_intervals":     len(rr),
        "analysis_duration_sec": round(float(np.sum(rr)) / 1000, 1),
    }


# ---------------------------------------------------------------------------
# SpO2 estimation
# ---------------------------------------------------------------------------

@tool
def estimate_spo2(red_signal: list, ir_signal: list, fs: int = 100) -> dict:
    """
    Estimate blood oxygen saturation (SpO2) from red and infrared PPG channels.

    Uses the ratio-of-ratios (RoR) method via vitalDSP.

    Args:
        red_signal: Red channel PPG signal as list of floats.
        ir_signal: Infrared channel PPG signal as list of floats.
        fs: Sampling frequency in Hz.

    Returns:
        dict with keys:
          - spo2_pct: float (estimated SpO2 percentage, 0–100)
          - perfusion_index: float (AC/DC ratio, higher = better perfusion)
          - confidence: str ("high" | "medium" | "low")
    """
    # SpO2 via ratio-of-ratios (R = (AC_red/DC_red) / (AC_ir/DC_ir))
    # Empirical calibration: SpO2 ≈ 110 - 25 * R  (standard pulse oximetry formula)
    red = np.array(red_signal)
    ir  = np.array(ir_signal)

    def ac_dc(s: np.ndarray):
        dc = np.mean(np.abs(s))
        ac = float(np.percentile(s, 95) - np.percentile(s, 5))
        return ac, max(dc, 1e-8)

    ac_red, dc_red = ac_dc(red)
    ac_ir,  dc_ir  = ac_dc(ir)

    ratio = (ac_red / dc_red) / (ac_ir / dc_ir + 1e-8)
    spo2  = max(0.0, min(100.0, 110.0 - 25.0 * ratio))
    pi    = ac_ir / dc_ir   # perfusion index from IR channel

    confidence = "high" if pi > 0.5 else ("medium" if pi > 0.1 else "low")

    return {
        "spo2_pct": round(float(spo2), 1),
        "perfusion_index": round(float(pi), 3),
        "confidence": confidence,
    }


# ---------------------------------------------------------------------------
# PPG DC layer extraction (for hemodynamic monitoring)
# ---------------------------------------------------------------------------

@tool
def extract_ppg_dc_layer(signal: list, fs: int = 100) -> dict:
    """
    Extract the DC (low-frequency baseline) component of a PPG signal.

    The DC layer reflects slow venous volume changes and peripheral
    vascular tone — useful for fluid responsiveness estimation.

    Lowpass filter cutoff: 0.5 Hz (removes cardiac pulsatile component,
    retains respiratory and vasomotor components).

    Args:
        signal: Raw PPG signal as list of floats.
        fs: Sampling frequency in Hz.

    Returns:
        dict with keys:
          - dc_trend: list of float (downsampled to 10 Hz for efficiency)
          - ac_component: list of float (signal minus DC trend)
          - mean_dc: float
          - dc_variance: float (higher = more volume variation)
    """
    from vitalDSP.preprocess.preprocess_operations import preprocess_signal

    sig = np.array(signal)
    dc = preprocess_signal(sig, sampling_rate=fs, filter_type="bandpass",
                           lowcut=0.001, highcut=0.5,
                           noise_reduction_method="moving_average")
    ac = sig - dc

    # downsample DC trend to 10 Hz
    downsample_factor = max(1, fs // 10)
    dc_downsampled = dc[::downsample_factor].tolist()

    return {
        "dc_trend": dc_downsampled,
        "ac_component": ac.tolist(),
        "mean_dc": round(float(np.mean(dc)), 4),
        "dc_variance": round(float(np.var(dc)), 6),
    }


# ---------------------------------------------------------------------------
# Clinical threshold checker
# ---------------------------------------------------------------------------

@tool
def check_clinical_thresholds(
    heart_rate_bpm: Optional[float] = None,
    spo2_pct: Optional[float] = None,
    sqi_score: Optional[float] = None,
    config_path: str = "config.yaml",
    # Short-name aliases — accepted in addition to the full names above
    heart_rate: Optional[float] = None,
    spo2: Optional[float] = None,
    sqi: Optional[float] = None,
    hr: Optional[float] = None,          # alias for heart_rate_bpm
    hrv: Optional[dict] = None,          # accepted but unused (LLM may pass full HRV dict)
    hrv_features: Optional[dict] = None, # alias for hrv
    patient_id: Optional[str] = None,    # accepted but unused (LLM may pass from prompt)
    # Optional threshold overrides (defaults from config.yaml if not provided)
    hr_min: Optional[float] = None,
    hr_max: Optional[float] = None,
    spo2_min: Optional[float] = None,
    sqi_min: Optional[float] = None,
) -> dict:
    """
    Check extracted features against clinical safety thresholds.

    Reads thresholds from config.yaml. Returns a list of flags for any
    values outside normal range.

    Args:
        heart_rate_bpm: Mean heart rate in BPM. Pass None to skip.
        spo2_pct: SpO2 percentage. Pass None to skip.
        sqi_score: Signal quality index 0–1. Pass None to skip.
        config_path: Path to config.yaml.
        heart_rate: Alias for heart_rate_bpm. Use either, not both.
        spo2: Alias for spo2_pct. Use either, not both.
        sqi: Alias for sqi_score. Use either, not both.
        hr: Alias for heart_rate_bpm. Use either, not both.
        hrv: Accepted but unused. Pass the full HRV dict here if needed; values are ignored.
        hrv_features: Alias for hrv. Accepted but unused.
        patient_id: Accepted but unused. Pass the patient identifier here if convenient; it is ignored.
        hr_min: Override minimum HR threshold (default from config).
        hr_max: Override maximum HR threshold (default from config).
        spo2_min: Override minimum SpO2 threshold (default from config).
        sqi_min: Override minimum SQI threshold (default from config).

    Returns:
        A single dict (NOT a tuple). Keys:
          - flags: list of str (empty if all values within range)
          - severity: str ("none" | "warning" | "critical")
          - summary: str (human-readable summary)

    Example:
        result = check_clinical_thresholds(heart_rate_bpm=72.0, spo2_pct=98.0, sqi_score=0.85)
        flags = result["flags"]
    """
    import yaml

    # Resolve aliases (priority: full name > short alias > hr alias)
    heart_rate_bpm = heart_rate_bpm if heart_rate_bpm is not None else (heart_rate if heart_rate is not None else hr)
    spo2_pct       = spo2_pct       if spo2_pct       is not None else spo2
    sqi_score      = sqi_score      if sqi_score       is not None else sqi
    # Guard: if value looks like an RR interval in ms (> 300ms = < 200 bpm), convert
    if heart_rate_bpm is not None and heart_rate_bpm > 300:
        heart_rate_bpm = round(60000 / heart_rate_bpm, 1)

    with open(config_path) as f:
        cfg = yaml.safe_load(f)

    thr = cfg.get("thresholds", {})
    flags = []

    _hr_min  = hr_min  if hr_min  is not None else thr.get("hr_min",   40)
    _hr_max  = hr_max  if hr_max  is not None else thr.get("hr_max",  200)
    _spo2min = spo2_min if spo2_min is not None else thr.get("spo2_min", 88)
    _sqimin  = sqi_min if sqi_min  is not None else thr.get("sqi_min",  0.5)

    if heart_rate_bpm is not None:
        if heart_rate_bpm < _hr_min:
            flags.append(f"bradycardia (HR={heart_rate_bpm:.1f} bpm)")
        elif heart_rate_bpm > _hr_max:
            flags.append(f"tachycardia (HR={heart_rate_bpm:.1f} bpm)")

    if spo2_pct is not None and spo2_pct < _spo2min:
        flags.append(f"hypoxemia (SpO2={spo2_pct:.1f}%)")

    if sqi_score is not None and sqi_score < _sqimin:
        flags.append(f"poor_signal_quality (SQI={sqi_score:.2f})")

    if any("hypoxemia" in f or "critical" in f for f in flags):
        severity = "critical"
    elif flags:
        severity = "warning"
    else:
        severity = "none"

    summary = (
        "All values within normal range."
        if not flags
        else "Flags detected: " + "; ".join(flags)
    )

    return {"flags": flags, "severity": severity, "summary": summary}


# ---------------------------------------------------------------------------
# Report builder
# ---------------------------------------------------------------------------

@tool
def build_report(
    patient_id: str = None,
    signal_path: str = "",
    
    fs: int = 100,
    sqi: dict = None,
    hrv: dict = None,
    spo2_pct: float = None,
    heart_rate_bpm: float = None,
    flags: list = None,
    confidence: str = "medium",
    notes: str = "",
    extra: dict = None,
    timestamp: str = None,   # optional override — if None, uses datetime.now()
    sqi_windows: dict = None,  # accepted directly (ECG task plan output_schema field)
) -> dict:
    """
    Compile all analysis results into a structured report.

    Call this as the final step of any task plan after all features have
    been extracted and thresholds checked. Matches the output_schema
    defined in the task plan YAML.

    Args:
        patient_id: Optional patient identifier string.
        signal_path: Path to the source signal file.
        fs: Sampling frequency used for analysis.
        sqi: Dict from compute_sqi — keys: sqi_score, quality_label, sub_scores.
        hrv: Dict from extract_hrv_features — HRV metrics.
        spo2_pct: SpO2 percentage from estimate_spo2, or None if not available.
        heart_rate_bpm: Mean heart rate in BPM.
        flags: List of flag strings from check_clinical_thresholds.
        confidence: "high" | "medium" | "low" — based on SQI and data length.
        notes: Free-text notes from the agent about the analysis.
        extra: Any additional task-specific fields (e.g. fluid responsiveness).
        timestamp: ISO 8601 timestamp string. If None, uses current datetime.
        sqi_windows: Dict from compute_sqi_windowed. Stored directly in report under "sqi_windows" key.

    Returns:
        dict matching the task plan output_schema, ready to be saved as JSON.
    """
    from datetime import datetime

    # Unwrap SQIResult tuple if the caller passed compute_sqi() output directly
    if isinstance(sqi, tuple) and len(sqi) == 2 and isinstance(sqi[1], dict):
        sqi = sqi[1]
    sqi_score = (sqi or {}).get("sqi_score", None)
    if confidence == "medium" and sqi_score is not None:
        if sqi_score >= 0.7:
            confidence = "high"
        elif sqi_score < 0.5:
            confidence = "low"

    report = {
        "patient_id": patient_id,
        "timestamp": timestamp or datetime.now().isoformat(),
        "signal_path": signal_path,
        "fs": fs,
        "sqi": sqi or {},
        "hrv": hrv or {},
        "spo2_pct": spo2_pct,
        "heart_rate_bpm": heart_rate_bpm,
        "flags": flags or [],
        "confidence": confidence,
        "notes": notes,
    }
    if extra:
        report.update(extra)
    if sqi_windows is not None:
        report["sqi_windows"] = sqi_windows
    return report
