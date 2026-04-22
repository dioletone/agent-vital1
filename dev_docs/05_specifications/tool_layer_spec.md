# Tool Layer Specification

## 1. Tool Design Principles

Every tool in vital-agent follows these rules:

1. **Simple input types** — Accept `str`, `int`, `float`, `list`, `dict`. Never raw numpy arrays. The LLM must be able to construct arguments from prior tool outputs.

2. **JSON-serializable output** — Return `dict` with primitive values. Lists of floats are fine. No numpy arrays, no custom objects.

3. **Self-documenting** — Each tool has a complete docstring with Args and Returns sections. The LLM reads these to understand when and how to call the tool.

4. **Fail loudly** — Raise exceptions with clear messages. The agent decides whether to retry, skip, or abort based on the error.

5. **Stateless** — Each tool call is independent. No global state, no side effects beyond the return value (except file I/O tools).

6. **Decorated** — All tools use `@tool` from smolagents (with fallback decorator for non-smolagents testing).

## 2. Existing Tools — Full Specification

### 2.1 `load_signal_file`

| Field | Value |
|---|---|
| **File** | `tools/signal_tools.py` |
| **Purpose** | Load a physiological signal from CSV or Parquet |
| **Library** | pandas |

**Input:**
| Param | Type | Default | Required | Description |
|---|---|---|---|---|
| `file_path` | str | — | Yes | Path to .csv or .parquet file |
| `column` | str | "ppg" | No | Column name. Comma-separated for multi-channel (e.g., "red,ir") |
| `fs` | int | 100 | No | Sampling frequency in Hz |

**Output:**
```json
{
    "signal": [0.1, 0.3, ...],          // list (single) or dict of lists (multi)
    "fs": 100,
    "n_samples": 3000,
    "duration_sec": 30.0,
    "columns_available": ["ppg", "acc_x", "acc_y"],
    "file_path": "data/raw/patient_01.csv"
}
```

**Error conditions:**
- FileNotFoundError: file doesn't exist
- ValueError: unsupported format (not .csv/.parquet)
- ValueError: requested column not found (lists available columns)

---

### 2.2 `preprocess_ppg`

| Field | Value |
|---|---|
| **File** | `tools/signal_tools.py` |
| **Purpose** | Filter, normalize, and detect peaks in PPG signal |
| **Library** | vitalDSP (SignalProcessing, PeakDetection) |

**Input:**
| Param | Type | Default | Required |
|---|---|---|---|
| `signal` | list[float] | — | Yes |
| `fs` | int | 100 | No |

**Output:**
```json
{
    "filtered_signal": [0.02, -0.01, ...],
    "peaks_indices": [87, 172, 258, ...],
    "rr_intervals_ms": [850, 860, 840, ...],
    "heart_rate_bpm": 72.3,
    "n_peaks": 35
}
```

**Processing steps:**
1. Bandpass filter 0.5–8 Hz (via `SignalProcessing.bandpass_filter()`)
2. Normalize to zero mean, unit variance
3. Peak detection (via `PeakDetection.detect_peaks()`)
4. Compute RR intervals from peak locations
5. Compute mean HR from RR intervals

---

### 2.3 `extract_hrv_features`

| Field | Value |
|---|---|
| **File** | `tools/signal_tools.py` |
| **Purpose** | Extract time-domain and frequency-domain HRV features |
| **Library** | vitalDSP (HRVAnalysis) |

**Input:**
| Param | Type | Default | Required |
|---|---|---|---|
| `rr_intervals_ms` | list[float] | — | Yes |
| `fs` | int | 100 | No |

**Output:**
```json
{
    "mean_rr_ms": 857.14,
    "sdnn_ms": 45.2,
    "rmssd_ms": 32.1,
    "pnn50_pct": 18.5,
    "mean_hr_bpm": 70.0,
    "lf_power": 1250.0,
    "hf_power": 890.0,
    "lf_hf_ratio": 1.4,
    "vlf_power": 2100.0,
    "n_intervals": 34,
    "analysis_duration_sec": 29.1
}
```

**Note:** Frequency-domain features may be `null` if signal is too short (< ~60s).

---

### 2.4 `estimate_spo2`

| Field | Value |
|---|---|
| **File** | `tools/signal_tools.py` |
| **Purpose** | Estimate SpO2 from dual-channel PPG (red + IR) |
| **Library** | vitalDSP (SpO2Analysis) |

**Input:**
| Param | Type | Default | Required |
|---|---|---|---|
| `red_signal` | list[float] | — | Yes |
| `ir_signal` | list[float] | — | Yes |
| `fs` | int | 100 | No |

**Output:**
```json
{
    "spo2_pct": 97.8,
    "perfusion_index": 0.65,
    "confidence": "high"
}
```

**Confidence logic:** PI > 0.5 → "high", PI > 0.2 → "medium", else "low"

---

### 2.5 `extract_ppg_dc_layer`

| Field | Value |
|---|---|
| **File** | `tools/signal_tools.py` |
| **Purpose** | Extract DC (low-frequency baseline) component of PPG |
| **Library** | vitalDSP (SignalProcessing) |

**Input:**
| Param | Type | Default | Required |
|---|---|---|---|
| `signal` | list[float] | — | Yes |
| `fs` | int | 100 | No |

**Output:**
```json
{
    "dc_trend": [0.45, 0.46, ...],    // downsampled to ~10 Hz
    "ac_component": [0.02, -0.01, ...],
    "mean_dc": 0.4521,
    "dc_variance": 0.000123
}
```

---

### 2.6 `check_clinical_thresholds`

| Field | Value |
|---|---|
| **File** | `tools/signal_tools.py` |
| **Purpose** | Flag values outside clinical safety ranges |
| **Library** | None (reads config.yaml thresholds) |

**Input:**
| Param | Type | Default | Required |
|---|---|---|---|
| `heart_rate_bpm` | float | None | No |
| `spo2_pct` | float | None | No |
| `sqi_score` | float | None | No |
| `config_path` | str | "config.yaml" | No |

**Output:**
```json
{
    "flags": ["bradycardia (HR=35.0 bpm)", "hypoxemia (SpO2=85.0%)"],
    "severity": "critical",
    "summary": "Flags detected: bradycardia (HR=35.0 bpm); hypoxemia (SpO2=85.0%)"
}
```

**Severity logic:** any hypoxemia → "critical", any flags → "warning", no flags → "none"

---

### 2.7 `compute_sqi`

| Field | Value |
|---|---|
| **File** | `tools/sqi_tools.py` |
| **Purpose** | Compute overall signal quality index |
| **Library** | vital-sqi (SignalQualityAssessment) |

**Input:**
| Param | Type | Default | Required |
|---|---|---|---|
| `signal` | list[float] | — | Yes |
| `fs` | int | 100 | No |
| `signal_type` | str | "ppg" | No |

**Output:**
```json
{
    "sqi_score": 0.82,
    "quality_label": "good",
    "sub_scores": {"snr": 0.85, "kurtosis": 0.78, "perfusion": 0.83},
    "recommendation": "Signal is suitable for clinical analysis."
}
```

**Quality labels:** >= 0.7 → "good", >= 0.5 → "acceptable", < 0.5 → "poor"

---

### 2.8 `compute_sqi_windowed`

| Field | Value |
|---|---|
| **File** | `tools/sqi_tools.py` |
| **Purpose** | Compute SQI over sliding windows of a long recording |
| **Library** | vital-sqi (SignalQualityAssessment) |

**Input:**
| Param | Type | Default | Required |
|---|---|---|---|
| `signal` | list[float] | — | Yes |
| `fs` | int | 100 | No |
| `window_sec` | int | 30 | No |
| `step_sec` | int | 10 | No |
| `signal_type` | str | "ppg" | No |

**Output:**
```json
{
    "windows": [
        {"start_sec": 0.0, "end_sec": 30.0, "sqi_score": 0.82, "quality_label": "good"},
        {"start_sec": 10.0, "end_sec": 40.0, "sqi_score": 0.45, "quality_label": "poor"}
    ],
    "good_windows": [[0.0, 30.0]],
    "mean_sqi": 0.635,
    "pct_good_windows": 50.0,
    "total_windows": 2
}
```

---

## 3. Tools to Implement

### 3.1 `build_report` (Phase 1 — CRITICAL)

| Field | Value |
|---|---|
| **File** | `tools/report_tools.py` (new) |
| **Purpose** | Compile all step results into a structured report |
| **Library** | None |

**Input:**
| Param | Type | Default | Required |
|---|---|---|---|
| `signal_path` | str | — | Yes |
| `fs` | int | 100 | No |
| `sqi_result` | dict | None | No |
| `preprocess_result` | dict | None | No |
| `hrv_result` | dict | None | No |
| `spo2_result` | dict | None | No |
| `threshold_result` | dict | None | No |
| `patient_id` | str | None | No |
| `notes` | str | "" | No |

**Output:** (matches `ppg_analysis.yaml` output_schema)
```json
{
    "patient_id": null,
    "timestamp": "2026-04-16T10:30:00",
    "signal_path": "data/raw/patient_01.csv",
    "fs": 100,
    "sqi": {"score": 0.82, "quality": "good"},
    "hrv": {
        "mean_rr_ms": 857.14,
        "sdnn_ms": 45.2,
        "rmssd_ms": 32.1,
        "pnn50_pct": 18.5,
        "lf_power": 1250.0,
        "hf_power": 890.0,
        "lf_hf_ratio": 1.4
    },
    "spo2_pct": null,
    "heart_rate_bpm": 72.3,
    "flags": [],
    "confidence": "high",
    "notes": ""
}
```

**Confidence derivation:**
- SQI >= 0.7 AND severity "none" → "high"
- SQI >= 0.5 OR severity "warning" → "medium"
- SQI < 0.5 OR severity "critical" → "low"
- No SQI result → "medium" (unknown quality)

---

### 3.2 `extract_ppg_ac_features` (Phase 2)

| Field | Value |
|---|---|
| **File** | `tools/signal_tools.py` or `tools/hemodynamic_tools.py` |
| **Purpose** | Extract AC component features for hemodynamic monitoring |
| **Library** | vitalDSP + numpy |

**Input:**
| Param | Type | Required |
|---|---|---|
| `signal` | list[float] | Yes |
| `peaks_indices` | list[int] | Yes |
| `fs` | int | No (default 100) |

**Output:**
```json
{
    "pulse_amplitudes": [0.82, 0.85, 0.79, ...],
    "mean_pulse_amplitude": 0.82,
    "pulse_amplitude_variation": 0.073,
    "perfusion_index": 0.65,
    "n_pulses": 34
}
```

---

### 3.3 `compute_ptt` (Phase 2)

| Field | Value |
|---|---|
| **File** | `tools/analysis_tools.py` |
| **Purpose** | Pulse transit time from ECG R-peak to PPG systolic peak |
| **Library** | neurokit2 + numpy |

**Input:**
| Param | Type | Required |
|---|---|---|
| `ecg_r_peaks_ms` | list[float] | Yes |
| `ppg_peaks_ms` | list[float] | Yes |

**Output:**
```json
{
    "ptt_ms": [245.3, 248.1, 242.7, ...],
    "mean_ptt_ms": 245.4,
    "ptt_std_ms": 2.8,
    "estimated_map_mmhg": 85.2,
    "n_matched_beats": 32
}
```

---

### 3.4 `extract_respiratory_features` (Phase 2)

| Field | Value |
|---|---|
| **File** | `tools/analysis_tools.py` |
| **Purpose** | Respiratory rate from PPG modulation |
| **Library** | neurokit2 or scipy |

**Input:**
| Param | Type | Required |
|---|---|---|
| `signal` | list[float] | Yes |
| `fs` | int | No (default 100) |
| `signal_type` | str | No (default "ppg") |

**Output:**
```json
{
    "respiratory_rate_bpm": 16.2,
    "respiratory_signal": [0.01, 0.02, ...],
    "modulation_depth": 0.08,
    "confidence": "medium"
}
```

---

### 3.5 `estimate_fluid_responsiveness` (Phase 2)

| Field | Value |
|---|---|
| **File** | `tools/signal_tools.py` or `tools/hemodynamic_tools.py` |
| **Purpose** | Fluid responsiveness score from pulse amplitude variation |
| **Library** | numpy |

**Input:**
| Param | Type | Required |
|---|---|---|
| `pulse_amplitudes` | list[float] | Yes |
| `respiratory_rate_bpm` | float | Yes |

**Output:**
```json
{
    "fluid_responsiveness_score": 0.15,
    "fluid_responsive": true,
    "ppv_proxy": 0.15,
    "method": "ppg_amplitude_variation",
    "note": "Score > 0.13 suggests fluid responsiveness (mechanically ventilated patients)"
}
```

---

### 3.6 `process_ecg` (Phase 2)

| Field | Value |
|---|---|
| **File** | `tools/analysis_tools.py` |
| **Purpose** | ECG signal processing — R-peak detection, intervals, morphology |
| **Library** | neurokit2 |

**Input:**
| Param | Type | Required |
|---|---|---|
| `signal` | list[float] | Yes |
| `fs` | int | No (default 500) |

**Output:**
```json
{
    "r_peaks_indices": [125, 530, 935, ...],
    "rr_intervals_ms": [810, 810, ...],
    "heart_rate_bpm": 74.1,
    "qrs_duration_ms": 88.5,
    "p_wave_present": true,
    "n_beats": 45
}
```

---

### 3.7 `detect_arrhythmia_flags` (Phase 2)

| Field | Value |
|---|---|
| **File** | `tools/analysis_tools.py` |
| **Purpose** | Screen for arrhythmia indicators from RR intervals |
| **Library** | numpy + scipy |

**Input:**
| Param | Type | Required |
|---|---|---|
| `rr_intervals_ms` | list[float] | Yes |

**Output:**
```json
{
    "flags": ["irregular_rhythm"],
    "rr_regularity_score": 0.72,
    "premature_beat_count": 2,
    "pause_count": 0,
    "af_probability": 0.15,
    "summary": "Mildly irregular rhythm detected, 2 premature beats"
}
```

---

### 3.8 `load_edf_file` (Phase 3)

| Field | Value |
|---|---|
| **File** | `tools/data_tools.py` |
| **Purpose** | Load signals from EDF/EDF+ files |
| **Library** | pyedflib |

---

### 3.9 `scan_data_directory` (Phase 3)

| Field | Value |
|---|---|
| **File** | `tools/data_tools.py` |
| **Purpose** | Scan directory for signal files and return inventory |
| **Library** | pathlib + pandas |

---

## 4. Tool Registration Summary

### Current (8 tools)
```python
# agent/core.py — both modes
tools = [
    load_signal_file,       # signal_tools
    preprocess_ppg,         # signal_tools
    extract_hrv_features,   # signal_tools
    estimate_spo2,          # signal_tools
    extract_ppg_dc_layer,   # signal_tools
    check_clinical_thresholds,  # signal_tools
    compute_sqi,            # sqi_tools
    compute_sqi_windowed,   # sqi_tools
]
```

### After Phase 1 (9 tools)
```python
# Add:
    build_report,           # report_tools
```

### After Phase 2 (15+ tools)
```python
# Add:
    extract_ppg_ac_features,       # signal_tools or hemodynamic_tools
    estimate_fluid_responsiveness, # signal_tools or hemodynamic_tools
    process_ecg,                   # analysis_tools
    detect_arrhythmia_flags,       # analysis_tools
    compute_ptt,                   # analysis_tools
    extract_respiratory_features,  # analysis_tools
```

### After Phase 3 (17+ tools)
```python
# Add:
    load_edf_file,          # data_tools
    scan_data_directory,    # data_tools
```
