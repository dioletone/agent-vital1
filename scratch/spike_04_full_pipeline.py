"""
scratch/spike_04_full_pipeline.py

ASSUMPTION: The full tool chain
  load_signal_file → compute_sqi → preprocess_ppg → extract_hrv_features
  → check_clinical_thresholds → build_report
runs end-to-end without crashing and produces a structurally valid report.

This spike runs in pure Python — no LLM, no smolagents. It proves the
tools themselves are correct before trusting the agent to call them.

Run:
  cd vital-agent/
  python scratch/spike_04_full_pipeline.py [ppg|ecg]

Expected exit: prints a one-line report summary for the chosen signal type.
"""

import sys, json
from pathlib import Path
sys.path.insert(0, ".")

signal_type = sys.argv[1] if len(sys.argv) > 1 else "ppg"

from tools.signal_tools import (
    load_signal_file, preprocess_ppg, extract_hrv_features,
    check_clinical_thresholds, build_report,
)
from tools.sqi_tools import compute_sqi, compute_sqi_windowed

# ── Select file ────────────────────────────────────────────────────────────
if signal_type == "ecg":
    sig_path = "data/raw/ecg_clean.csv"
    col, fs  = "ecg", 500
else:
    sig_path = "data/raw/ppg_clean.csv"
    col, fs  = "ppg", 100

assert Path(sig_path).exists(), f"File not found: {sig_path}. Run generate_test_data.py first."

print(f"Pipeline: {signal_type.upper()}  file={sig_path}  fs={fs} Hz")

# Step 1: load
signal, meta = load_signal_file(signal_path=sig_path, column=col, fs=fs)
assert isinstance(signal, list) and len(signal) > 0
print(f"  [1] load        n={meta['n_samples']}  duration={meta['duration_sec']}s")

# Step 2: SQI
sqi_score, sqi_details = compute_sqi(signal, fs=fs, signal_type=signal_type)
assert 0.0 <= sqi_score <= 1.0
print(f"  [2] SQI         score={sqi_score:.3f}  quality={sqi_details['quality_label']}")

# Step 3: windowed SQI
sqi_windows = compute_sqi_windowed(signal, fs=fs, window_sec=30,
                                    step_sec=10, signal_type=signal_type)
assert "total_windows" in sqi_windows
print(f"  [3] SQI windows total={sqi_windows['total_windows']}  "
      f"good={sqi_windows['pct_good_windows']}%  mean={sqi_windows['mean_sqi']:.3f}")

# Step 4: preprocess
preprocessed = preprocess_ppg(signal, fs=fs, signal_type=signal_type)
assert "heart_rate_bpm" in preprocessed and preprocessed["heart_rate_bpm"] is not None
print(f"  [4] preprocess  peaks={preprocessed['n_peaks']}  HR={preprocessed['heart_rate_bpm']} bpm")

# Step 5: HRV
hrv = extract_hrv_features(preprocessed, fs=fs)
assert "sdnn_ms" in hrv and hrv["n_intervals"] > 5
print(f"  [5] HRV         HR={hrv['heart_rate_bpm']} bpm  SDNN={hrv['sdnn_ms']} ms  "
      f"RMSSD={hrv['rmssd_ms']} ms  n_intervals={hrv['n_intervals']}")

# Step 6: thresholds
flags = check_clinical_thresholds(
    heart_rate_bpm=hrv["heart_rate_bpm"],
    sqi_score=sqi_score,
)
print(f"  [6] thresholds  flags={flags['flags']}  severity={flags['severity']}")

# Step 7: report
confidence = "high" if sqi_score >= 0.5 else "low"
report = build_report(
    signal_path=sig_path,
    fs=fs,
    sqi=sqi_details,
    hrv=hrv,
    heart_rate_bpm=hrv["heart_rate_bpm"],
    flags=flags["flags"],
    confidence=confidence,
    sqi_windows=sqi_windows,
)
assert "timestamp" in report and "flags" in report
print(f"  [7] report      confidence={report['confidence']}  "
      f"flags={report['flags']}  timestamp={report['timestamp'][:19]}")

# ── Structural check against output_schema ────────────────────────────────
import yaml
with open(f"tasks/{signal_type}_analysis.yaml") as f:
    plan = yaml.safe_load(f)
schema_keys = set(plan["output_schema"].keys())
report_keys = set(report.keys())
missing = schema_keys - report_keys
assert not missing, f"Report missing output_schema keys: {missing}"
print(f"\n  output_schema check: ✓  ({len(schema_keys)} required keys all present)")

print(f"\nSpike 4 PASSED — full {signal_type.upper()} pipeline end-to-end without LLM")
