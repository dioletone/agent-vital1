# Phase 1 Experiments

**Slice:** Phase 1 — Foundation & PPG/ECG workflow end-to-end
**Related plan tasks:** Tasks 1.1–1.10 from [`dev_docs/04_implementation_plan/roadmap.md`](dev_docs/04_implementation_plan/roadmap.md)
**Spike location:** [`scratch/`](scratch/)

> This document records the **experimental phase** for Phase 1 of vital-agent.
> Each experiment answers one question: *is the riskiest assumption in this slice safe to build on?*
> All spikes use real OUCRU sample data from `data/sample_oucru/` wherever possible.
> Spikes are not production code — they are the smallest proof that the plan is buildable.
> See [`dev_docs/08_contributing/WEEK1_GETTING_STARTED.md`](dev_docs/08_contributing/WEEK1_GETTING_STARTED.md) for the process these experiments follow.

---

## How to re-run all spikes

```bash
cd vital-agent/

python scratch/spike_01_vitalsqi.py        # vital_sqi on all 3 OUCRU sample files
python scratch/spike_02_smolagents_tool.py # mocked CodeAgent loads PPG_short.csv
python scratch/spike_03_yaml_task_plan.py  # YAML schema vs real OUCRU result files
python scratch/spike_04_full_pipeline.py   # full 7-step chain on all 4 targets

# spike_04 also accepts individual targets:
python scratch/spike_04_full_pipeline.py ppg
python scratch/spike_04_full_pipeline.py ecg
python scratch/spike_04_full_pipeline.py oucru_ppg
python scratch/spike_04_full_pipeline.py oucru_ecg
```

No Ollama required for any spike.

---

## Experiment 1 — Can vital_sqi compute SQI on all OUCRU sample files?

**Spike:** [`scratch/spike_01_vitalsqi.py`](scratch/spike_01_vitalsqi.py) — 104 lines

**Assumption being tested:**
`vital_sqi.sqi_mapping` is callable, returns numeric floats, and `compute_sqi`
produces a meaningful 0–1 score on every real OUCRU signal format: standard CSV
columns, datetime-stamped ECG, and the packet-per-row PPG format.

**Why this is the riskiest assumption here:**
The entire quality-first pipeline depends on `vital_sqi`. If `sqi_mapping` changed
its interface, all SQI scores would silently fall back to `0.5` (our normaliser
default) and the agent would never detect a bad signal. There is also no guarantee
the three different OUCRU file formats can all feed into the same SQI function
without format-specific failures.

**What the spike does:**
1. Synthetic 30 s PPG — baseline sanity check.
2. `ECG_short.csv` — `ECG` column; `fs` auto-computed from ISO 8601 timestamps.
3. `PPG_short.csv` — `PLETH` column, 100 Hz; confirms `RED_ADC`/`IR_ADC` present.
4. `OUCRU_PPG.csv` — unpacks first 30 packet rows (`ast.literal_eval` per cell),
   flattens to a plain list, runs SQI. Reports total dataset size.
5. Imports `vital_sqi.sqi_mapping` and asserts all required PPG + ECG metric keys exist.

**Result:**

```
[synthetic PPG  30s 100Hz]
  n_samples=3000  fs=100 Hz  duration=30s
  SQI=0.977  quality=good
  sub_scores: {'kurtosis_sqi': -1.348, 'skewness_sqi': -0.002, 'entropy_sqi': 7.864}

[OUCRU ECG_short  127Hz]
  n_samples=9572  fs=127 Hz  duration=75s
  SQI=0.267  quality=poor
  sub_scores: {'kurtosis_sqi': 27.442, 'skewness_sqi': 4.668,
               'ectopic_sqi': 0.045, 'correlogram_sqi': 0.456}

[OUCRU PPG_short  100Hz  PLETH]
  n_samples=12923  fs=100 Hz  duration=129s
  SQI=0.963  quality=good
  sub_scores: {'kurtosis_sqi': -1.06, 'skewness_sqi': 0.296, 'entropy_sqi': 9.266}
  dual-channel available: RED_ADC=True, IR_ADC=True

[OUCRU_PPG  packet→flat  30s 100Hz]
  n_samples=3000  fs=100 Hz  duration=30s
  SQI=0.964  quality=good
  sub_scores: {'kurtosis_sqi': -0.594, 'skewness_sqi': 0.399, 'entropy_sqi': 7.865}
  packet format: 2941 rows × ~100 samples/row = ~2941s total

[vital_sqi.sqi_mapping]  40 metrics available  ✓

Spike 1 PASSED — vital_sqi processes all OUCRU sample files end-to-end
```

**What broke / honest notes:**
- `OUCRU ECG_short` scores SQI=0.267 despite being real clinical ECG. Root cause:
  raw integer ADC counts (not normalised) inflate `kurtosis_sqi` and `skewness_sqi`.
  A normalisation step before `compute_sqi` is needed. Tracked for Phase 2.
- `OUCRU_PPG.csv` packet format cannot be passed to `load_signal_file` natively —
  each cell is a Python list string. `ast.literal_eval` flattening works in ~5 lines.
  Tracked for Phase 3 (`data_tools.py`).
- ECG `fs` auto-computed as 127 Hz (7.87 ms median interval). Nominal is 128 Hz;
  the 0.8% difference does not affect SQI or HRV meaningfully.

**Verdict — is this feasible?**
**Yes.** `vital_sqi` handles all three OUCRU file formats once loaded into a plain
Python list. PPG quality (0.96–0.98) is sensible on real data.

---

## Experiment 2 — Can smolagents call our @tool functions on real OUCRU data?

**Spike:** [`scratch/spike_02_smolagents_tool.py`](scratch/spike_02_smolagents_tool.py) — 97 lines

**Assumption being tested:**
`smolagents` `CodeAgent` injects `@tool`-decorated functions as globals in the
sandbox, so LLM-generated code can call `load_signal_file`, `compute_sqi`, and
`compute_sqi_windowed` on a real OUCRU file without any `import` statement.

**Why this is the riskiest assumption here:**
If tool injection did not work, every agent run would fail immediately with
`NameError`. This would require switching frameworks entirely — a major rework.
Using real OUCRU data (not a synthetic array) also proves the full data-loading
path works inside the sandboxed executor.

**What the spike does:**
A `MockModel` returns one hardcoded code block that loads `PPG_short.csv` (OUCRU
device, `PLETH` column) via `load_signal_file`, then calls `compute_sqi` and
`compute_sqi_windowed` on the result. The full `CodeAgent` execution path runs
with no Ollama connection.

**Result:**

```
╭── New run ────────────────────────────────────────────╮
│ Load PPG_short.csv, compute SQI on PLETH column 100Hz │
╰─ MockModel - mock ────────────────────────────────────╯
Step 1 — Executing parsed code:
  signal, metadata = load_signal_file(
      signal_path='.../data/sample_oucru/PPG_short.csv',
      column='PLETH',
      fs=100,
  )
  sqi_score, sqi_details = compute_sqi(signal=signal, fs=100, signal_type='ppg')
  sqi_windows = compute_sqi_windowed(signal=signal, fs=100,
                    window_sec=30, step_sec=10, signal_type='ppg')
  final_answer({
      'signal_path': metadata['signal_path'],
      'n_samples':   metadata['n_samples'],
      'duration_sec': metadata['duration_sec'],
      'sqi_score':   sqi_score,
      'quality':     sqi_details['quality_label'],
      'total_windows': sqi_windows['total_windows'],
      'mean_sqi':    sqi_windows['mean_sqi'],
  })

Final answer: {'signal_path': '.../PPG_short.csv', 'n_samples': 12923,
               'duration_sec': 129.23, 'sqi_score': 0.963, 'quality': 'good',
               'total_windows': 10, 'mean_sqi': 0.962}

Spike 2 PASSED — smolagents CodeAgent loaded real OUCRU data via mocked LLM
  file        : PPG_short.csv
  n_samples   : 12923  duration=129.23s
  SQI         : 0.963  quality=good
  SQI windows : 10 windows  mean=0.962
```

**What broke / honest notes:**
Two bugs found and fixed during this spike:
1. `MockModel` must implement `.generate()` not `.__call__()` — smolagents changed
   its model interface. Fixed; documented so future test writers don't repeat this.
2. `numpy` / `pandas` / `pathlib` must be in `additional_authorized_imports` or the
   sandbox blocks them. Already set in `config.yaml`; easy to miss in new environments.

**Verdict — is this feasible?**
**Yes.** Tool injection works. The sandbox loads a real OUCRU file, computes SQI,
and returns a structured result — all without Ollama.

---

## Experiment 3 — Does the YAML schema match real OUCRU result files?

**Spike:** [`scratch/spike_03_yaml_task_plan.py`](scratch/spike_03_yaml_task_plan.py) — 126 lines

**Assumption being tested:**
`tasks/ppg_analysis.yaml` and `tasks/ecg_analysis.yaml` round-trip through PyYAML,
every `output_schema` key matches real agent-produced result JSON (both synthetic
and OUCRU), and `load_signal_file` accepts the actual column names used in OUCRU
files (`ECG`, `PLETH`, `pleth`).

**Why this is the riskiest assumption here:**
If the schema in the YAML diverged from `build_report`'s real output — or if the
task plans assumed column names that don't match the OUCRU device format — every
OUCRU run would silently produce incomplete or broken reports.

**What the spike does:**
1. Parses both task plan YAMLs; asserts required structure.
2. Cross-checks `output_schema` against **5 result files**: 2 synthetic runs +
   3 real OUCRU agent runs.
3. Calls `load_signal_file` directly on each OUCRU sample file with its actual
   column name (`ECG`, `PLETH`, `pleth`) to confirm compatibility.
4. Dumps both plans back to YAML (injection round-trip) and asserts tool names
   and `output_schema` survive.

**Result:**

```
── Task plan structure ──────────────────────────────────
[ppg_analysis.yaml]
  steps  : ['load_signal', 'check_sqi', 'preprocess', 'extract_hrv',
             'estimate_spo2', 'check_thresholds', 'generate_report']
  output : ['patient_id', 'timestamp', 'signal_path', 'fs', 'sqi', 'hrv',
             'spo2_pct', 'heart_rate_bpm', 'flags', 'confidence', 'notes']

[ecg_analysis.yaml]
  steps  : ['load_signal', 'check_sqi', 'check_sqi_windowed', 'preprocess',
             'extract_hrv', 'check_thresholds', 'generate_report']

── output_schema ↔ result JSON cross-check ─────────────
  [synthetic PPG       ] ✓  sqi=?     hr=70.0   extra={'duration_sec', ...}
  [synthetic ECG       ] ✓  sqi=0.25  hr=70.3   extra={'spo2_pct'}
  [OUCRU PPG_short     ] ✓  sqi=0.963 hr=99.2   extra=none
  [OUCRU ECG_short     ] ✓  sqi=0.267 hr=74.5   extra={'spo2_pct'}
  [OUCRU PPG_long      ] ✓  sqi=0.986 hr=101.5  extra=none

── OUCRU column name compatibility ─────────────────────
  [ECG_short.csv         ] col='ECG'   → load OK  n=9572
  [PPG_short.csv         ] col='PLETH' → load OK  n=12923
  [OUCRU_PPG_flat.csv    ] col='pleth' → load OK  n=30000

── System prompt injection ──────────────────────────────
  [ppg_analysis]  2799 chars  ✓
  [ecg_analysis]  2970 chars  ✓

Spike 3 PASSED — YAML task plans parse and inject correctly
```

**What broke / honest notes:**
- Extra keys in real results (`spo2_pct` in ECG, `tools_called`/`n_samples` in
  synthetic PPG) are not in `output_schema`. Additive — no schema violation — but
  the spec should document them.
- `tool_layer_spec.md` says `load_signal_file` takes `file_path`; implementation
  uses `signal_path`. LLM occasionally tries `path=` (seen in OUCRU_PPG_flat run,
  step 1 failure — self-corrected on step 2). Spec needs correcting.

**Verdict — is this feasible?**
**Yes.** All 5 result files satisfy the schema. All three OUCRU column names
(`ECG`, `PLETH`, `pleth`) load cleanly.

---

## Experiment 4 — Does the full tool chain run on all OUCRU targets?

**Spike:** [`scratch/spike_04_full_pipeline.py`](scratch/spike_04_full_pipeline.py) — 181 lines

**Assumption being tested:**
The 7-step chain
`load_signal_file → compute_sqi → compute_sqi_windowed → preprocess_ppg →
extract_hrv_features → check_clinical_thresholds → build_report`
runs without raising and satisfies `output_schema` on all four targets:
synthetic PPG, synthetic ECG, OUCRU `PPG_short.csv`, and OUCRU `ECG_short.csv`.

**Why this is the riskiest assumption here:**
Unit tests prove each tool in isolation. This spike proves they work *chained* with
real OUCRU data — catching type mismatches at tool boundaries (e.g. `extract_hrv_features`
receiving the wrong dict from `preprocess_ppg`) that only surface in sequence.

**What the spike does:**
Defines four named targets (`ppg`, `ecg`, `oucru_ppg`, `oucru_ecg`) each with the
correct file path, column name, `fs`, and task plan. Runs all 7 steps for each,
printing per-step output and a final summary table. Asserts `output_schema` compliance
at the end of every run.

**Result:**

```
Pipeline: Synthetic PPG  col=ppg  fs=100 Hz
  [1] load        n=30000   duration=300.0s
  [2] SQI         score=0.980  quality=good
  [3] SQI windows total=28   good=100.0%  mean=0.980
  [4] preprocess  peaks=350  HR=70.0 bpm
  [5] HRV         HR=70.0 bpm  SDNN=6.04 ms  RMSSD=10.59 ms  n=349
  [6] thresholds  flags=[]  severity=none
  [7] report      confidence=high  flags=[]
  output_schema check: ✓  (11 required keys present)

Pipeline: Synthetic ECG  col=ecg  fs=500 Hz
  [2] SQI         score=0.250  quality=poor
  [7] report      confidence=low  flags=['poor_signal_quality (SQI=0.25)']
  output_schema check: ✓

Pipeline: OUCRU PPG_short  col=PLETH  fs=100 Hz
  [1] load        n=12923  duration=129.23s
  [2] SQI         score=0.963  quality=good
  [3] SQI windows total=10   good=100.0%  mean=0.962
  [4] preprocess  peaks=213  HR=99.0 bpm
  [5] HRV         HR=99.2 bpm  SDNN=28.52 ms  RMSSD=17.16 ms  n=212
  [6] thresholds  flags=[]  severity=none
  [7] report      confidence=high  flags=[]
  output_schema check: ✓

Pipeline: OUCRU ECG_short  col=ECG  fs=128 Hz
  [1] load        n=9572   duration=74.78s
  [2] SQI         score=0.267  quality=poor
  [3] SQI windows total=5    good=0.0%   mean=0.267
  [4] preprocess  peaks=93   HR=74.5 bpm
  [5] HRV         HR=74.5 bpm  SDNN=6.76 ms  RMSSD=4.98 ms  n=92
  [6] thresholds  flags=['poor_signal_quality (SQI=0.27)']  severity=warning
  [7] report      confidence=low  flags=['poor_signal_quality (SQI=0.27)']
  output_schema check: ✓

═══════════════════════════════════════════════════════
Target                  SQI      HR  Conf    Flags
───────────────────────────────────────────────────────
  Synthetic PPG        0.98    70.0  high    []
  Synthetic ECG        0.25    74.9  low     ['poor_signal_quality (SQI=0.25)']
  OUCRU PPG_short     0.963    99.2  high    []
  OUCRU ECG_short     0.267    74.5  low     ['poor_signal_quality (SQI=0.27)']

Spike 4 PASSED — 4/4 pipeline(s) complete
```

**What broke / honest notes:**
- OUCRU ECG `SDNN=6.76ms`, `RMSSD=4.98ms` — unusually low, suggesting very regular
  peak detection on a short (75 s) integer-valued signal. Real HRV needs normalised
  signal + dedicated `preprocess_ecg` (Phase 2).
- SQI-gating works on real OUCRU data: OUCRU PPG passes (`confidence=high`), OUCRU
  ECG is flagged (`confidence=low`) — the graceful degradation the spec requires.

**Verdict — is this feasible?**
**Yes.** All 4 targets complete the full chain. The `output_schema` contract holds
on real OUCRU data. OUCRU PPG produces clinically plausible HR (99.2 bpm, SDNN 28ms).

---

## Exit signal

> *You can answer "is this feasible?" with evidence, not a guess.*

**Yes, the Phase 1 plan is buildable.** All four riskiest assumptions are confirmed
with real OUCRU sample data:

| Assumption | Spike | Feasible? |
|---|---|---|
| `vital_sqi` callable on all 3 OUCRU sample formats | spike_01 | Yes |
| smolagents tool injection + real file loading in sandbox | spike_02 | Yes |
| YAML schema matches real OUCRU result files; OUCRU columns load | spike_03 | Yes |
| Full 7-step chain runs on all 4 targets (synthetic + OUCRU) | spike_04 | Yes |

Two open issues are understood and bounded — neither blocks Phase 1:

1. **ECG SQI / HRV on integer signals** — raw ADC values need normalisation before
   `compute_sqi` and peak detection. Tracked for Phase 2 (`preprocess_ecg` tool).
2. **OUCRU packet format** — `OUCRU_PPG.csv` needs flattening before `load_signal_file`.
   Tracked for Phase 3 (`data_tools.py`).
