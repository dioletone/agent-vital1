"""
scratch/spike_04_full_pipeline.py

ASSUMPTION: The full tool chain
  load_signal_file → compute_sqi → compute_sqi_windowed → preprocess_ppg
  → extract_hrv_features → check_clinical_thresholds → build_report
runs end-to-end without crashing and produces a structurally valid report —
on both synthetic test data AND real OUCRU sample files.

This spike runs in pure Python — no LLM, no smolagents. It proves the
tools themselves are correct before trusting the agent to call them.

Run:
  cd vital-agent/
  python scratch/spike_04_full_pipeline.py              # all targets
  python scratch/spike_04_full_pipeline.py ppg          # synthetic PPG only
  python scratch/spike_04_full_pipeline.py ecg          # synthetic ECG only
  python scratch/spike_04_full_pipeline.py oucru_ppg    # OUCRU PPG_short.csv
  python scratch/spike_04_full_pipeline.py oucru_ecg    # OUCRU ECG_short.csv

Expected exit: per-step output for each target; output_schema check passes.
"""

import sys, yaml
import numpy as np
import pandas as pd
from pathlib import Path

sys.path.insert(0, ".")

from tools.signal_tools import (
    load_signal_file, preprocess_ppg, extract_hrv_features,
    check_clinical_thresholds, build_report,
)
from tools.sqi_tools import compute_sqi, compute_sqi_windowed

# ── Target definitions ─────────────────────────────────────────────────────
TARGETS = {
    "ppg": {
        "label":       "Synthetic PPG",
        "path":        "data/raw/ppg_clean.csv",
        "column":      "ppg",
        "fs":          100,
        "signal_type": "ppg",
        "task_plan":   "ppg_analysis",
    },
    "ecg": {
        "label":       "Synthetic ECG",
        "path":        "data/raw/ecg_clean.csv",
        "column":      "ecg",
        "fs":          500,
        "signal_type": "ecg",
        "task_plan":   "ecg_analysis",
    },
    "oucru_ppg": {
        "label":       "OUCRU PPG_short",
        "path":        "data/sample_oucru/PPG_short.csv",
        "column":      "PLETH",
        "fs":          100,
        "signal_type": "ppg",
        "task_plan":   "ppg_analysis",
    },
    "oucru_ecg": {
        "label":       "OUCRU ECG_short",
        "path":        "data/sample_oucru/ECG_short.csv",
        "column":      "ECG",
        "fs":          128,           # nominal; ~127 Hz measured from timestamps
        "signal_type": "ecg",
        "task_plan":   "ecg_analysis",
    },
}

# Which targets to run
args = sys.argv[1:]
if not args or args == ["all"]:
    selected = list(TARGETS.keys())
else:
    selected = args
    for key in selected:
        assert key in TARGETS, f"Unknown target '{key}'. Choose from: {list(TARGETS)}"


# ── Pipeline runner ────────────────────────────────────────────────────────
def run_pipeline(cfg: dict) -> dict:
    label       = cfg["label"]
    sig_path    = cfg["path"]
    col         = cfg["column"]
    fs          = cfg["fs"]
    stype       = cfg["signal_type"]
    task_plan   = cfg["task_plan"]

    if not Path(sig_path).exists():
        print(f"\n[{label}] SKIP — {sig_path} not found")
        return {}

    print(f"\n{'─'*55}")
    print(f"Pipeline: {label}  col={col}  fs={fs} Hz")

    # [1] Load
    signal, meta = load_signal_file(signal_path=sig_path, column=col, fs=fs)
    assert isinstance(signal, list) and len(signal) > 0
    print(f"  [1] load        n={meta['n_samples']}  duration={meta['duration_sec']}s")

    # [2] SQI
    sqi_score, sqi_details = compute_sqi(signal, fs=fs, signal_type=stype)
    assert 0.0 <= sqi_score <= 1.0
    print(f"  [2] SQI         score={sqi_score:.3f}  quality={sqi_details['quality_label']}")

    # [3] Windowed SQI
    sqi_windows = compute_sqi_windowed(signal, fs=fs, window_sec=30,
                                        step_sec=10, signal_type=stype)
    assert "total_windows" in sqi_windows
    print(f"  [3] SQI windows total={sqi_windows['total_windows']}  "
          f"good={sqi_windows['pct_good_windows']}%  mean={sqi_windows['mean_sqi']:.3f}")

    # [4] Preprocess
    preprocessed = preprocess_ppg(signal, fs=fs, signal_type=stype)
    assert "heart_rate_bpm" in preprocessed
    print(f"  [4] preprocess  peaks={preprocessed['n_peaks']}  "
          f"HR={preprocessed['heart_rate_bpm']} bpm")

    # [5] HRV
    hrv = extract_hrv_features(preprocessed, fs=fs)
    assert "sdnn_ms" in hrv and hrv["n_intervals"] > 5
    print(f"  [5] HRV         HR={hrv['heart_rate_bpm']} bpm  "
          f"SDNN={hrv['sdnn_ms']} ms  RMSSD={hrv['rmssd_ms']} ms  "
          f"n_intervals={hrv['n_intervals']}")

    # [6] Clinical thresholds
    flags = check_clinical_thresholds(
        heart_rate_bpm=hrv["heart_rate_bpm"],
        sqi_score=sqi_score,
    )
    print(f"  [6] thresholds  flags={flags['flags']}  severity={flags['severity']}")

    # [7] Report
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
          f"flags={report['flags']}")

    # Schema check against task plan output_schema
    with open(f"tasks/{task_plan}.yaml") as f:
        plan = yaml.safe_load(f)
    schema_keys = set(plan["output_schema"].keys())
    missing = schema_keys - set(report.keys())
    assert not missing, f"Report missing output_schema keys: {missing}"
    print(f"  output_schema check: ✓  ({len(schema_keys)} required keys present)")

    return report


# ── Run selected targets ───────────────────────────────────────────────────
results = {}
for key in selected:
    results[key] = run_pipeline(TARGETS[key])

# ── Summary ────────────────────────────────────────────────────────────────
ran = {k: v for k, v in results.items() if v}
if ran:
    print(f"\n{'═'*55}")
    print(f"{'Target':<20} {'SQI':>6}  {'HR':>6}  {'Conf':<6}  Flags")
    print(f"{'─'*55}")
    for key, r in ran.items():
        sqi = (r.get("sqi") or {}).get("sqi_score", "?")
        hr  = r.get("heart_rate_bpm", "?")
        conf = r.get("confidence", "?")
        flags = r.get("flags", [])
        print(f"  {TARGETS[key]['label']:<18} {sqi!s:>6}  {hr!s:>6}  {conf:<6}  {flags}")

    print(f"\nSpike 4 PASSED — {len(ran)}/{len(selected)} pipeline(s) complete")
