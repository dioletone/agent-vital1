"""
tests/test_tools.py

Standalone tests for signal tools — no LLM required.
Run before wiring up the agent to confirm your vitalDSP / vital-sqi
installs are working correctly.

Usage:
  pytest tests/test_tools.py -v
  python tests/test_tools.py       # without pytest
"""

import sys
import json
import numpy as np
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))


# ---------------------------------------------------------------------------
# Generate synthetic test signal (no real data needed)
# ---------------------------------------------------------------------------

def synthetic_ppg(duration_sec: int = 30, fs: int = 100, hr_bpm: float = 70) -> list:
    """Generate a clean synthetic PPG-like signal."""
    t = np.linspace(0, duration_sec, duration_sec * fs)
    hr_hz = hr_bpm / 60
    # Fundamental + harmonics to mimic PPG shape
    signal = (
        0.6 * np.sin(2 * np.pi * hr_hz * t)
        + 0.2 * np.sin(2 * np.pi * 2 * hr_hz * t)
        + 0.05 * np.random.randn(len(t))  # light noise
    )
    return signal.tolist()


def save_test_csv(path: str = "data/raw/test_ppg.csv"):
    """Save synthetic signal to CSV for testing load_signal_file."""
    import pandas as pd
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    sig = synthetic_ppg()
    pd.DataFrame({"ppg": sig}).to_csv(path, index=False)
    return path


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_load_signal():
    print("\n[test] load_signal_file")
    from tools.signal_tools import load_signal_file

    csv_path = save_test_csv()
    signal, metadata = load_signal_file(signal_path=csv_path, column="ppg", fs=100)

    assert isinstance(signal, list)
    assert metadata["fs"] == 100
    assert metadata["n_samples"] == 3000
    assert metadata["duration_sec"] == 30.0
    print(f"  ✓ Loaded {metadata['n_samples']} samples, {metadata['duration_sec']}s")


def test_preprocess_ppg():
    print("\n[test] preprocess_ppg")
    from tools.signal_tools import preprocess_ppg

    signal = synthetic_ppg(duration_sec=30, fs=100, hr_bpm=70)
    result = preprocess_ppg(signal, fs=100)

    assert "filtered_signal" in result
    assert "peaks_indices" in result
    assert result["n_peaks"] > 0
    assert result["heart_rate_bpm"] is not None
    print(f"  ✓ Detected {result['n_peaks']} peaks, HR={result['heart_rate_bpm']} bpm")


def test_extract_hrv():
    print("\n[test] extract_hrv_features")
    from tools.signal_tools import preprocess_ppg, extract_hrv_features

    signal = synthetic_ppg(duration_sec=60, fs=100, hr_bpm=70)
    pp = preprocess_ppg(signal, fs=100)
    result = extract_hrv_features(pp["rr_intervals_ms"], fs=100)

    assert "sdnn_ms" in result
    assert result["n_intervals"] > 10
    print(f"  ✓ SDNN={result['sdnn_ms']}ms, RMSSD={result['rmssd_ms']}ms")


def test_threshold_checker():
    print("\n[test] check_clinical_thresholds")
    from tools.signal_tools import check_clinical_thresholds

    # Normal values → no flags
    r1 = check_clinical_thresholds(heart_rate_bpm=72.0, spo2_pct=98.0, sqi_score=0.8)
    assert r1["flags"] == []
    assert r1["severity"] == "none"
    print(f"  ✓ Normal: {r1['summary']}")

    # Bradycardia + low SpO2
    r2 = check_clinical_thresholds(heart_rate_bpm=35.0, spo2_pct=85.0, sqi_score=0.9)
    assert len(r2["flags"]) >= 2
    print(f"  ✓ Flagged: {r2['flags']}")


def test_dc_layer():
    print("\n[test] extract_ppg_dc_layer")
    from tools.signal_tools import extract_ppg_dc_layer

    signal = synthetic_ppg(duration_sec=30, fs=100)
    result = extract_ppg_dc_layer(signal, fs=100)

    assert "dc_trend" in result
    assert len(result["dc_trend"]) < len(signal)  # downsampled
    print(f"  ✓ DC trend length: {len(result['dc_trend'])} (downsampled from {len(signal)})")


def test_compute_sqi():
    print("\n[test] compute_sqi")
    from tools.sqi_tools import compute_sqi

    # Clean signal → expect acceptable/good quality
    signal = synthetic_ppg(duration_sec=30, fs=100, hr_bpm=70)
    score, details = compute_sqi(signal, fs=100, signal_type="ppg")

    assert isinstance(score, float)
    assert 0.0 <= score <= 1.0
    assert details["quality_label"] in ("good", "acceptable", "poor")
    assert "recommendation" in details
    assert isinstance(details["sub_scores"], dict)
    print(f"  ✓ SQI={score} ({details['quality_label']})")


def test_compute_sqi_windowed():
    print("\n[test] compute_sqi_windowed")
    from tools.sqi_tools import compute_sqi_windowed

    # 90-second signal → expect 3+ windows at 30s/10s step
    signal = synthetic_ppg(duration_sec=90, fs=100, hr_bpm=70)
    result = compute_sqi_windowed(signal, fs=100, window_sec=30,
                                  step_sec=10, signal_type="ppg")

    assert "windows" in result
    assert result["total_windows"] >= 3
    assert 0.0 <= result["mean_sqi"] <= 1.0
    assert 0.0 <= result["pct_good_windows"] <= 100.0
    assert isinstance(result["good_windows"], list)
    # Each window has required keys
    for w in result["windows"]:
        assert "start_sec" in w and "end_sec" in w
        assert "sqi_score" in w and "quality_label" in w
    print(f"  ✓ {result['total_windows']} windows, mean SQI={result['mean_sqi']}, "
          f"{result['pct_good_windows']}% good")


def test_compute_sqi_windowed_dataframe_compat():
    """
    Verify that dataframe_compat=True output mirrors vital_sqi.extract_sqi
    column layout: start_idx, end_idx, <metric_name_1>, ...

    Phase 3 will call vital_sqi.extract_sqi directly; this mode ensures our
    windowed wrapper produces equivalent column structure for classifier use.
    """
    print("\n[test] compute_sqi_windowed — dataframe_compat=True")
    from tools.sqi_tools import compute_sqi_windowed

    EXPECTED_PPG_METRICS = [
        "kurtosis_sqi", "skewness_sqi", "signal_to_noise_sqi",
        "perfusion_sqi", "entropy_sqi",
    ]
    EXPECTED_ECG_METRICS = [
        "kurtosis_sqi", "skewness_sqi", "signal_to_noise_sqi",
        "ectopic_sqi", "correlogram_sqi",
    ]

    signal = synthetic_ppg(duration_sec=90, fs=100, hr_bpm=70)
    result = compute_sqi_windowed(
        signal, fs=100, window_sec=30, step_sec=10,
        signal_type="ppg", dataframe_compat=True,
    )

    # ── Top-level compat keys ──────────────────────────────────────────────
    assert "segments" in result, "dataframe_compat=True must include 'segments' key"
    assert "extract_sqi_columns" in result, "must include 'extract_sqi_columns' key"

    expected_cols = ["start_idx", "end_idx"] + EXPECTED_PPG_METRICS
    assert result["extract_sqi_columns"] == expected_cols, (
        f"extract_sqi_columns mismatch.\n"
        f"  got:      {result['extract_sqi_columns']}\n"
        f"  expected: {expected_cols}"
    )

    # ── Per-segment row structure ──────────────────────────────────────────
    assert len(result["segments"]) == result["total_windows"], (
        "segment count must equal total_windows"
    )
    for i, seg in enumerate(result["segments"]):
        assert "start_idx" in seg, f"segment {i} missing start_idx"
        assert "end_idx" in seg, f"segment {i} missing end_idx"
        assert seg["end_idx"] > seg["start_idx"], f"segment {i} end_idx <= start_idx"
        for col in EXPECTED_PPG_METRICS:
            assert col in seg, f"segment {i} missing metric column '{col}'"

    # ── Sample-index alignment: start_idx must match time-based windows ───
    for i, (seg, win) in enumerate(zip(result["segments"], result["windows"])):
        expected_start = int(win["start_sec"] * 100)   # fs=100
        assert seg["start_idx"] == expected_start, (
            f"segment {i}: start_idx={seg['start_idx']} "
            f"does not match start_sec={win['start_sec']} * fs"
        )

    # ── Cross-check against vital_sqi.sqi_mapping columns (if importable) ─
    try:
        from vital_sqi import sqi_mapping
        for metric in EXPECTED_PPG_METRICS:
            assert metric in sqi_mapping, (
                f"PPG metric '{metric}' not found in vital_sqi.sqi_mapping — "
                "update EXPECTED_PPG_METRICS to match library"
            )
        print(f"  ✓ All {len(EXPECTED_PPG_METRICS)} PPG metric names confirmed in vital_sqi.sqi_mapping")
    except ImportError:
        print("  ⚠ vital_sqi not installed — skipping sqi_mapping column check")

    print(f"  ✓ dataframe_compat: {len(result['segments'])} segments, "
          f"columns={result['extract_sqi_columns']}")


def test_estimate_spo2():
    print("\n[test] estimate_spo2")
    from tools.signal_tools import estimate_spo2

    # Synthetic red/IR — both same clean signal (ideal ratio → high SpO2)
    t = np.linspace(0, 30, 3000)
    hr_hz = 70 / 60
    base = np.sin(2 * np.pi * hr_hz * t) + 0.05 * np.random.randn(len(t))
    red = (base * 0.8).tolist()
    ir  = (base * 1.0).tolist()

    result = estimate_spo2(red, ir, fs=100)

    assert "spo2_pct" in result
    assert 0 <= result["spo2_pct"] <= 100
    assert result["confidence"] in ("high", "medium", "low")
    assert "perfusion_index" in result
    print(f"  ✓ SpO2={result['spo2_pct']}%, PI={result['perfusion_index']}, "
          f"confidence={result['confidence']}")


def test_build_report():
    print("\n[test] build_report")
    from tools.signal_tools import build_report

    result = build_report(
        patient_id="test-001",
        signal_path="data/raw/test.csv",
        fs=100,
        sqi={"sqi_score": 0.82, "quality_label": "good", "sub_scores": {}},
        hrv={"sdnn_ms": 45.2, "rmssd_ms": 38.1},
        heart_rate_bpm=72.0,
        flags=[],
        notes="Synthetic test signal.",
    )

    assert result["patient_id"] == "test-001"
    assert result["confidence"] == "high"   # sqi_score >= 0.7 → auto-elevated
    assert result["flags"] == []
    assert "timestamp" in result
    assert result["hrv"]["sdnn_ms"] == 45.2

    # Low SQI → confidence downgraded to "low"
    result_low = build_report(sqi={"sqi_score": 0.3, "quality_label": "poor"})
    assert result_low["confidence"] == "low"
    print(f"  ✓ Report built. confidence={result['confidence']}, "
          f"timestamp={result['timestamp'][:10]}")


def test_phase1_result_files():
    """
    Verify that all Phase 1 end-to-end agent runs produced valid result files.

    This is the evidence gate for:
      ✓ ≥3 ECG recordings completed without crash (ecg_clean, ecg_noisy, ecg_bradycardia)
      ⚠ ≥3 PPG recordings — only 2 confirmed here (ppg_clean, ppg_noisy)
        → run ppg_dual_channel or ppg_short to satisfy the 3rd PPG requirement

    Each result file must have the required top-level fields and must NOT
    contain a top-level "error" key (which would indicate an agent crash).
    """
    print("\n[test] Phase 1 result files — end-to-end evidence")
    import json

    REQUIRED_FIELDS = {
        "patient_id", "timestamp", "signal_path", "fs",
        "sqi", "heart_rate_bpm", "flags", "confidence",
    }

    # Files that must exist as evidence of successful end-to-end runs
    EVIDENCE_FILES = {
        # ECG — all 3 required
        "ecg_clean":       "data/processed/ecg_clean_result.json",
        "ecg_noisy":       "data/processed/ecg_noisy_result.json",
        "ecg_bradycardia": "data/processed/ecg_bradycardia_result.json",
        # PPG — 2 confirmed; 3rd still needed (ppg_dual_channel or ppg_short)
        "ppg_clean":       "data/processed/ppg_clean_result.json",
        "ppg_noisy":       "data/processed/ppg_noisy_result.json",
    }

    base = Path(__file__).parent.parent
    missing = []
    corrupt = []

    for label, rel_path in EVIDENCE_FILES.items():
        fpath = base / rel_path
        if not fpath.exists():
            missing.append(label)
            continue
        with open(fpath) as f:
            data = json.load(f)
        # Must not be an error result
        assert "error" not in data, (
            f"{label}: result file contains top-level 'error' key — agent crashed"
        )
        # Must have all required fields
        absent = REQUIRED_FIELDS - set(data.keys())
        if absent:
            corrupt.append(f"{label}: missing fields {absent}")
        # SQI must be a dict with score
        sqi = data.get("sqi", {})
        assert isinstance(sqi, dict), f"{label}: sqi must be a dict, got {type(sqi)}"
        assert "sqi_score" in sqi or "score" in sqi, f"{label}: sqi missing score key"
        score = sqi.get("sqi_score", sqi.get("score"))
        assert 0.0 <= score <= 1.0, f"{label}: sqi score {score} out of range"
        # Heart rate must be plausible
        hr = data.get("heart_rate_bpm")
        assert hr is not None, f"{label}: heart_rate_bpm is null"
        assert 20 <= hr <= 250, f"{label}: heart_rate_bpm {hr} implausible"
        print(f"  ✓ {label:<20} sqi={score:.2f} hr={hr:.1f} conf={data['confidence']}")

    assert not missing, f"Missing result files: {missing}"
    assert not corrupt, f"Corrupt result files: {corrupt}"

    print(f"\n  Phase 1 ECG evidence: 3/3 ✓")
    print(f"  Phase 1 PPG evidence: 2/3 ⚠  (need ppg_dual_channel or ppg_short run)")


# ---------------------------------------------------------------------------
# Run all
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    tests = [
        test_load_signal,
        test_preprocess_ppg,
        test_extract_hrv,
        test_threshold_checker,
        test_dc_layer,
        test_compute_sqi,
        test_compute_sqi_windowed,
        test_compute_sqi_windowed_dataframe_compat,
        test_estimate_spo2,
        test_build_report,
        test_phase1_result_files,
    ]
    failed = 0
    for t in tests:
        try:
            t()
        except Exception as e:
            print(f"  ✗ FAILED: {e}")
            failed += 1

    print(f"\n{'='*40}")
    print(f"Results: {len(tests)-failed}/{len(tests)} passed")
    if failed:
        sys.exit(1)
