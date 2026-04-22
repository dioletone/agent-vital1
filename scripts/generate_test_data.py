"""
scripts/generate_test_data.py

Generate synthetic PPG and ECG signal files for testing the agent
without needing real patient data.

Produces:
  data/raw/ppg_clean.csv          — clean PPG, 70 bpm, 5 min
  data/raw/ppg_noisy.csv          — PPG with motion artifact at t=60–90s
  data/raw/ppg_short.csv          — short 90s PPG (tests short recording handling)
  data/raw/ppg_dual_channel.csv   — PPG with red + IR channels (for SpO2)
  data/raw/ecg_clean.csv          — clean ECG, 70 bpm, 5 min, 500 Hz
  data/raw/ecg_noisy.csv          — ECG with noise burst at t=120–150s

Usage:
  cd vital-agent/
  python scripts/generate_test_data.py
  python scripts/generate_test_data.py --output_dir data/raw --duration 300
"""

import argparse
import numpy as np
import pandas as pd
from pathlib import Path


# ---------------------------------------------------------------------------
# Signal generators
# ---------------------------------------------------------------------------

def generate_ppg(
    duration_sec: int = 300,
    fs: int = 100,
    hr_bpm: float = 70.0,
    noise_level: float = 0.05,
    artifact_window: tuple = None,   # (start_sec, end_sec) for motion artifact
) -> np.ndarray:
    """Generate a synthetic PPG-like signal."""
    n = duration_sec * fs
    t = np.linspace(0, duration_sec, n)
    hr_hz = hr_bpm / 60

    signal = (
        0.6 * np.sin(2 * np.pi * hr_hz * t)
        + 0.25 * np.sin(2 * np.pi * 2 * hr_hz * t)
        + 0.08 * np.sin(2 * np.pi * 3 * hr_hz * t)
        + noise_level * np.random.randn(n)
    )

    if artifact_window:
        start_idx = int(artifact_window[0] * fs)
        end_idx   = int(artifact_window[1] * fs)
        # Motion artifact: high-amplitude low-frequency noise
        art_len = end_idx - start_idx
        artifact = (
            2.0 * np.sin(2 * np.pi * 0.3 * np.linspace(0, artifact_window[1] - artifact_window[0], art_len))
            + 1.5 * np.random.randn(art_len)
        )
        signal[start_idx:end_idx] += artifact

    return signal


def generate_ecg(
    duration_sec: int = 300,
    fs: int = 500,
    hr_bpm: float = 70.0,
    noise_level: float = 0.02,
    artifact_window: tuple = None,
) -> np.ndarray:
    """Generate a synthetic ECG-like signal with QRS complexes."""
    n = duration_sec * fs
    t = np.linspace(0, duration_sec, n)
    hr_hz = hr_bpm / 60
    rr_samples = int(fs / hr_hz)

    signal = noise_level * np.random.randn(n)

    # Add QRS-like spikes at each beat
    beat = 0
    while True:
        r_peak = int(beat * rr_samples)
        if r_peak >= n:
            break
        # QRS: sharp positive spike with small negative deflections
        for offset, amp, width in [(-5, -0.2, 3), (0, 1.0, 2), (5, -0.15, 3)]:
            idx = r_peak + offset
            if 0 <= idx < n:
                spread = np.arange(max(0, idx - width), min(n, idx + width + 1))
                signal[spread] += amp * np.exp(
                    -0.5 * ((spread - idx) / max(width / 2, 0.5)) ** 2
                )
        # P wave before QRS
        p_idx = r_peak - int(0.16 * fs)
        if p_idx > 0:
            spread = np.arange(max(0, p_idx - 8), min(n, p_idx + 8))
            signal[spread] += 0.12 * np.exp(-0.5 * ((spread - p_idx) / 5) ** 2)
        # T wave after QRS
        t_idx = r_peak + int(0.35 * fs)
        if t_idx < n:
            spread = np.arange(max(0, t_idx - 20), min(n, t_idx + 20))
            signal[spread] += 0.25 * np.exp(-0.5 * ((spread - t_idx) / 12) ** 2)
        beat += 1

    if artifact_window:
        start_idx = int(artifact_window[0] * fs)
        end_idx   = int(artifact_window[1] * fs)
        art_len   = end_idx - start_idx
        signal[start_idx:end_idx] += 0.8 * np.random.randn(art_len)

    return signal


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Generate synthetic test signal files")
    parser.add_argument("--output_dir", default="data/raw")
    parser.add_argument("--duration", type=int, default=300,
                        help="Signal duration in seconds (default: 300 = 5 min)")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    np.random.seed(args.seed)
    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)

    files = []

    # 1. Clean PPG
    sig = generate_ppg(args.duration, fs=100, hr_bpm=70, noise_level=0.03)
    t   = np.arange(len(sig)) / 100
    pd.DataFrame({"timestamp": t, "ppg": sig}).to_csv(out / "ppg_clean.csv", index=False)
    files.append("ppg_clean.csv")

    # 2. Noisy PPG — motion artifact at t=60–90s
    sig = generate_ppg(args.duration, fs=100, hr_bpm=72, noise_level=0.05,
                       artifact_window=(60, 90))
    pd.DataFrame({"timestamp": t, "ppg": sig}).to_csv(out / "ppg_noisy.csv", index=False)
    files.append("ppg_noisy.csv")

    # 3. Short PPG — 90 seconds
    sig_short = generate_ppg(90, fs=100, hr_bpm=68, noise_level=0.04)
    t_short   = np.arange(len(sig_short)) / 100
    pd.DataFrame({"timestamp": t_short, "ppg": sig_short}).to_csv(
        out / "ppg_short.csv", index=False)
    files.append("ppg_short.csv")

    # 4. Dual-channel PPG (red + IR) for SpO2 estimation
    red = generate_ppg(args.duration, fs=100, hr_bpm=70, noise_level=0.03) * 0.8
    ir  = generate_ppg(args.duration, fs=100, hr_bpm=70, noise_level=0.03) * 1.0
    pd.DataFrame({"timestamp": t, "red": red, "ir": ir}).to_csv(
        out / "ppg_dual_channel.csv", index=False)
    files.append("ppg_dual_channel.csv")

    # 5. Clean ECG — 500 Hz
    ecg_sig = generate_ecg(args.duration, fs=500, hr_bpm=70, noise_level=0.02)
    t_ecg   = np.arange(len(ecg_sig)) / 500
    pd.DataFrame({"timestamp": t_ecg, "ecg": ecg_sig}).to_csv(
        out / "ecg_clean.csv", index=False)
    files.append("ecg_clean.csv")

    # 6. Noisy ECG — noise burst at t=120–150s
    ecg_noisy = generate_ecg(args.duration, fs=500, hr_bpm=75, noise_level=0.02,
                              artifact_window=(120, 150))
    pd.DataFrame({"timestamp": t_ecg, "ecg": ecg_noisy}).to_csv(
        out / "ecg_noisy.csv", index=False)
    files.append("ecg_noisy.csv")

    # 7. Bradycardic ECG — 48 bpm with baseline wander (3rd ECG variant, closes Phase 1 ≥3 requirement)
    ecg_brady = generate_ecg(args.duration, fs=500, hr_bpm=48, noise_level=0.03)
    # Add slow baseline wander (~0.25 Hz respiratory artefact)
    wander = 0.15 * np.sin(2 * np.pi * 0.25 * t_ecg)
    ecg_brady = ecg_brady + wander
    pd.DataFrame({"timestamp": t_ecg, "ecg": ecg_brady}).to_csv(
        out / "ecg_bradycardia.csv", index=False)
    files.append("ecg_bradycardia.csv")

    print(f"Generated {len(files)} test files in {out.resolve()}:")
    for f in files:
        path = out / f
        size_kb = path.stat().st_size / 1024
        print(f"  {f:<30} {size_kb:6.1f} KB")

    print(f"\nRun the agent on a file:")
    print(f"  python scripts/run_agent.py --prompt "
          f"\"Analyze {out}/ppg_clean.csv\" --task ppg_analysis")
    print(f"  python scripts/run_agent.py --prompt "
          f"\"Analyze {out}/ecg_clean.csv\" --task ecg_analysis")


if __name__ == "__main__":
    main()
