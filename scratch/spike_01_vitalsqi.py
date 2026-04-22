"""
scratch/spike_01_vitalsqi.py

ASSUMPTION: vital_sqi can load a signal and compute SQI metrics end-to-end
without crashing.

Run:
  cd vital-agent/
  python scratch/spike_01_vitalsqi.py

Expected exit: prints SQI score for both synthetic and real OUCRU PPG.
"""

import sys, numpy as np
sys.path.insert(0, ".")

# ── 1. Synthetic signal ────────────────────────────────────────────────────
from tools.sqi_tools import compute_sqi

t = np.linspace(0, 30, 3000)
sig = (0.6 * np.sin(2 * np.pi * (70/60) * t)
       + 0.1 * np.random.randn(3000)).tolist()

score, details = compute_sqi(sig, fs=100, signal_type="ppg")
assert 0.0 <= score <= 1.0, f"SQI out of range: {score}"
print(f"[synthetic PPG]  SQI={score:.3f}  quality={details['quality_label']}")
print(f"  sub_scores: {details['sub_scores']}")

# ── 2. Real OUCRU PPG (PPG_short.csv / PLETH column) ──────────────────────
import pandas as pd
from pathlib import Path

ppg_path = Path("data/sample_oucru/PPG_short.csv")
if ppg_path.exists():
    df = pd.read_csv(ppg_path)
    real_sig = df["PLETH"].dropna().tolist()
    score_real, details_real = compute_sqi(real_sig, fs=100, signal_type="ppg")
    assert 0.0 <= score_real <= 1.0
    print(f"\n[OUCRU PPG_short] SQI={score_real:.3f}  quality={details_real['quality_label']}")
    print(f"  n_samples={len(real_sig)}  sub_scores: {details_real['sub_scores']}")
else:
    print("\n[OUCRU PPG_short] SKIP — file not found")

# ── 3. Cross-check vital_sqi.sqi_mapping is accessible ────────────────────
from vital_sqi import sqi_mapping
expected = {"kurtosis_sqi", "skewness_sqi", "entropy_sqi", "perfusion_sqi"}
missing = expected - set(sqi_mapping.keys())
assert not missing, f"Missing sqi_mapping keys: {missing}"
print(f"\n[vital_sqi.sqi_mapping]  {len(sqi_mapping)} metrics available  ✓")

print("\nSpike 1 PASSED — vital_sqi processes signals end-to-end")
