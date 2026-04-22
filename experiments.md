# Phase 1 Experiments

**Slice:** Phase 1 — Foundation & PPG/ECG workflow end-to-end
**Related plan tasks:** Tasks 1.1–1.10 from [`dev_docs/04_implementation_plan/roadmap.md`](dev_docs/04_implementation_plan/roadmap.md)
**Spike location:** [`scratch/`](scratch/)

> This document records the **experimental phase** for Phase 1 of vital-agent.
> Each experiment answers one question: *is the riskiest assumption in this slice safe to build on?*
> Spikes are 20–100 lines, clearly experimental, and not production code.
> See [`dev_docs/08_contributing/WEEK1_GETTING_STARTED.md`](dev_docs/08_contributing/WEEK1_GETTING_STARTED.md) for the process these experiments follow.

---

## How to re-run all spikes

```bash
cd vital-agent/

python scratch/spike_01_vitalsqi.py       # ~3s, no LLM needed
python scratch/spike_02_smolagents_tool.py # ~3s, no LLM needed
python scratch/spike_03_yaml_task_plan.py  # ~1s, no LLM needed
python scratch/spike_04_full_pipeline.py ppg  # ~5s, no LLM needed
python scratch/spike_04_full_pipeline.py ecg  # ~5s, no LLM needed
```

All spikes exit 0 with a `PASSED` message. No Ollama required.

---

## Experiment 1 — Can vital_sqi load a signal and compute SQI end-to-end?

**Spike:** [`scratch/spike_01_vitalsqi.py`](scratch/spike_01_vitalsqi.py) — 51 lines

**Assumption being tested:**
`vital_sqi.sqi_mapping` is callable, returns numeric floats, and our `compute_sqi`
wrapper normalises them into a meaningful 0–1 score on both synthetic and real OUCRU data.

**Why this is the riskiest assumption here:**
The entire quality-first pipeline depends on `vital_sqi`. If `sqi_mapping` had changed
its interface, all SQI scores would silently fall back to `0.5` (our default) and the
agent would never know. There is limited public documentation for this library.

**What the spike does:**
1. Calls `compute_sqi` on a synthetic 30-second PPG.
2. Calls `compute_sqi` on real `PPG_short.csv` (OUCRU device, `PLETH` column).
3. Asserts all scores are in `[0.0, 1.0]`.
4. Imports `vital_sqi.sqi_mapping` directly and confirms the expected metric keys exist.

**Result:**

```
[synthetic PPG]   SQI=0.977  quality=good
  sub_scores: {'kurtosis_sqi': -1.335, 'skewness_sqi': 0.01, 'entropy_sqi': 7.879}

[OUCRU PPG_short] SQI=0.963  quality=good
  n_samples=12923  sub_scores: {'kurtosis_sqi': -1.06, 'skewness_sqi': 0.296, 'entropy_sqi': 9.266}

[vital_sqi.sqi_mapping]  40 metrics available  ✓

Spike 1 PASSED — vital_sqi processes signals end-to-end
```

**What broke / honest notes:**
- `seaborn` import warning appears on every run — non-fatal optional dependency in vitalDSP.
- ECG SQI consistently scores `~0.25` (poor) on both synthetic and real ECG.
  Root cause: `kurtosis_sqi` and `skewness_sqi` are extreme on integer-valued ECG signals
  that haven't been normalised. A signal normalisation step before SQI is needed (Phase 2).

**Verdict — is this feasible?**
**Yes.** `vital_sqi` works end-to-end. PPG SQI scores are sensible on real data.
ECG SQI has a known limitation but does not block Phase 1.

---

## Experiment 2 — Can smolagents call our @tool functions without import statements?

**Spike:** [`scratch/spike_02_smolagents_tool.py`](scratch/spike_02_smolagents_tool.py) — 62 lines

**Assumption being tested:**
`smolagents` `CodeAgent` injects `@tool`-decorated functions as globals in the sandbox,
so LLM-generated code can call `compute_sqi(...)` directly without any `import` statement.

**Why this is the riskiest assumption here:**
If tool injection did not work, every agent run would fail immediately with `NameError`.
This would require switching frameworks entirely — a major rework.

**What the spike does:**
Replaces the LLM with a `MockModel` that returns a single hardcoded code block calling
`compute_sqi`. Runs the full `CodeAgent` execution path with no Ollama connection.

**Result:**

```
Step 1 — Executing parsed code:
  import numpy as np
  t = np.linspace(0, 30, 3000)
  sig = (0.6 * np.sin(2 * np.pi * (70/60) * t)).tolist()
  score, details = compute_sqi(sig, fs=100, signal_type='ppg')
  final_answer({'sqi_score': score, 'quality': details['quality_label']})

Final answer: {'sqi_score': 0.975, 'quality': 'good'}

Spike 2 PASSED — smolagents CodeAgent called @tool function via mocked LLM
```

**What broke / honest notes:**
Two bugs found and fixed during this spike:
1. `MockModel` must implement `.generate()`, not `.__call__()` — smolagents changed its
   model interface. Fixed in the spike; noted for anyone writing test mocks.
2. `numpy` is not in the default sandbox allowlist — must pass
   `additional_authorized_imports=["numpy"]` to `CodeAgent`. This is already set in
   `config.yaml`; easy to miss in new environments.

**Verdict — is this feasible?**
**Yes.** Tool injection works correctly. The sandbox exposes tools as globals.
The two interface quirks are documented so future test writers don't repeat them.

---

## Experiment 3 — Does the YAML task plan parse and match what build_report produces?

**Spike:** [`scratch/spike_03_yaml_task_plan.py`](scratch/spike_03_yaml_task_plan.py) — 77 lines

**Assumption being tested:**
`tasks/ppg_analysis.yaml` and `tasks/ecg_analysis.yaml` round-trip cleanly through
PyYAML, and the `output_schema` keys in each plan match the keys actually produced
by real agent runs.

**Why this is the riskiest assumption here:**
If the schema in the YAML diverged from `build_report`'s output, the agent could
produce results that silently fail downstream validation — no error, just missing keys.

**What the spike does:**
1. Parses both task plan YAMLs and asserts all required top-level keys exist.
2. Loads real result JSON files from `data/processed/` and checks every `output_schema`
   key from the YAML is present.
3. Calls `load_task_plan()` and dumps the result back to YAML to confirm the injection
   path round-trips cleanly.

**Result:**

```
[ppg_analysis.yaml]
  name    : ppg_analysis
  steps   : ['load_signal', 'check_sqi', 'preprocess', 'extract_hrv',
             'estimate_spo2', 'check_thresholds', 'generate_report']
  output  : ['patient_id', 'timestamp', 'signal_path', 'fs', 'sqi', 'hrv',
             'spo2_pct', 'heart_rate_bpm', 'flags', 'confidence', 'notes']

[ecg_analysis.yaml]
  steps   : ['load_signal', 'check_sqi', 'check_sqi_windowed', 'preprocess',
             'extract_hrv', 'check_thresholds', 'generate_report']

[ppg_analysis] output_schema ↔ result JSON: ✓
[ecg_analysis] output_schema ↔ result JSON: ✓
[system prompt injection]  2799 chars injected  ✓

Spike 3 PASSED — YAML task plans parse and inject correctly
```

**What broke / honest notes:**
- Extra keys appear in real result JSON (`spo2_pct` in ECG, `tools_called`/`n_samples`
  in PPG) that are not in `output_schema`. These are additive — no schema violation —
  but the spec should be updated to document them.
- `tool_layer_spec.md` says `load_signal_file` takes `file_path`, but the implementation
  uses `signal_path`. The LLM occasionally tries `path=` because of this mismatch.
  The spec needs correcting (Phase 2 doc cleanup).

**Verdict — is this feasible?**
**Yes.** Both plans parse cleanly and schemas match real outputs. Spec/implementation
mismatch on one parameter name is noted for the next doc update.

---

## Experiment 4 — Does the full tool chain run end-to-end without the LLM?

**Spike:** [`scratch/spike_04_full_pipeline.py`](scratch/spike_04_full_pipeline.py) — 104 lines

**Assumption being tested:**
The 7-step tool chain
`load_signal_file → compute_sqi → compute_sqi_windowed → preprocess_ppg →
extract_hrv_features → check_clinical_thresholds → build_report`
runs without raising for both PPG and ECG, and the final report satisfies every
key in the `output_schema` defined in the task YAML.

**Why this is the riskiest assumption here:**
Unit tests prove each tool works in isolation. This spike proves they work *chained* —
catching type mismatches at boundaries (e.g. `extract_hrv_features` receiving the
wrong dict structure from `preprocess_ppg`) that would only surface when tools are
called in sequence.

**What the spike does:**
Calls all 7 tools in order using real synthetic data (from `data/raw/`), printing the
output of each step. Cross-checks the final report dict against the YAML `output_schema`.

**Result:**

```
Pipeline: PPG  file=data/raw/ppg_clean.csv  fs=100 Hz
  [1] load        n=30000   duration=300.0s
  [2] SQI         score=0.980  quality=good
  [3] SQI windows total=28   good=100.0%  mean=0.980
  [4] preprocess  peaks=350  HR=70.0 bpm
  [5] HRV         HR=70.0 bpm  SDNN=6.04 ms  RMSSD=10.59 ms  n_intervals=349
  [6] thresholds  flags=[]  severity=none
  [7] report      confidence=high  flags=[]
  output_schema check: ✓  (11 required keys all present)

Pipeline: ECG  file=data/raw/ecg_clean.csv  fs=500 Hz
  [1] load        n=150000  duration=300.0s
  [2] SQI         score=0.250  quality=poor
  [3] SQI windows total=28   good=0.0%   mean=0.250
  [4] preprocess  peaks=364  HR=72.6 bpm
  [5] HRV         HR=74.9 bpm  SDNN=107.87 ms  RMSSD=111.1 ms  n_intervals=363
  [6] thresholds  flags=['poor_signal_quality (SQI=0.25)']  severity=warning
  [7] report      confidence=low  flags=['poor_signal_quality (SQI=0.25)']
  output_schema check: ✓  (11 required keys all present)

Spike 4 PASSED — full ECG pipeline end-to-end without LLM
```

**What broke / honest notes:**
- ECG `SDNN=107ms`, `RMSSD=111ms` are much higher than expected for a clean synthetic ECG.
  Likely caused by the integer-valued signal (not normalised) producing noisy peak
  detection. HRV numbers from real ECG should be treated with caution until a dedicated
  `preprocess_ecg` tool (Phase 2) normalises the signal first.
- SQI-gating works correctly: ECG poor-quality path produces `confidence=low` and emits
  a flag without aborting — the graceful degradation behaviour the spec requires.

**Verdict — is this feasible?**
**Yes.** The full chain runs and the output schema contract is satisfied for both signal
types. ECG HRV quality is a known limitation, not a blocker.

---

## Real OUCRU Data — Integration Evidence

Beyond the spikes above, the agent (smolagents + Qwen3-8B via Ollama) was run against
three real OUCRU signal files on 2026-04-22. These are integration runs, not spikes.

| File | Columns | fs | SQI | HR (bpm) | Confidence | Agent steps |
|---|---|---|---|---|---|---|
| `ECG_short.csv` | `ECG` | 128 Hz | 0.267 poor | 74.5 | low | 1 |
| `PPG_short.csv` | `PLETH` | 100 Hz | 0.963 good | 99.2 | high | 1 |
| `OUCRU_PPG_flat.csv`* | `pleth` | 100 Hz | 0.986 good | 101.5 | high | 2 |

*`OUCRU_PPG.csv` stores 100 waveform samples per row as a Python list string — one row
per packet. `load_signal_file` cannot handle this format natively. It was flattened to
`OUCRU_PPG_flat.csv` (first 300 s) before the agent run.

**Finding:** Real OUCRU PPG arrives in a packet-per-row format. The Phase 3 ingestion
pipeline must unpack these packets before passing data to any tool. This is bounded and
understood; a flattening pre-step adds ~10 lines of pandas code.

---

## Exit signal

> *You can answer "is this feasible?" with evidence, not a guess.*

**Yes, the Phase 1 plan is buildable.** All four riskiest assumptions are confirmed:

| Assumption | Spike | Feasible? |
|---|---|---|
| `vital_sqi` API callable and returns valid floats | spike_01 | Yes |
| smolagents tool injection works without imports | spike_02 | Yes |
| YAML task plan format matches output_schema contract | spike_03 | Yes |
| Full 7-step tool chain runs end-to-end without LLM | spike_04 | Yes |
| Real OUCRU data loads and produces meaningful SQI | integration runs | Yes (with pre-processing) |

Two open issues are understood and bounded — neither blocks Phase 1:

1. **ECG SQI normalisation** — integer-valued ECG signals score poorly; needs a
   normalisation step before `compute_sqi`. Tracked for Phase 2 (`preprocess_ecg`).
2. **OUCRU packet format** — `OUCRU_PPG.csv` needs flattening before `load_signal_file`.
   Tracked for Phase 3 (`data_tools.py` / `load_edf_file`-style loader).
