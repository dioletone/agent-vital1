# vital-agent

An agentic system for wearable physiological signal quality monitoring.
Built on `vitalDSP` and `vital-sqi`, powered by a local LLM (Qwen3 via Ollama).

## Architecture

```
User prompt / data trigger
        ↓
   Agent core  (smolagents CodeAgent or raw Ollama loop)
        ↓
   Tool layer
    ├── signal_tools.py  — vitalDSP wrappers (filter, HRV, SpO2, peaks, report)
    └── sqi_tools.py     — vital-sqi wrappers (SQI scoring, windowed quality)
        ↓
   Structured JSON report  (data/processed/)
```

## Stack

| Component | Choice |
|---|---|
| LLM | Qwen3-8B (via Ollama, local — no API key) |
| Agent loop | `smolagents` CodeAgent (default) or raw Ollama JSON mode |
| Signal processing | `vitalDSP` |
| Signal quality | `vital-sqi` |
| Config | YAML task plans (`tasks/`) + `config.yaml` |

## Quick Start

```bash
# 1. Pull model
ollama pull qwen3:8b

# 2. Install dependencies
pip install -r requirements.txt
pip install -e /path/to/vitalDSP
pip install -e /path/to/vital-sqi

# 3. Generate synthetic test data
cd vital-agent/
python scripts/generate_test_data.py

# 4. Run a PPG analysis
python scripts/run_agent.py \
  --prompt "Analyze /abs/path/to/data/raw/ppg_clean.csv" \
  --task ppg_analysis

# 5. Run an ECG analysis
python scripts/run_agent.py \
  --prompt "Analyze /abs/path/to/data/raw/ecg_clean.csv with column ecg and fs 500" \
  --task ecg_analysis

# 6. Batch watcher (processes new files dropped into data/raw/)
python scripts/watch_folder.py
```

## Project Structure

```
vital-agent/
├── agent/
│   └── core.py              # Agent loop, LLM client, tool dispatch, system prompt
├── tools/
│   ├── signal_tools.py      # vitalDSP wrappers: load, preprocess, HRV, SpO2, report
│   └── sqi_tools.py         # vital-sqi wrappers: compute_sqi, compute_sqi_windowed
├── tasks/
│   ├── ppg_analysis.yaml    # Task plan: PPG quality + HRV
│   ├── ecg_analysis.yaml    # Task plan: ECG quality + HRV
│   └── fluid_response.yaml  # Task plan: hemodynamic monitoring (Phase 2)
├── tests/
│   └── test_tools.py        # Unit + integration tests (no LLM required)
├── scripts/
│   ├── run_agent.py         # Interactive CLI
│   ├── watch_folder.py      # Continuous folder watcher
│   └── generate_test_data.py# Synthetic PPG/ECG signal generator
├── scratch/                 # Phase 1 experiment spikes (not production code)
├── dev_docs/                # Planning docs, specs, architecture
├── data/
│   ├── raw/                 # Input signals (CSV, Parquet) — gitignored
│   └── processed/           # Agent output reports (JSON) — gitignored
├── config.yaml              # LLM, paths, thresholds, agent behaviour
├── pyproject.toml
└── requirements.txt
```

## Tools (Phase 1 — implemented)

| Tool | File | Purpose |
|---|---|---|
| `load_signal_file` | signal_tools | Load CSV/Parquet signal by column name |
| `preprocess_ppg` | signal_tools | Bandpass filter + peak detection (PPG or ECG) |
| `extract_hrv_features` | signal_tools | Time + frequency domain HRV from RR intervals |
| `estimate_spo2` | signal_tools | SpO2 from dual-channel PPG (red + IR) |
| `extract_ppg_dc_layer` | signal_tools | DC baseline trend extraction |
| `check_clinical_thresholds` | signal_tools | Flag bradycardia, tachycardia, hypoxemia |
| `build_report` | signal_tools | Compile all results into structured JSON report |
| `compute_sqi` | sqi_tools | Overall signal quality index (0–1) |
| `compute_sqi_windowed` | sqi_tools | Sliding-window SQI for long recordings |

## Running Tests

```bash
# All tests — no LLM or Ollama required
pytest tests/ -v

# Single test
pytest tests/test_tools.py::test_compute_sqi -v
```

## Phase Status

| Phase | Goal | Status |
|---|---|---|
| Phase 1 | PPG + ECG end-to-end, all tools tested | **Complete** |
| Phase 2 | Memory, ECG neurokit2 tools, fluid response | Not started |
| Phase 3 | EDF loading, batch scanning, API server | Not started |

See `dev_docs/04_implementation_plan/roadmap.md` for full task breakdown.
See `experiments.md` for Phase 1 experiment results and evidence.
