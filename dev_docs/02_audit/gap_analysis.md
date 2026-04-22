# Gap Analysis

> Every issue found in the audit, ranked by severity and grouped by category.
> Each gap has a clear fix description and priority.

## Severity Legend

| Level | Meaning |
|---|---|
| **CRITICAL** | Blocks execution — code references something that doesn't exist |
| **HIGH** | Significant functionality gap — feature described but not built |
| **MEDIUM** | Quality/maintainability issue — works but fragile or incomplete |
| **LOW** | Nice-to-have — polish, docs, minor improvements |

---

## 1. Missing Implementations (CRITICAL / HIGH)

### GAP-001: `build_report` tool not implemented
- **Severity**: CRITICAL
- **Impact**: `ppg_analysis.yaml` step `generate_report` and `fluid_response.yaml` step `generate_report` both reference `build_report` — agent cannot complete these workflows
- **Where**: Referenced in `tasks/ppg_analysis.yaml:78`, `tasks/fluid_response.yaml:75`
- **Fix**: Create `build_report` tool in `tools/signal_tools.py` or a new `tools/report_tools.py`. It should accept all step results and compile them into the output_schema defined in the task YAML.
- **Priority**: Phase 1

### GAP-002: 5 tools in `fluid_response.yaml` don't exist
- **Severity**: CRITICAL
- **Impact**: The entire fluid response monitoring workflow is non-functional
- **Missing tools**:
  - `extract_ppg_ac_features` — AC amplitude variation, perfusion index, pulse amplitude variation
  - `compute_ptt` — Pulse transit time from ECG R-peak to PPG systolic peak
  - `extract_respiratory_features` — Respiratory rate from PPG amplitude/frequency modulation
  - `estimate_fluid_responsiveness` — PPV proxy score from amplitude variation
  - `build_report` — (same as GAP-001)
- **Where**: `tasks/fluid_response.yaml` steps 3-7
- **Fix**: Implement all 5 tools. `extract_ppg_ac_features` and `estimate_fluid_responsiveness` can use vitalDSP. `compute_ptt` and `extract_respiratory_features` may need neurokit2 or custom scipy code.
- **Priority**: Phase 2

### GAP-003: `agent/memory.py` not implemented
- **Severity**: HIGH
- **Impact**: Agent has no session state — cannot reference past analyses, no result history. The `memory_window: 10` config setting is unused.
- **Where**: `config.yaml:12` references it, README lists it
- **Fix**: Implement memory module with: session state tracking, result history with window, cross-analysis references.
- **Priority**: Phase 2

### GAP-004: `agent/prompts.py` not implemented
- **Severity**: MEDIUM
- **Impact**: `build_system_prompt()` exists inline in `core.py` but is basic. No reusable prompt templates for different scenarios (multi-file, comparison, trend analysis).
- **Fix**: Extract prompt building to dedicated module with templates.
- **Priority**: Phase 2

### GAP-005: `tools/analysis_tools.py` not implemented
- **Severity**: HIGH
- **Impact**: No neurokit2 integration — ECG processing, respiratory analysis, and supplementary biosignal features are unavailable.
- **Fix**: Implement neurokit2 wrappers: ECG R-peak detection, respiratory rate, QRS duration, arrhythmia flags.
- **Priority**: Phase 2

### GAP-006: `tools/data_tools.py` not implemented
- **Severity**: MEDIUM
- **Impact**: No EDF file support (despite pyedflib in requirements), no batch scanning utility, no database queries.
- **Fix**: Implement data loading for EDF, batch file scanning, and optional DB connector.
- **Priority**: Phase 3

### GAP-007: `tasks/ecg_analysis.yaml` not implemented
- **Severity**: HIGH
- **Impact**: No ECG analysis workflow despite being listed in README.
- **Fix**: Create ECG task plan with steps: load → SQI → R-peak detection → HRV → QRS analysis → arrhythmia screen → thresholds → report.
- **Priority**: Phase 2 (after analysis_tools.py)

---

## 2. Inconsistencies (MEDIUM)

### GAP-008: Raw Ollama mode missing 3 tool schemas
- **Severity**: MEDIUM
- **Impact**: When using `--mode raw`, the LLM cannot call `estimate_spo2`, `extract_ppg_dc_layer`, or `compute_sqi_windowed` because their schemas are not declared in `_tool_schemas()`.
- **Where**: `agent/core.py` lines 186-268 — only 5 schemas declared, but `_load_tools()` registers 8 tools
- **Fix**: Add schemas for all 8 tools. Consider auto-generating schemas from function signatures and docstrings instead of manual declaration.
- **Priority**: Phase 1

### GAP-009: README describes a structure that doesn't match reality
- **Severity**: MEDIUM
- **Impact**: Misleading for anyone reading the README — they expect files and directories that don't exist.
- **Fix**: Update README after implementation to reflect actual structure. Or add a note marking aspirational items.
- **Priority**: Phase 1

### GAP-010: `watch_folder.py` result extraction assumes wrong structure
- **Severity**: MEDIUM
- **Impact**: Line `result.get("flags", [])` assumes the agent returns a dict with top-level `flags`. But the agent's final result structure depends on the LLM's output, which may nest flags differently (e.g., inside `check_clinical_thresholds`'s return). Flags preview will often be empty.
- **Where**: `scripts/watch_folder.py:82`
- **Fix**: Either standardize the agent output format (via `build_report` tool) or make the watcher's flag extraction more robust (search nested dicts).
- **Priority**: Phase 1 (fixed by implementing `build_report`)

---

## 3. Packaging and Structure (MEDIUM / LOW)

### GAP-011: No `__init__.py` files
- **Severity**: MEDIUM
- **Impact**: All scripts use `sys.path.insert(0, ...)` hack for imports. Fragile, breaks if run from different directories, prevents proper packaging.
- **Where**: `agent/`, `tools/`, `tests/`, `scripts/`
- **Fix**: Add `__init__.py` to `agent/`, `tools/`, `tests/`. Create `pyproject.toml` or `setup.py` for proper package installation.
- **Priority**: Phase 1

### GAP-012: No `.gitignore`
- **Severity**: LOW
- **Impact**: Risk of committing `data/`, `__pycache__/`, `.processed_files.json`, `.env`, IDE files.
- **Fix**: Add standard Python `.gitignore` plus project-specific entries.
- **Priority**: Phase 1

### GAP-013: No `pyproject.toml` or `setup.py`
- **Severity**: MEDIUM
- **Impact**: Cannot `pip install -e .` for development. No proper package metadata.
- **Fix**: Create `pyproject.toml` with project metadata, dependencies, and entry points.
- **Priority**: Phase 1

---

## 4. Testing Gaps (MEDIUM)

### GAP-014: 3 tools have no tests
- **Severity**: MEDIUM
- **Impact**: `estimate_spo2`, `compute_sqi`, `compute_sqi_windowed` are untested.
- **Fix**: Add tests with synthetic dual-channel data (for SpO2) and synthetic noisy/clean signals (for SQI).
- **Priority**: Phase 1

### GAP-015: No agent integration test
- **Severity**: HIGH
- **Impact**: No way to verify the full agent loop works without running Ollama. Cannot catch prompt regressions.
- **Fix**: Create integration test with mocked LLM that returns predefined tool calls. Verify complete workflow produces valid report.
- **Priority**: Phase 2

### GAP-016: No test for watch_folder.py
- **Severity**: LOW
- **Impact**: File watcher logic (fingerprinting, polling, deduplication) is untested.
- **Fix**: Unit test for `file_fingerprint()`, `load_processed()`/`save_processed()`, and `process_file()` with mocked agent.
- **Priority**: Phase 3

---

## 5. Summary Table

| ID | Description | Severity | Phase |
|---|---|---|---|
| GAP-001 | `build_report` tool missing | CRITICAL | 1 |
| GAP-002 | 5 fluid response tools missing | CRITICAL | 2 |
| GAP-003 | `agent/memory.py` missing | HIGH | 2 |
| GAP-004 | `agent/prompts.py` missing | MEDIUM | 2 |
| GAP-005 | `tools/analysis_tools.py` missing | HIGH | 2 |
| GAP-006 | `tools/data_tools.py` missing | MEDIUM | 3 |
| GAP-007 | `tasks/ecg_analysis.yaml` missing | HIGH | 2 |
| GAP-008 | Raw mode missing 3 tool schemas | MEDIUM | 1 |
| GAP-009 | README doesn't match reality | MEDIUM | 1 |
| GAP-010 | Watch folder flag extraction fragile | MEDIUM | 1 |
| GAP-011 | No `__init__.py` files | MEDIUM | 1 |
| GAP-012 | No `.gitignore` | LOW | 1 |
| GAP-013 | No `pyproject.toml` | MEDIUM | 1 |
| GAP-014 | 3 tools untested | MEDIUM | 1 |
| GAP-015 | No agent integration test | HIGH | 2 |
| GAP-016 | No watcher test | LOW | 3 |
