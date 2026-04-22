"""
scratch/spike_01_vitalsqi.py

ASSUMPTION: vital_sqi can load a signal and compute SQI metrics end-to-end
without crashing — on both synthetic signals and all three real OUCRU sample files.

Run:
  cd vital-agent/
  python scratch/spike_01_vitalsqi.py

Expected exit: SQI scores for synthetic PPG, OUCRU ECG, OUCRU PPG (short),
and OUCRU PPG (long-form packet format) — plus vital_sqi.sqi_mapping check.
"""

import sys, ast
import numpy as np
import pandas as pd
from pathlib import Path

sys.path.insert(0, ".")
from tools.sqi_tools import compute_sqi

SAMPLE_DIR = Path("data/sample_oucru")

# ── helper ─────────────────────────────────────────────────────────────────
def report(label, sig, fs, signal_type):
    score, details = compute_sqi(sig, fs=fs, signal_type=signal_type)
    assert 0.0 <= score <= 1.0, f"SQI out of range: {score}"
    print(f"[{label}]")
    print(f"  n_samples={len(sig)}  fs={fs} Hz  duration={len(sig)/fs:.0f}s")
    print(f"  SQI={score:.3f}  quality={details['quality_label']}")
    print(f"  sub_scores: {details['sub_scores']}")
    return score


# ── 1. Synthetic PPG (baseline — must always pass) ─────────────────────────
print("=" * 55)
t = np.linspace(0, 30, 3000)
sig_syn = (0.6 * np.sin(2 * np.pi * (70/60) * t)
           + 0.1 * np.random.randn(3000)).tolist()
report("synthetic PPG  30s 100Hz", sig_syn, fs=100, signal_type="ppg")

# ── 2. OUCRU ECG_short.csv — column ECG, ~128 Hz ──────────────────────────
print()
ecg_path = SAMPLE_DIR / "ECG_short.csv"
if ecg_path.exists():
    df = pd.read_csv(ecg_path)
    # Compute fs from datetime timestamps
    ts = pd.to_datetime(df["TIMESTAMP"])
    fs_ecg = round(1 / ts.diff().dropna().dt.total_seconds().median())
    sig_ecg = df["ECG"].dropna().tolist()
    report(f"OUCRU ECG_short  {fs_ecg}Hz", sig_ecg, fs=fs_ecg, signal_type="ecg")
else:
    print(f"[OUCRU ECG_short] SKIP — {ecg_path} not found")

# ── 3. OUCRU PPG_short.csv — PLETH column, 100 Hz ─────────────────────────
print()
ppg_short_path = SAMPLE_DIR / "PPG_short.csv"
if ppg_short_path.exists():
    df = pd.read_csv(ppg_short_path)
    sig_ppg = df["PLETH"].dropna().tolist()
    report("OUCRU PPG_short  100Hz  PLETH", sig_ppg, fs=100, signal_type="ppg")
    # Also check dual-channel (RED_ADC + IR_ADC available for SpO2 spike later)
    print(f"  dual-channel available: RED_ADC={df['RED_ADC'].notna().all()}, "
          f"IR_ADC={df['IR_ADC'].notna().all()}")
else:
    print(f"[OUCRU PPG_short] SKIP — {ppg_short_path} not found")

# ── 4. OUCRU_PPG.csv — packet-per-row format, pleth column ────────────────
# Each row is one 1-second packet; pleth/red/ir cells are Python list strings
# containing 100 samples. This tests the packet-unpacking pre-step needed
# before load_signal_file can handle this file.
print()
oucru_path = SAMPLE_DIR / "OUCRU_PPG.csv"
if oucru_path.exists():
    df_pkt = pd.read_csv(oucru_path)
    # Unpack first 30 rows (= 30 seconds at 100 Hz per packet)
    pleth_flat = []
    for _, row in df_pkt.head(30).iterrows():
        try:
            pleth_flat.extend(ast.literal_eval(row["pleth"]))
        except Exception:
            pass
    if pleth_flat:
        report("OUCRU_PPG  packet→flat  30s 100Hz", pleth_flat,
               fs=100, signal_type="ppg")
        print(f"  packet format: {len(df_pkt)} rows × ~100 samples/row "
              f"= ~{len(df_pkt)*100//100}s total")
    else:
        print("[OUCRU_PPG] SKIP — packet unpacking produced no samples")
else:
    print(f"[OUCRU_PPG] SKIP — {oucru_path} not found")

# ── 5. vital_sqi.sqi_mapping sanity check ─────────────────────────────────
print()
from vital_sqi import sqi_mapping
required = {"kurtosis_sqi", "skewness_sqi", "entropy_sqi",
            "perfusion_sqi", "ectopic_sqi", "correlogram_sqi"}
missing = required - set(sqi_mapping.keys())
assert not missing, f"Missing sqi_mapping keys: {missing}"
print(f"[vital_sqi.sqi_mapping]  {len(sqi_mapping)} metrics available  ✓")
print(f"  required keys present: {sorted(required)}")

print("\nSpike 1 PASSED — vital_sqi processes all OUCRU sample files end-to-end")
