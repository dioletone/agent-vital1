# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

---

## Overview

`vital-agent` is a working prototype of the agentic signal analysis system. It uses a local Ollama LLM (Qwen3-8B) to orchestrate physiological signal processing via Python tool calls. **This directory is the active prototype; the full project (FastAPI + LangGraph + React) is planned separately under `backend/` and `frontend/`.**

---

## Setup & Commands

All commands must be run from `vital-agent/` (scripts use relative paths from config).

```bash
# Prerequisites
ollama pull qwen3:8b        # pull the model once
ollama serve                # must be running (macOS: auto-starts as service)

# Install dependencies (vitalDSP and vital-sqi must be installed from local source)
pip install -r requirements.txt
pip install -e /path/to/vitalDSP
pip install -e /path/to/vital-sqi

# Run agent interactively
python scripts/run_agent.py --prompt "Analyze data/raw/patient_01_ppg.csv" --task ppg_analysis
python scripts/run_agent.py --prompt "..." --task ppg_analysis --mode raw    # raw Ollama mode
python scripts/run_agent.py --prompt "..." --output data/processed/out.json  # save report

# Run batch folder watcher (triggers agent on new files in data/raw/)
python scripts/watch_folder.py
python scripts/watch_folder.py --task fluid_response_monitoring --interval 10

# Tests (no LLM or Ollama required)
pytest tests/test_tools.py -v
pytest tests/test_tools.py::test_compute_sqi -v
```

---

## Architecture

### Two Agent Modes

`agent/core.py` provides two modes, selected via `USE_SMOLAGENTS` in config or env:

1. **smolagents CodeAgent** (default) — LLM writes Python code snippets that call tools directly. More flexible; tools are passed as Python callables. Uses `smolagents.CodeAgent + OllamaModel`.

2. **Raw Ollama loop** (`OllamaAgent` class) — Calls `POST /api/chat` directly with manually defined JSON tool schemas. LLM returns `tool_calls` JSON; agent executes them and appends results as `role: tool` messages. More control, no framework dependency.

Both modes share `build_system_prompt()` which injects the loaded task plan YAML + clinical thresholds into the system prompt.

### Tools (10 functions across 2 files)

All tools accept simple Python types (list, str, int/float) and return JSON-serializable dicts. Never accept or return numpy arrays at the boundary — convert inside the tool.

| File | Tools |
|------|-------|
| `tools/signal_tools.py` | `load_signal_file`, `preprocess_ppg`, `extract_hrv_features`, `estimate_spo2`, `extract_ppg_dc_layer`, `check_clinical_thresholds` |
| `tools/sqi_tools.py` | `compute_sqi`, `compute_sqi_windowed` |

Tools return error dicts `{"error": "...", "tool": "..."}` on failure rather than raising — the agent handles failures and continues.

### Task Plans

`tasks/*.yaml` files define the analysis workflow: steps, dependencies, output schema. `load_task_plan(task_name)` loads `tasks/{task_name}.yaml`. The YAML is injected verbatim into the system prompt so the LLM knows what steps to run and in what order.

### Config

`config.yaml` controls LLM connection, agent behavior, data paths, signal defaults, and clinical thresholds. Key values: `agent.max_steps` (default 15) caps infinite loops; `thresholds.sqi_min` (0.5) gates quality checks.

---

## Key Design Rules

- **Always SQI-gate**: Check signal quality before heavy analysis. If SQI < `thresholds.sqi_min`, still run but set `confidence: "low"` in report — never abort silently.
- **Raw signal arrays never leave the tool layer**: The LLM only sees scalars and dicts, not waveform arrays.
- **Tool schemas for raw mode**: `OllamaAgent._tool_schemas()` contains manually written Ollama-format schemas. When adding a new tool to raw mode, add its schema there too.
- **smolagents `@tool` decorator**: Required for tools used in smolagents mode. The decorator reads the docstring to describe the tool to the LLM — keep docstrings accurate.
