# Implementation Roadmap

## Overview

Three phases, ordered by dependency and priority. Each phase builds on the previous and delivers a testable milestone.

```
Phase 1: Foundation & PPG Workflow        ─── "Make it work end-to-end"
    │
    ▼
Phase 2: Expand Capabilities              ─── "Add ECG, memory, fluid response"
    │
    ▼
Phase 3: Polish & Production              ─── "Data tools, API, dashboard"
```

---

## Phase 1: Foundation & PPG Workflow

> Goal: Fix structural issues and make the PPG analysis workflow fully functional end-to-end.

### What This Phase Delivers
- Clean package structure with proper imports
- All 8 existing tools tested
- `build_report` tool implemented
- PPG analysis workflow runs from start to finish
- Raw Ollama mode has complete tool schemas

### Tasks

| # | Task | Fixes Gap | Effort | Files |
|---|---|---|---|---|
| 1.1 | Add `__init__.py` files | GAP-011 | 15 min | `agent/__init__.py`, `tools/__init__.py`, `tests/__init__.py` |
| 1.2 | Add `.gitignore` | GAP-012 | 10 min | `.gitignore` |
| 1.3 | Create `pyproject.toml` | GAP-013 | 30 min | `pyproject.toml` |
| 1.4 | Fix `requirements.txt` — uncomment vitalDSP/vital-sqi or add as optional deps | GAP in requirements | 10 min | `requirements.txt` |
| 1.5 | Implement `build_report` tool | GAP-001 | 1 hr | `tools/report_tools.py` |
| 1.6 | Add missing tool schemas to `OllamaAgent._tool_schemas()` | GAP-008 | 45 min | `agent/core.py` |
| 1.7 | Add tests for `compute_sqi`, `estimate_spo2`, `compute_sqi_windowed` | GAP-014 | 1 hr | `tests/test_sqi_tools.py`, update `tests/test_tools.py` |
| 1.8 | Register `build_report` in agent core | — | 15 min | `agent/core.py` |
| 1.9 | Update `ppg_analysis.yaml` to reference existing tools correctly | GAP-010 | 15 min | `tasks/ppg_analysis.yaml` |
| 1.10 | Update README to reflect actual state | GAP-009 | 30 min | `README.md` |

### Estimated Total: ~5 hours

### Acceptance Criteria
- `pytest tests/ -v` passes (all tool tests)
- `python scripts/run_agent.py --prompt "Analyze test.csv" --task ppg_analysis` completes and produces a valid JSON report
- Both `smolagents` and `raw` modes work

---

## Phase 2: Expand Capabilities

> Goal: Add ECG analysis, memory system, fluid response tools, and prompt engineering.

### What This Phase Delivers
- Agent memory (session state, result history)
- Reusable prompt templates
- neurokit2-based ECG analysis tools
- Complete fluid response monitoring workflow
- ECG analysis task plan

### Tasks

| # | Task | Fixes Gap | Effort | Files |
|---|---|---|---|---|
| 2.1 | Implement `agent/memory.py` | GAP-003 | 2 hr | `agent/memory.py` |
| 2.2 | Integrate memory into agent loop | GAP-003 | 1 hr | `agent/core.py` |
| 2.3 | Implement `agent/prompts.py` | GAP-004 | 1.5 hr | `agent/prompts.py` |
| 2.4 | Implement `tools/analysis_tools.py` (neurokit2 wrappers) | GAP-005 | 3 hr | `tools/analysis_tools.py` |
| 2.5 | Implement `extract_ppg_ac_features` | GAP-002 | 1.5 hr | `tools/signal_tools.py` or new file |
| 2.6 | Implement `compute_ptt` | GAP-002 | 1.5 hr | `tools/analysis_tools.py` |
| 2.7 | Implement `extract_respiratory_features` | GAP-002 | 1.5 hr | `tools/analysis_tools.py` |
| 2.8 | Implement `estimate_fluid_responsiveness` | GAP-002 | 1 hr | `tools/signal_tools.py` or new file |
| 2.9 | Create `tasks/ecg_analysis.yaml` | GAP-007 | 1 hr | `tasks/ecg_analysis.yaml` |
| 2.10 | Update `tasks/fluid_response.yaml` — fix tool references | GAP-002 | 30 min | `tasks/fluid_response.yaml` |
| 2.11 | Register all new tools in agent core | — | 30 min | `agent/core.py` |
| 2.12 | Agent integration test (mocked LLM) | GAP-015 | 2 hr | `tests/test_agent.py` |
| 2.13 | Tests for all new tools | — | 2 hr | `tests/test_analysis_tools.py` |

### Estimated Total: ~19 hours

### Acceptance Criteria
- Agent remembers past tool results within a session
- ECG analysis runs end-to-end with synthetic data
- Fluid response monitoring runs end-to-end
- Integration test verifies complete agent loop with mocked LLM

---

## Phase 3: Polish & Production

> Goal: Data tools, production hardening, optional API server.

### What This Phase Delivers
- EDF file loading support
- Batch file scanning utility
- Database connector (optional)
- Improved error handling and logging
- API server for dashboard integration (optional)
- Watcher tests

### Tasks

| # | Task | Fixes Gap | Effort | Files |
|---|---|---|---|---|
| 3.1 | Implement `tools/data_tools.py` — EDF loader | GAP-006 | 2 hr | `tools/data_tools.py` |
| 3.2 | Implement batch scanning in `data_tools.py` | GAP-006 | 1 hr | `tools/data_tools.py` |
| 3.3 | Add structured logging (replace print statements) | — | 1.5 hr | All Python files |
| 3.4 | Add retry logic to `OllamaAgent._call_ollama()` | — | 30 min | `agent/core.py` |
| 3.5 | Watcher tests | GAP-016 | 1 hr | `tests/test_watcher.py` |
| 3.6 | [Optional] FastAPI server | — | 3 hr | `api/server.py` |
| 3.7 | [Optional] Database connector | GAP-006 | 2 hr | `tools/data_tools.py` |
| 3.8 | Final README update | — | 30 min | `README.md` |

### Estimated Total: ~12 hours (core), +5 hours (optional API/DB)

### Acceptance Criteria
- EDF files load correctly
- Batch scanner finds and categorizes signal files
- All edge cases have proper error messages
- Watcher test passes

---

## Dependency Graph

```
Phase 1
  1.1 ──┐
  1.2 ──┤
  1.3 ──┤── (all independent, can be done in parallel)
  1.4 ──┘
  1.5 (build_report) ──┐
  1.6 (raw schemas) ───┤── 1.8 (register in core) ── 1.9 (fix ppg yaml)
  1.7 (new tests) ─────┘

Phase 2 (depends on Phase 1 completion)
  2.1 (memory) ── 2.2 (integrate memory)
  2.3 (prompts) ── (integrates with 2.2)
  2.4 (analysis_tools) ──┬── 2.6 (PTT)
                         ├── 2.7 (respiratory)
                         └── 2.9 (ecg yaml)
  2.5 (AC features) ──┬── 2.8 (fluid score)
  2.7 (respiratory) ──┘    └── 2.10 (fix fluid yaml)
  2.11 (register tools) ── depends on 2.4-2.8
  2.12 (integration test) ── depends on 2.11
  2.13 (tool tests) ── depends on 2.4-2.8

Phase 3 (depends on Phase 2 completion)
  3.1-3.2 (data tools) ── independent
  3.3 (logging) ── independent
  3.4 (retry logic) ── independent
  3.5 (watcher tests) ── independent
  3.6-3.7 (API/DB) ── optional, independent
```

---

## Timeline Estimate

| Phase | Core Hours | Optional | Milestone |
|---|---|---|---|
| Phase 1 | ~5 hrs | — | PPG workflow end-to-end |
| Phase 2 | ~19 hrs | — | ECG + fluid response + memory |
| Phase 3 | ~7 hrs | +5 hrs | Production-ready |
| **Total** | **~31 hrs** | **+5 hrs** | **Complete system** |
