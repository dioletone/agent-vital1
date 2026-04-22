"""
tools/sqi_tools.py

vital-sqi wrappers exposed as agent tools.
SQI = Signal Quality Index — validates whether a wearable signal
is reliable enough for clinical analysis before running HRV/SpO2.
"""

from __future__ import annotations
import numpy as np
from typing import Optional

try:
    from smolagents import tool
except ImportError:
    def tool(fn): return fn


class SQIResult(tuple):
    """
    Return type for compute_sqi.
    Behaves as both a 2-tuple (score, details) AND a dict-like object.

    Supports all LLM access patterns:
      score, details = compute_sqi(...)         # tuple unpack
      result = compute_sqi(...); result["score"] # dict-key access
      result = compute_sqi(...); result.score    # attribute access
    """

    def __new__(cls, score: float, details: dict):
        obj = super().__new__(cls, (score, details))
        obj._details = details
        obj._score = score
        return obj

    # Attribute access
    @property
    def score(self):      return self._score
    @property
    def sqi_score(self):  return self._score
    @property
    def quality_label(self): return self._details["quality_label"]
    @property
    def quality(self):    return self._details["quality_label"]
    @property
    def sub_scores(self): return self._details["sub_scores"]
    @property
    def recommendation(self): return self._details["recommendation"]

    # Dict-like access: result["score"], result["quality_label"], etc.
    def __getitem__(self, key):
        if isinstance(key, str):
            if key in ("score", "sqi_score"):
                return self._score
            return self._details[key]
        return super().__getitem__(key)   # integer index for tuple unpacking

    def get(self, key, default=None):
        try:
            return self[key]
        except (KeyError, IndexError):
            return default

    def keys(self):   return self._details.keys()
    def values(self): return self._details.values()
    def items(self):  return self._details.items()


@tool
def compute_sqi(signal: list, fs: int = 100, signal_type: str = "ppg") -> tuple:
    """
    Compute Signal Quality Index (SQI) for a physiological signal.

    Uses vital-sqi to assess signal quality across multiple metrics.
    SQI ranges from 0 (unusable) to 1 (excellent).

    Args:
        signal: Signal as list of floats.
        fs: Sampling frequency in Hz.
        signal_type: "ppg" or "ecg".

    Returns:
        Tuple of (sqi_score, details):
          - sqi_score: float (0–1, overall quality)
          - details: dict with keys quality_label, sub_scores, recommendation

    Example:
        sqi_score, details = compute_sqi(signal, fs=100, signal_type="ppg")
        print(sqi_score)               # e.g. 0.98
        print(details["quality_label"]) # "good"
    """
    from vital_sqi import sqi_mapping

    sig = np.array(signal)

    # Select metrics appropriate for signal type
    if signal_type == "ecg":
        metrics = ["kurtosis_sqi", "skewness_sqi", "signal_to_noise_sqi",
                   "ectopic_sqi", "correlogram_sqi"]
    else:
        metrics = ["kurtosis_sqi", "skewness_sqi", "signal_to_noise_sqi",
                   "perfusion_sqi", "entropy_sqi"]

    sub_scores = {}
    for name in metrics:
        if name not in sqi_mapping:
            continue
        try:
            val = sqi_mapping[name](sig)
            if isinstance(val, (int, float)) and not np.isnan(val):
                sub_scores[name] = round(float(val), 3)
        except Exception:
            pass

    def normalise(name, val):
        """Map raw SQI metric value to 0–1 quality score."""
        if name == "kurtosis_sqi":
            return max(0.0, min(1.0, 1.0 - abs(val) / 20.0))
        if name == "signal_to_noise_sqi":
            return max(0.0, min(1.0, val / 20.0))
        if name in ("skewness_sqi",):
            return max(0.0, min(1.0, 1.0 - abs(val) / 5.0))
        if name == "entropy_sqi":
            return max(0.0, min(1.0, val))
        return 0.5

    normed = [normalise(n, v) for n, v in sub_scores.items()]
    overall = float(np.mean(normed)) if normed else 0.5

    if overall >= 0.7:
        label = "good"
        recommendation = "Signal is suitable for clinical analysis."
    elif overall >= 0.5:
        label = "acceptable"
        recommendation = ("Signal is usable but interpret results with caution. "
                          "Consider collecting a longer recording.")
    else:
        label = "poor"
        recommendation = ("Signal quality is too low for reliable analysis. "
                          "Check sensor placement and reduce motion artifacts.")

    score = round(overall, 3)
    details = {
        "sqi_score": score,
        "score": score,
        "quality_label": label,
        "quality": label,
        "sub_scores": sub_scores,
        "recommendation": recommendation,
    }
    return SQIResult(score, details)


@tool
def compute_sqi_windowed(
    signal: list,
    fs: int = 100,
    window_sec: int = 30,
    step_sec: int = 10,
    signal_type: str = "ppg",
    dataframe_compat: bool = False,
) -> dict:
    """
    Compute SQI over sliding windows of a long signal.

    Useful for long recordings (e.g. overnight or ICU monitoring) where
    quality varies over time. Returns per-window scores so the agent can
    select only high-quality segments for analysis.

    Format note (Phase 1 → Phase 3 alignment):
      Default output uses time-based windows (start_sec/end_sec) and an
      aggregate sqi_score per window. This differs from vital_sqi.extract_sqi
      which returns a DataFrame with rows=segments, cols=individual metric names
      and sample-based start_idx/end_idx. Set dataframe_compat=True to get
      output that mirrors extract_sqi's column structure (per-metric values +
      start_idx/end_idx), making the output directly usable with classify_segments.
      Phase 3 will use vital_sqi.extract_sqi directly instead of this tool.

    Args:
        signal: Signal as list of floats.
        fs: Sampling frequency in Hz.
        window_sec: Window length in seconds.
        step_sec: Step between windows in seconds.
        signal_type: "ppg" or "ecg".
        dataframe_compat: If True, return per-metric values with start_idx/end_idx
            keys matching vital_sqi.extract_sqi column format. Default False.

    Returns:
        A single dict (NOT a tuple). Always assign as: result = compute_sqi_windowed(...)
        Default keys:
          - windows: list of dicts, each with: start_sec, end_sec, sqi_score, quality_label
          - good_windows: list of [start_sec, end_sec] pairs with SQI >= 0.5
          - mean_sqi: float
          - pct_good_windows: float (percentage of windows with acceptable quality)
          - total_windows: int
        With dataframe_compat=True, also includes:
          - segments: list of dicts with start_idx, end_idx, and one key per SQI metric
            (mirrors vital_sqi.extract_sqi column layout for use with classify_segments)

    Example:
        result       = compute_sqi_windowed(signal, fs=100, window_sec=30, step_sec=10)
        mean_sqi     = result["mean_sqi"]
        good_windows = result["good_windows"]
    """
    sig = np.array(signal)
    win_samples  = int(window_sec * fs)
    step_samples = int(step_sec * fs)

    if signal_type == "ecg":
        metric_names = ["kurtosis_sqi", "skewness_sqi", "signal_to_noise_sqi",
                        "ectopic_sqi", "correlogram_sqi"]
    else:
        metric_names = ["kurtosis_sqi", "skewness_sqi", "signal_to_noise_sqi",
                        "perfusion_sqi", "entropy_sqi"]

    windows = []
    segments_compat = []
    i = 0
    while i + win_samples <= len(sig):
        segment = sig[i: i + win_samples]
        score, details = compute_sqi(segment.tolist(), fs=fs, signal_type=signal_type)
        windows.append({
            "start_sec":     round(i / fs, 1),
            "end_sec":       round((i + win_samples) / fs, 1),
            "sqi_score":     score,
            "quality_label": details["quality_label"],
        })
        if dataframe_compat:
            # Mirror vital_sqi.extract_sqi column layout:
            # start_idx, end_idx, <metric_name_1>, <metric_name_2>, ...
            row = {"start_idx": i, "end_idx": i + win_samples}
            row.update(details.get("sub_scores", {}))
            # Ensure all expected metric columns are present (None if not computed)
            for m in metric_names:
                row.setdefault(m, None)
            segments_compat.append(row)
        i += step_samples

    good_windows = [
        [w["start_sec"], w["end_sec"]]
        for w in windows if w["sqi_score"] >= 0.5
    ]
    mean_sqi = np.mean([w["sqi_score"] for w in windows]) if windows else 0.0
    pct_good = 100 * len(good_windows) / len(windows) if windows else 0.0

    result = {
        "windows": windows,
        "good_windows": good_windows,
        "mean_sqi": round(float(mean_sqi), 3),
        "pct_good_windows": round(float(pct_good), 1),
        "total_windows": len(windows),
    }
    if dataframe_compat:
        result["segments"] = segments_compat   # extract_sqi-compatible rows
        result["extract_sqi_columns"] = ["start_idx", "end_idx"] + metric_names
    return result
