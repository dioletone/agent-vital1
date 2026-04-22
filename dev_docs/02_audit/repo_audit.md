# Repository Audit

> Full inventory of what exists in the `vital-agent` codebase as of the audit date.
> This document records facts — no opinions. See [gap_analysis.md](gap_analysis.md) for issues and fixes.

## 1. File Inventory

### Files That Exist

| Path | Type | Lines | Status |
|---|---|---|---|
| `README.md` | Doc | 76 | Describes aspirational structure, not actual |
| `requirements.txt` | Config | 22 | Functional but vitalDSP/vital-sqi commented out |
| `config.yaml` | Config | 30 | Complete and well-structured |
| `agent/core.py` | Python | 353 | Core agent — two modes, functional |
| `tools/signal_tools.py` | Python | 349 | 6 tool functions, all decorated |
| `tools/sqi_tools.py` | Python | 139 | 2 tool functions, both decorated |
| `tasks/ppg_analysis.yaml` | YAML | 103 | PPG workflow — references 1 missing tool |
| `tasks/fluid_response.yaml` | YAML | 90 | Fluid response — references 5 missing tools |
| `scripts/run_agent.py` | Python | 68 | CLI entry point, functional |
| `scripts/watch_folder.py` | Python | 142 | Folder watcher, functional |
| `tests/test_tools.py` | Python | 144 | 5 test functions for signal tools |

### Files Described in README But Missing

| Path | Described Purpose |
|---|---|
| `agent/memory.py` | Session state and result history |
| `agent/prompts.py` | System prompt builder (partially exists in core.py) |
| `tools/analysis_tools.py` | neurokit2 / scipy extras |
| `tools/data_tools.py` | File I/O, batch scan, DB query |
| `tasks/ecg_analysis.yaml` | ECG arrhythmia screening workflow |
| `data/raw/` | Directory exists but empty (no sample data) |
| `data/processed/` | Directory does not exist (created at runtime) |

### Structural Files Missing (not in README either)

| Path | Purpose |
|---|---|
| `agent/__init__.py` | Package init — required for clean imports |
| `tools/__init__.py` | Package init |
| `tasks/__init__.py` | Package init (optional, YAML-only dir) |
| `scripts/__init__.py` | Package init (optional) |
| `tests/__init__.py` | Package init |
| `.gitignore` | Git ignore rules |
| `pyproject.toml` or `setup.py` | Python packaging config |

## 2. Dependency Analysis

### requirements.txt Contents

```
smolagents>=1.0.0          # agent framework
ollama>=0.3.0              # Ollama Python client
numpy>=1.24.0
scipy>=1.11.0
pandas>=2.0.0
neurokit2>=0.2.7           # supplementary biosignal
pyyaml>=6.0
requests>=2.31.0
pyarrow>=14.0.0            # Parquet support
pyedflib>=0.1.30           # EDF support (optional)
pytest>=7.4.0
```

### Missing from requirements.txt

| Package | Used Where | Status |
|---|---|---|
| `vitalDSP` | `tools/signal_tools.py` | Commented out — needs local install |
| `vital-sqi` | `tools/sqi_tools.py` | Commented out — needs local install |

## 3. Tool Inventory

### Registered Tools (8 total)

| Tool | File | Decorated | In smolagents | In raw schemas | Tested |
|---|---|---|---|---|---|
| `load_signal_file` | signal_tools.py | Yes | Yes | Yes | Yes |
| `preprocess_ppg` | signal_tools.py | Yes | Yes | Yes | Yes |
| `extract_hrv_features` | signal_tools.py | Yes | Yes | Yes | Yes |
| `estimate_spo2` | signal_tools.py | Yes | Yes | **No** | **No** |
| `extract_ppg_dc_layer` | signal_tools.py | Yes | Yes | **No** | Yes |
| `check_clinical_thresholds` | signal_tools.py | Yes | Yes | Yes | Yes |
| `compute_sqi` | sqi_tools.py | Yes | Yes | Yes | **No** |
| `compute_sqi_windowed` | sqi_tools.py | Yes | Yes | **No** | **No** |

### Tools Referenced in Task YAMLs But Not Implemented

| Tool | Referenced In | Purpose |
|---|---|---|
| `build_report` | ppg_analysis.yaml, fluid_response.yaml | Compile results into final JSON |
| `extract_ppg_ac_features` | fluid_response.yaml | AC amplitude variation, perfusion index |
| `compute_ptt` | fluid_response.yaml | Pulse transit time from ECG+PPG |
| `extract_respiratory_features` | fluid_response.yaml | Respiratory rate from PPG modulation |
| `estimate_fluid_responsiveness` | fluid_response.yaml | PPV proxy from PPG amplitude variation |

## 4. Config Structure (config.yaml)

```yaml
llm:
  provider: ollama
  model: qwen3:8b
  base_url: http://localhost:11434
  temperature: 0.1
  max_tokens: 4096

agent:
  max_steps: 15
  verbose: true
  memory_window: 10        # referenced in config but no memory.py exists

data:
  raw_dir: data/raw
  processed_dir: data/processed
  watch_extensions: [.csv, .parquet, .edf, .txt]
  default_fs: 100

signal:
  ppg_fs: 100
  ecg_fs: 500
  default_window_sec: 30

thresholds:
  sqi_min: 0.5
  hr_min: 40
  hr_max: 200
  spo2_min: 88
```

## 5. Agent Core Analysis (agent/core.py)

### Functions and Classes

| Entity | Type | Purpose | Status |
|---|---|---|---|
| `load_config()` | Function | Load config.yaml | Working |
| `load_task_plan()` | Function | Load task YAML by name | Working |
| `build_system_prompt()` | Function | Inject task plan + thresholds into system prompt | Working |
| `run_with_smolagents()` | Function | CodeAgent mode — registers 8 tools, runs loop | Working |
| `OllamaAgent` | Class | Raw Ollama mode — manual tool-call loop | Working but incomplete |
| `OllamaAgent._tool_schemas()` | Method | Generate tool schemas for Ollama API | **Only 5 of 8 tools** |
| `OllamaAgent.run()` | Method | The agent loop | Working |

### Import Structure

All tools are imported inline within functions (lazy imports). No `__init__.py` files — uses `sys.path.insert` in scripts.

## 6. Test Coverage

| Area | Coverage | Notes |
|---|---|---|
| `load_signal_file` | Tested | Creates synthetic CSV, verifies load |
| `preprocess_ppg` | Tested | Synthetic PPG, checks peaks/HR |
| `extract_hrv_features` | Tested | 60s synthetic, checks SDNN/RMSSD |
| `check_clinical_thresholds` | Tested | Normal + abnormal cases |
| `extract_ppg_dc_layer` | Tested | Checks DC trend downsampling |
| `estimate_spo2` | **Not tested** | Needs dual-channel synthetic data |
| `compute_sqi` | **Not tested** | Depends on vital-sqi install |
| `compute_sqi_windowed` | **Not tested** | Depends on vital-sqi install |
| Agent integration | **Not tested** | No end-to-end test with mocked LLM |
| Watch folder | **Not tested** | No test for file watcher logic |
