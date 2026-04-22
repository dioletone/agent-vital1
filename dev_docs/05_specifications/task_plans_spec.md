# Task Plans Specification

## 1. What Are Task Plans?

Task plans are YAML files in the `tasks/` directory that define **analysis workflows**. They are injected into the LLM's system prompt as structured context, guiding the agent's reasoning about what steps to take and in what order.

**Key insight:** The task plan is a **guide, not a script**. The LLM reads it and reasons about which steps apply given the actual data. If a step's condition isn't met (e.g., "signal has red and IR channels" but only PPG is available), the agent skips it.

## 2. Task Plan Schema

Every task YAML follows this structure:

```yaml
name: string                    # unique identifier
description: string             # what this workflow does

inputs:                         # what the agent should expect or ask for
  - name: string
    type: str | int | float
    description: string
    required: bool
    default: value              # optional

steps:                          # ordered analysis steps
  - id: string                  # unique step identifier
    description: string         # what this step does (LLM reads this)
    tool: string                # which tool function to call
    depends_on: [string]        # step IDs that must complete first
    on_fail: abort | flag_and_continue | skip
    condition: string           # natural language condition for the LLM

output_schema:                  # expected structure of the final report
  field_name: type
  nested:
    sub_field: type
```

### Field Details

| Field | Required | Description |
|---|---|---|
| `name` | Yes | Unique name for the task plan (matches filename without .yaml) |
| `description` | Yes | Multi-line description injected into system prompt |
| `inputs` | Yes | What parameters the agent needs to perform the task |
| `steps` | Yes | Ordered list of analysis steps |
| `steps[].id` | Yes | Unique step identifier (used in `depends_on`) |
| `steps[].description` | Yes | Natural language description the LLM reads |
| `steps[].tool` | Yes | Name of the tool function to call |
| `steps[].depends_on` | No | List of step IDs that must complete first |
| `steps[].on_fail` | No | What to do if this step fails. Default: `flag_and_continue` |
| `steps[].condition` | No | Natural language condition for skipping |
| `output_schema` | Yes | Expected JSON structure of the final report |

## 3. Existing Task Plans

### 3.1 `ppg_analysis.yaml` — PPG Signal Analysis

**Status:** Mostly complete. References `build_report` (not yet implemented).

**Workflow:**
```
load_signal → check_sqi → preprocess → extract_hrv → [estimate_spo2] → check_thresholds → generate_report
                                                         ↑
                                                  conditional: only if
                                                  red + IR channels exist
```

**Steps:**

| # | ID | Tool | on_fail | Condition |
|---|---|---|---|---|
| 1 | load_signal | `load_signal_file` | abort | — |
| 2 | check_sqi | `compute_sqi` | flag_and_continue | — |
| 3 | preprocess | `preprocess_ppg` | — | depends_on: [load_signal] |
| 4 | extract_hrv | `extract_hrv_features` | — | depends_on: [preprocess] |
| 5 | estimate_spo2 | `estimate_spo2` | — | "signal has red and IR channels" |
| 6 | check_thresholds | `check_clinical_thresholds` | — | depends_on: [extract_hrv, estimate_spo2] |
| 7 | generate_report | `build_report` | — | depends_on: [check_thresholds] |

**Issues:**
- Step 7 references `build_report` which doesn't exist yet → GAP-001
- All other tool references are valid

---

### 3.2 `fluid_response.yaml` — Hemodynamic Monitoring

**Status:** Non-functional. References 5 unimplemented tools.

**Workflow:**
```
load_signals → ppg_dc_extraction → ppg_ac_features → [ecg_cross_validation] → respiratory_coupling → fluid_score → generate_report
                                                              ↑
                                                       conditional: only if
                                                       ECG available
```

**Steps:**

| # | ID | Tool | Status |
|---|---|---|---|
| 1 | load_signals | `load_signal_file` | Exists |
| 2 | ppg_dc_extraction | `extract_ppg_dc_layer` | Exists |
| 3 | ppg_ac_features | `extract_ppg_ac_features` | **NOT IMPLEMENTED** |
| 4 | ecg_cross_validation | `compute_ptt` | **NOT IMPLEMENTED** |
| 5 | respiratory_coupling | `extract_respiratory_features` | **NOT IMPLEMENTED** |
| 6 | fluid_responsiveness_score | `estimate_fluid_responsiveness` | **NOT IMPLEMENTED** |
| 7 | generate_report | `build_report` | **NOT IMPLEMENTED** |

**Fix plan:** Implement all missing tools in Phase 2, then update tool names in YAML if function names differ.

---

## 4. Task Plans to Create

### 4.1 `ecg_analysis.yaml` — ECG Arrhythmia Screening (Phase 2)

**Purpose:** Analyze ECG signal for rhythm, HRV, and arrhythmia indicators.

**Proposed workflow:**
```
load_signal → check_sqi → process_ecg → extract_hrv → detect_arrhythmia → check_thresholds → generate_report
```

**Proposed steps:**

```yaml
name: ecg_analysis
description: >
  Analyze an ECG signal from a wearable or clinical monitor.
  Detect R-peaks, compute HRV, screen for arrhythmia indicators,
  and produce a structured report with clinical flags.

inputs:
  - name: signal_path
    type: str
    required: true
  - name: fs
    type: int
    default: 500
  - name: patient_id
    type: str
    required: false

steps:
  - id: load_signal
    description: Load the ECG signal from file.
    tool: load_signal_file
    on_fail: abort

  - id: check_sqi
    description: Compute signal quality index for ECG.
    tool: compute_sqi
    on_fail: flag_and_continue

  - id: process_ecg
    description: >
      Detect R-peaks, compute QRS duration, check P-wave presence
      using neurokit2 ECG processing.
    tool: process_ecg
    depends_on: [load_signal]

  - id: extract_hrv
    description: Extract HRV features from RR intervals.
    tool: extract_hrv_features
    depends_on: [process_ecg]

  - id: detect_arrhythmia
    description: >
      Screen RR interval series for arrhythmia indicators:
      irregular rhythm, premature beats, AF probability.
    tool: detect_arrhythmia_flags
    depends_on: [process_ecg]

  - id: check_thresholds
    description: Check HR and SQI against clinical thresholds.
    tool: check_clinical_thresholds
    depends_on: [extract_hrv]

  - id: generate_report
    description: Produce structured ECG analysis report.
    tool: build_report
    depends_on: [check_thresholds, detect_arrhythmia]

output_schema:
  patient_id: str | null
  timestamp: str
  signal_path: str
  fs: int
  sqi:
    score: float
    quality: str
  ecg:
    heart_rate_bpm: float
    qrs_duration_ms: float
    p_wave_present: bool
  hrv:
    mean_rr_ms: float
    sdnn_ms: float
    rmssd_ms: float
    pnn50_pct: float
    lf_power: float | null
    hf_power: float | null
    lf_hf_ratio: float | null
  arrhythmia:
    flags: list[str]
    af_probability: float
    premature_beat_count: int
  flags: list[str]
  confidence: str
  notes: str
```

---

### 4.2 Future Task Plans (Phase 3+)

| Plan | Description | Depends On |
|---|---|---|
| `multi_signal.yaml` | Simultaneous PPG + ECG analysis with cross-validation | ECG tools + PTT |
| `overnight_monitoring.yaml` | Long recording analysis with windowed SQI and time-series trends | Windowed SQI + batch tools |
| `comparison.yaml` | Compare two recordings (e.g., before/after treatment) | Memory + comparison prompt |
| `batch_cohort.yaml` | Analyze entire patient cohort and produce summary statistics | Batch scanner + report tools |

## 5. Task Plan Design Guidelines

### DO:
- Write step descriptions in natural language the LLM can understand
- Use `condition` for steps that may not apply to all data
- Use `depends_on` to enforce ordering constraints
- Define `on_fail` for every step (default: `flag_and_continue`)
- Define `output_schema` so the agent knows the expected report structure

### DON'T:
- Don't make steps too granular (the LLM can combine simple operations)
- Don't hardcode file paths or patient IDs in task plans (those come from the user prompt)
- Don't assume the data format — the agent should adapt based on what `load_signal_file` returns
- Don't skip `check_sqi` — quality assessment should always be the second step

### Step Naming Convention
- Use `snake_case` for step IDs
- Use descriptive names: `load_signal`, `check_sqi`, `preprocess`, `extract_hrv`
- Step ID should hint at the tool being called
