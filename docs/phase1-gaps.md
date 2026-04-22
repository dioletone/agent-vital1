# Phase 1 Vital-Agent: Known Gaps and Observed Behaviours

Collected from end-to-end runs on `ppg_clean.csv` and `ppg_noisy.csv` using
Qwen3-8B via Ollama and smolagents `CodeAgent`. All gaps below were discovered
during live test runs on 2026-04-21.

---

## 1. Report Results Summary

| Field              | ppg_clean.csv          | ppg_noisy.csv          |
|--------------------|------------------------|------------------------|
| SQI score          | 0.98 (good)            | 0.832 (good)           |
| Heart rate         | null (bug — see §4.4)  | 75.0 bpm               |
| mean_rr_ms         | 857.1 ms               | 812.96 ms              |
| SDNN               | 6.04 ms                | 84.03 ms               |
| RMSSD              | 10.59 ms               | 88.24 ms               |
| LF/HF ratio        | 0.126                  | 1.054                  |
| SpO2               | null (single channel)  | null (single channel)  |
| Clinical flags     | tachycardia (bug — see §4.5) | none             |
| Confidence         | high                   | high                   |
| Steps to complete  | 1 (after prompt fixes) | 1 (after prompt fixes) |

---

## 2. LLM Behaviour Patterns (Qwen3-8B)

### 2.1 JSON/Python syntax confusion
**Symptom:** When calling `final_answer()`, the model writes JSON-literal syntax
(`null`, `true`, `false`) instead of Python (`None`, `True`, `False`), causing:

```
InterpreterError: The variable `null` is not defined.
```

**Cause:** Qwen3-8B conflates Python dict syntax with JSON when constructing
`final_answer({...})` from scratch.

**Fix applied:** Prompt ends with `final_answer(report)` — referencing the
already-built Python variable — instead of letting the model serialize inline.

---

### 2.2 Multi-step re-initialization loop
**Symptom:** After any tool call error in step N, the model re-calls
`load_signal_file()` from scratch in step N+1, discarding all previously
computed variables.

**Cause:** CodeAgent steps are independent code blocks; the LLM pattern-matches
on "something failed, restart from the beginning."

**Fix applied:**
- Prompt explicitly says "Run this exact code in one block — do not modify it."
- `tasks/ppg_analysis.yaml` load_signal step says "Do NOT call load_signal_file
  again after this step."

---

### 2.3 Parameter name aliasing
**Symptom:** The LLM generates many name variants for the same parameter:

| Intended parameter   | Variants observed                              |
|----------------------|------------------------------------------------|
| `heart_rate_bpm`     | `heart_rate`, `hr`, `heart_rate_bpm`           |
| `spo2_pct`           | `spo2`, `spo2_pct`                             |
| `sqi_score`          | `sqi`, `sqi_score`                             |
| `rr_intervals_ms`    | `rr_intervals`, `signal`                       |
| `hrv` (ignored dict) | `hrv`, `hrv_features`                          |

**Fix applied:** All aliases added as explicit `Optional` parameters with
docstring entries. smolagents `@tool` raises `DocstringParsingException` if any
parameter lacks a docstring line.

---

### 2.4 `locals()` forbidden in sandbox
**Symptom:** Model writes:

```python
spo2_pct = spo2_result['spo2_pct'] if "spo2_result" in locals() else None
```

smolagents CodeAgent sandbox blocks `locals()`:

```
InterpreterError: Forbidden function evaluation: 'locals' is not among the
explicitly allowed tools or defined/imported in the preceding code
```

**Fix applied:** Prompt omits the conditional SpO2 path entirely when only one
channel is present.

---

### 2.5 Ellipsis as argument
**Symptom:** After generating a multi-step plan, the model abbreviates earlier
calls:

```python
signal, metadata = load_signal_file(...)
```

Python passes `Ellipsis` as the argument:

```
TypeError: argument should be a str or an os.PathLike object where __fspath__
returns a str, not 'ellipsis'
```

**Fix applied:** Single-block prompt with explicit argument values prevents
abbreviation.

---

## 3. Tool Layer Bugs (Fixed During Session)

### 3.1 SQI return type — tuple vs dict access
**Bug:** `compute_sqi()` returned a plain dict. LLM sometimes tuple-unpacked it
(`score, details = compute_sqi(...)`) and sometimes used dict access
(`result["score"]`), causing `ValueError: too many values to unpack` or
`KeyError`.

**Fix:** Created `SQIResult(tuple)` — a tuple subclass that supports both
tuple-unpack AND dict-key access simultaneously.

---

### 3.2 `sqi` field serialized as list in report
**Bug:** When `SQIResult` (a tuple subclass) was passed directly to
`build_report(sqi=...)`, it serialized as `[0.98, {...}]` rather than a dict.
Visible in `ppg_clean_report.json`:

```json
"sqi": [0.98, {"sqi_score": 0.98, "quality_label": "good", ...}]
```

**Fix:** `build_report()` unwraps `SQIResult` instances before building the
report dict. The `ppg_noisy_report.json` shows the correct structure.

---

### 3.3 RR interval passed as heart rate
**Bug:** Model passed `mean_rr_ms` (857 ms) as `heart_rate_bpm`, triggering a
false tachycardia flag ("tachycardia (HR=857.1 bpm)").

**Fix:** `check_clinical_thresholds()` detects values > 300 and converts via
`60000 / value` (ms → BPM). The `ppg_clean_report.json` still shows this bug
because the clean run predated the fix.

---

### 3.4 `heart_rate_bpm` missing from clean report
**Bug:** For `ppg_clean.csv`, the model did not extract and pass
`heart_rate_bpm` to `build_report()`, leaving it `null`.

**Root cause:** The explicit-code prompt for the noisy run included
`heart_rate_bpm=hrv['heart_rate_bpm']`; the earlier clean run used a free-form
prompt that the model chose to handle differently.

**Fix for production:** `build_report()` should derive `heart_rate_bpm` from
HRV dict if not explicitly passed.

---

## 4. Signal Processing Observations

### 4.1 Frequency-domain HRV values differ greatly between files
| Metric    | ppg_clean | ppg_noisy |
|-----------|-----------|-----------|
| LF power  | 0.031     | 474.8     |
| HF power  | 0.250     | 450.3     |
| VLF power | 0.0002    | 949.98    |

The synthetic clean signal (pure sinusoid) has extremely low HRV variance
(SDNN=6 ms), which collapses frequency-domain power near zero. The noisy
signal has realistic HRV spread. This is expected for synthetic data but means
the clean signal is not a good clinical test case for frequency analysis.

### 4.2 Entropy SQI raw values exceed 1.0
`entropy_sqi` returns values of ~10.3. The normalisation function clamps to 1.0
correctly, but the raw `sub_scores` dict in the report shows values like 10.3,
which would confuse a clinical reviewer expecting 0–1 scores.

**Recommendation:** Normalise sub_scores before including in report, or add a
note that raw sub-scores use metric-native scales.

### 4.3 SpO2 always null in both runs
Both test files are single-channel PPG. SpO2 estimation (ratio-of-ratios)
requires separate red and IR channels. The agent correctly skips this step.

---

## 5. Performance

| Metric                  | Observed             |
|-------------------------|----------------------|
| Successful run duration | ~62–72 s (1 step)    |
| Failed step duration    | 33–201 s per step    |
| Tokens per step         | 4k–12k input tokens  |
| Max steps observed      | 4 (before kill)      |
| LLM temperature         | 0.3                  |
| Ollama model            | qwen3:8b             |

Retry loops with re-initialization can push wall time to 10+ minutes. With a
deterministic single-block prompt, the pipeline completes in one step (~70 s).

---

## 6. Gaps for Phase 2 (Production Backend)

| # | Gap | Priority |
|---|-----|----------|
| G1 | LLM must not write `final_answer()` from scratch — always reference variable | High |
| G2 | All tool parameters need canonical names + aliases validated at import time | High |
| G3 | `build_report()` should auto-derive `heart_rate_bpm` from HRV dict | Medium |
| G4 | Normalise SQI sub-scores to 0–1 range before report serialization | Medium |
| G5 | Frequency-domain HRV needs minimum RR variance guard (skip if SDNN < 10 ms) | Medium |
| G6 | SpO2: surface clearly in report that it was skipped and why | Low |
| G7 | Add multi-channel signal loader (red + IR) to test SpO2 path | Low |
| G8 | Switch to Gemini (production) — expected to have better Python/JSON separation | High |
