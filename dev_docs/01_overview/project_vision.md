# Project Vision: vital-agent

## 1. What Is vital-agent?

vital-agent is an **agentic system** — an LLM-powered autonomous analyzer for wearable physiological signals. It wraps your existing libraries (`vitalDSP`, `vital-sqi`) and supplementary tools (`neurokit2`, `scipy`) into a unified, intelligent system that can:

- Accept natural language requests ("Analyze this patient's PPG recording")
- Autonomously decide which analysis steps to run
- Validate signal quality before analysis
- Extract clinical features (HRV, SpO2, respiratory rate)
- Flag clinical concerns (bradycardia, hypoxemia, poor signal)
- Produce structured JSON reports
- Watch a folder and process new files automatically

## 2. Where Your Libraries Fit

```
┌──────────────────────────────────────────────────────┐
│                   vital-agent                         │
│                                                       │
│   ┌───────────────┐    ┌──────────────────────────┐  │
│   │  Agent Brain   │───▶│  Tool Layer              │  │
│   │  (LLM + loop)  │    │                          │  │
│   └───────────────┘    │  ┌──────────┐ ┌────────┐ │  │
│                         │  │ vitalDSP │ │vital-sqi│ │  │
│                         │  │          │ │         │ │  │
│                         │  │ • filter │ │ • SQI   │ │  │
│                         │  │ • peaks  │ │ • window│ │  │
│                         │  │ • HRV    │ │ • score │ │  │
│                         │  │ • SpO2   │ │         │ │  │
│                         │  └──────────┘ └────────┘ │  │
│                         │                          │  │
│                         │  ┌──────────┐ ┌────────┐ │  │
│                         │  │neurokit2 │ │data I/O │ │  │
│                         │  │ • ECG    │ │ • CSV   │ │  │
│                         │  │ • resp   │ │ • EDF   │ │  │
│                         │  │ • bio    │ │ • batch │ │  │
│                         │  └──────────┘ └────────┘ │  │
│                         └──────────────────────────┘  │
└──────────────────────────────────────────────────────┘
```

| Library | Role in vital-agent |
|---|---|
| **vitalDSP** | Core signal processing — bandpass filtering, peak detection, HRV extraction, SpO2 estimation, DC/AC layer decomposition. This is the computational backbone. |
| **vital-sqi** | Quality gate — assesses signal quality before analysis. If SQI is low, the agent still runs but marks results with low confidence. Critical for clinical reliability. |
| **neurokit2** | Supplementary — ECG processing (R-peak detection, arrhythmia), respiratory analysis, and biosignal features that vitalDSP doesn't cover. |
| **scipy/numpy** | Foundation — numerical operations underlying all signal processing. |

## 3. Target Use Cases

### 3.1 Clinical Wearable Monitoring
- Continuous PPG/ECG from wearable devices (smartwatches, pulse oximeters)
- Automated quality check + feature extraction
- Alert when HR, SpO2, or HRV fall outside clinical thresholds

### 3.2 ICU Hemodynamic Monitoring
- PPG DC layer analysis for fluid responsiveness
- Cross-validation with ECG (pulse transit time)
- Respiratory rate estimation from PPG modulation

### 3.3 Research Batch Processing
- Folder watcher processes hundreds of recordings automatically
- Consistent analysis pipeline across all subjects
- Structured JSON output for downstream statistical analysis

### 3.4 Interactive Exploration
- Researcher asks: "Compare HRV between recording A and recording B"
- Agent loads both, analyzes, and reports differences
- Natural language interface for non-programmer clinicians

## 4. Design Principles

1. **Libraries do the math, agent does the thinking** — vitalDSP and vital-sqi handle computation; the LLM handles workflow orchestration, error handling, and reporting.

2. **Quality-first** — Never analyze without checking SQI first. Every report carries a confidence score.

3. **Structured output** — Every analysis produces a JSON report matching a defined schema. No ambiguous free-text results.

4. **Graceful degradation** — If a tool fails or data is missing, the agent continues with what it can do and clearly reports what was skipped and why.

5. **Configurable workflows** — YAML task plans define analysis steps. Change the workflow without touching code.

6. **Local-first** — Runs entirely locally via Ollama. No API keys, no cloud dependency, no patient data leaving the machine.

## 5. End Goal

A system where you can:

```bash
# Interactive: ask anything about a signal file
python scripts/run_agent.py --prompt "Analyze data/raw/patient_01_ppg.csv, focus on HRV"

# Batch: drop files in a folder, get reports automatically
python scripts/watch_folder.py --task ppg_analysis

# Advanced: hemodynamic monitoring with PPG + ECG
python scripts/run_agent.py --prompt "Assess fluid responsiveness from data/raw/icu_patient.csv" \
    --task fluid_response_monitoring

# Future: API for integration with dashboards
uvicorn vital_agent.api:app --port 8000
```

And the agent handles all the complexity — which tools to call, in what order, how to handle errors, and how to format the report.
