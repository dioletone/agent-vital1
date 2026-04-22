# System Architecture

## 1. Layer Diagram

```
┌─────────────────────────────────────────────────────────────────┐
│                        ENTRY POINTS                              │
│                                                                  │
│   run_agent.py (CLI)      watch_folder.py (batch)    [future]   │
│   --prompt "..."          polls data/raw/            API server  │
│   --task ppg_analysis     auto-triggers agent                    │
│   --mode smolagents                                              │
└────────────────────────────┬────────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│                        AGENT CORE                                │
│                                                                  │
│   ┌──────────────┐  ┌──────────────┐  ┌───────────────────┐    │
│   │ Prompt Engine │  │  Agent Loop  │  │     Memory        │    │
│   │              │  │              │  │                   │    │
│   │ • system     │  │ • reason     │  │ • session state   │    │
│   │   prompt     │  │ • act (tool) │  │ • result history  │    │
│   │ • task plan  │  │ • observe    │  │ • cross-analysis  │    │
│   │   injection  │  │ • decide     │  │   references      │    │
│   │ • threshold  │  │ • loop/done  │  │                   │    │
│   │   context    │  │              │  │                   │    │
│   └──────┬───────┘  └──────┬───────┘  └───────┬───────────┘    │
│          │                 │                   │                 │
│          └─────────────────┼───────────────────┘                │
│                            │                                     │
│                    ┌───────┴────────┐                            │
│                    │  LLM Backend   │                            │
│                    │                │                            │
│                    │ smolagents     │                            │
│                    │ CodeAgent      │   ← writes Python code    │
│                    │       or       │                            │
│                    │ OllamaAgent    │   ← JSON tool calls       │
│                    │ (raw mode)     │                            │
│                    └───────┬────────┘                            │
└────────────────────────────┬────────────────────────────────────┘
                             │ tool calls
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│                        TOOL LAYER                                │
│                                                                  │
│   ┌─────────────────┐  ┌────────────────┐  ┌────────────────┐  │
│   │ signal_tools.py │  │  sqi_tools.py  │  │analysis_tools  │  │
│   │                 │  │                │  │  .py (TODO)    │  │
│   │ load_signal_file│  │ compute_sqi    │  │                │  │
│   │ preprocess_ppg  │  │ compute_sqi_   │  │ ecg_process    │  │
│   │ extract_hrv_    │  │   windowed     │  │ respiratory    │  │
│   │   features      │  │                │  │ arrhythmia     │  │
│   │ estimate_spo2   │  └────────────────┘  └────────────────┘  │
│   │ extract_ppg_    │                                           │
│   │   dc_layer      │  ┌────────────────┐  ┌────────────────┐  │
│   │ check_clinical_ │  │ data_tools.py  │  │ report_tools   │  │
│   │   thresholds    │  │   (TODO)       │  │   .py (TODO)   │  │
│   │                 │  │                │  │                │  │
│   │                 │  │ load_edf       │  │ build_report   │  │
│   │                 │  │ batch_scan     │  │                │  │
│   │                 │  │ db_query       │  │                │  │
│   └─────────────────┘  └────────────────┘  └────────────────┘  │
└────────────────────────────┬────────────────────────────────────┘
                             │ calls libraries
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│                    LIBRARY LAYER                                 │
│                                                                  │
│   ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────────┐  │
│   │ vitalDSP │  │vital-sqi │  │neurokit2 │  │scipy / numpy │  │
│   │          │  │          │  │          │  │              │  │
│   │ Signal   │  │ Quality  │  │ ECG      │  │ Foundation   │  │
│   │ Process  │  │ Assess   │  │ Resp     │  │ numerics     │  │
│   │ Peak Det │  │ Windowed │  │ Bio      │  │              │  │
│   │ HRV      │  │ Scoring  │  │ signals  │  │              │  │
│   │ SpO2     │  │          │  │          │  │              │  │
│   └──────────┘  └──────────┘  └──────────┘  └──────────────┘  │
└─────────────────────────────────────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│                    CONFIGURATION                                 │
│                                                                  │
│   config.yaml              tasks/*.yaml                          │
│   • LLM settings           • ppg_analysis.yaml                  │
│   • agent params            • ecg_analysis.yaml (TODO)          │
│   • data paths              • fluid_response.yaml               │
│   • signal params           • [custom task plans]               │
│   • thresholds                                                   │
└─────────────────────────────────────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│                    OUTPUT                                         │
│                                                                  │
│   data/processed/*.json    stdout (verbose)    [future] API     │
│   Structured reports       Agent reasoning     REST endpoints   │
│   with SQI, HRV, flags    trace               Dashboard feed   │
└─────────────────────────────────────────────────────────────────┘
```

## 2. Data Flow — PPG Analysis (Happy Path)

```
User: "Analyze data/raw/patient_01_ppg.csv"
  │
  ▼
[Agent Core] reads task plan: ppg_analysis.yaml
  │
  ▼ Step 1
[load_signal_file] → {"signal": [...3000 floats...], "fs": 100, "duration": 30.0}
  │
  ▼ Step 2
[compute_sqi] → {"sqi_score": 0.82, "quality_label": "good"}
  │
  │ Agent reasons: "SQI is 0.82 > 0.5 threshold, signal is good quality"
  │
  ▼ Step 3
[preprocess_ppg] → {"filtered_signal": [...], "peaks_indices": [...], "rr_intervals_ms": [...], "heart_rate_bpm": 72.3}
  │
  ▼ Step 4
[extract_hrv_features] → {"sdnn_ms": 45.2, "rmssd_ms": 32.1, "lf_hf_ratio": 1.8, ...}
  │
  │ Agent reasons: "Only one channel (ppg), no red/IR — skip SpO2 step"
  │
  ▼ Step 5 (SpO2 skipped)
  │
  ▼ Step 6
[check_clinical_thresholds] → {"flags": [], "severity": "none", "summary": "All values within normal range."}
  │
  ▼ Step 7
[build_report] → full structured JSON report
  │
  ▼
Output: data/processed/patient_01_ppg_result.json
```

## 3. Data Flow — Error/Degraded Path

```
User: "Analyze data/raw/noisy_recording.csv"
  │
  ▼ Step 1
[load_signal_file] → {"signal": [...], "fs": 100}
  │
  ▼ Step 2
[compute_sqi] → {"sqi_score": 0.31, "quality_label": "poor"}
  │
  │ Agent reasons: "SQI is 0.31 < 0.5 threshold.
  │                  Per behavior rules: still attempt analysis but mark confidence as low."
  │
  ▼ Step 3
[preprocess_ppg] → {"heart_rate_bpm": 142.7, "n_peaks": 71}
  │
  │ Agent reasons: "HR seems high — could be artifact due to poor SQI.
  │                  I'll flag this but note low confidence."
  │
  ▼ Step 4
[extract_hrv_features] → {"sdnn_ms": 12.3, "rmssd_ms": 8.1}
  │
  ▼ Step 5
[check_clinical_thresholds] → {"flags": ["poor_signal_quality (SQI=0.31)"], "severity": "warning"}
  │
  ▼ Step 6
[build_report] → report with confidence="low", notes="SQI below threshold..."
  │
  ▼
Output: report clearly marked with low confidence
```

## 4. Component Interaction Matrix

| Component | Depends On | Provides To |
|---|---|---|
| `run_agent.py` | `agent/core.py` | User (stdout + JSON file) |
| `watch_folder.py` | `agent/core.py` | File system (processed JSONs) |
| `agent/core.py` | `tools/*`, `tasks/*.yaml`, `config.yaml`, LLM | Entry points |
| `agent/memory.py` | (self-contained) | `agent/core.py` |
| `agent/prompts.py` | `tasks/*.yaml`, `config.yaml` | `agent/core.py` |
| `tools/signal_tools.py` | `vitalDSP`, `numpy`, `pandas` | Agent core (via tool calls) |
| `tools/sqi_tools.py` | `vital-sqi`, `numpy` | Agent core (via tool calls) |
| `tools/analysis_tools.py` | `neurokit2`, `scipy` | Agent core (via tool calls) |
| `tools/data_tools.py` | `pandas`, `pyedflib`, `pyarrow` | Agent core (via tool calls) |
| `config.yaml` | (static) | All components |
| `tasks/*.yaml` | (static) | `agent/core.py` prompt builder |

## 5. LLM Communication

### smolagents CodeAgent Mode

```
┌──────────────┐     Python code     ┌──────────────┐
│              │ ──────────────────▶  │              │
│   Ollama     │                     │  smolagents  │
│   (Qwen3)   │  ◀──────────────── │  CodeAgent   │
│              │     tool results    │              │
└──────────────┘                     └──────────────┘
       │                                    │
       │ HTTP POST /api/chat               │ executes code
       │ (via OllamaModel)                 │ in sandbox
       ▼                                    ▼
  LLM generates Python          Python calls tool functions
  code that calls tools          and returns results
```

### Raw Ollama Mode

```
┌──────────────┐    JSON tool_calls   ┌──────────────┐
│              │ ──────────────────▶   │              │
│   Ollama     │                      │ OllamaAgent  │
│   (Qwen3)   │  ◀──────────────── │              │
│              │    tool results      │              │
└──────────────┘                      └──────────────┘
       │                                     │
       │ HTTP POST /api/chat                │ dispatches to
       │ with tools[] schema                │ self._tools dict
       ▼                                     ▼
  LLM returns tool_calls         Agent executes named function
  in Ollama format               and feeds result back as
                                 {"role": "tool"} message
```

## 6. File System Layout (Target State)

```
vital_agent/
├── agent/
│   ├── __init__.py
│   ├── core.py              # Agent loop, LLM client, tool dispatch
│   ├── memory.py            # Session state and result history
│   └── prompts.py           # System prompt templates
├── tools/
│   ├── __init__.py
│   ├── signal_tools.py      # vitalDSP wrappers (6 tools)
│   ├── sqi_tools.py         # vital-sqi wrappers (2 tools)
│   ├── analysis_tools.py    # neurokit2 / scipy wrappers
│   ├── data_tools.py        # file I/O, EDF, batch scan
│   └── report_tools.py      # build_report
├── tasks/
│   ├── ppg_analysis.yaml
│   ├── ecg_analysis.yaml
│   └── fluid_response.yaml
├── data/
│   ├── raw/                 # Input signals
│   └── processed/           # Output reports (JSON)
├── tests/
│   ├── __init__.py
│   ├── test_tools.py        # Tool unit tests
│   ├── test_sqi_tools.py    # SQI tool tests
│   ├── test_agent.py        # Agent integration tests (mocked LLM)
│   └── conftest.py          # Shared fixtures (synthetic signals)
├── scripts/
│   ├── run_agent.py         # Interactive CLI
│   └── watch_folder.py      # Continuous folder watcher
├── config.yaml
├── pyproject.toml
├── requirements.txt
├── .gitignore
└── README.md
```
