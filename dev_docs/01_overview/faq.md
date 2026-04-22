# Frequently Asked Questions

> Foundational questions about how the agent works, how data flows through it,
> and how to customize its behavior.

---

## Q1: How does the LLM read the task plan and get data?

### The Task Plan Injection

The LLM does **not** read YAML files directly. Your Python code loads the YAML and **injects it as plain text into the system prompt** — a big string that gets sent to the LLM before every interaction.

The sequence is:

```
1. Your code calls load_task_plan("ppg_analysis")
       ↓
2. Reads tasks/ppg_analysis.yaml into a Python dict
       ↓
3. build_system_prompt() converts the dict back to YAML text
   and wraps it inside a prompt string:

       "You are a clinical wearable data analysis agent.
        ## Your task plan
        ```yaml
        name: ppg_analysis
        steps:
          - id: load_signal
            tool: load_signal_file
          - id: check_sqi
            tool: compute_sqi
        ...
        ```
        ## Your behavior rules
        1. Always check SQI first...
        "
       ↓
4. This prompt string is sent to the LLM as the "system" message
       ↓
5. The LLM reads it and understands:
   "I have a workflow with these steps and these tools available"
```

The relevant code in `agent/core.py`:

```python
def build_system_prompt(task_plan: dict, config: dict) -> str:
    plan_yaml = yaml.dump(task_plan, default_flow_style=False)
    return f"""You are a clinical wearable data analysis agent.
    ...
    ```yaml
    {plan_yaml}
    ```
    ...
    """
```

### How Data Gets Into the Agent

The LLM never touches files or databases directly. Data enters through **tools**:

```
File on disk
    │
    │  Python code executes load_signal_file("patient_01.csv")
    ▼
pandas reads the CSV → numpy array → converted to list → returned as JSON dict
    │
    │  {"signal": [0.1, 0.3, ...], "fs": 100, "n_samples": 3000}
    ▼
LLM sees the JSON dict as text in the conversation
    │
    │  "OK, I have 3000 samples at 100 Hz. I'll check SQI next."
    ▼
LLM decides to call compute_sqi(signal=[0.1, 0.3, ...], fs=100)
```

The LLM only ever sees **JSON text representations** of data. It never handles raw binary, numpy arrays, or file handles.

### Three Ways Data/Prompts Reach the Agent

#### Mode A: Interactive CLI (manual prompt)

You type a prompt, the agent runs once and exits.

```bash
python scripts/run_agent.py --prompt "Analyze data/raw/patient_01_ppg.csv"
```

- **Who provides the data path?** You, in the prompt text.
- **How does the agent get the actual data?** It calls `load_signal_file()` with the path you mentioned.
- **When does it stop?** After producing one report.

#### Mode B: Folder Watcher (automatic, continuous)

The watcher script polls a directory and auto-triggers the agent for each new file.

```bash
python scripts/watch_folder.py --watch_dir data/raw/ --interval 5
```

- **Who provides the data?** Anyone/anything that drops a file into `data/raw/`.
- **How does the agent get triggered?** The watcher detects the new file, constructs a prompt automatically:

  ```python
  prompt = (
      f"Analyze the physiological signal in '{file_path}'. "
      f"Load it, assess signal quality, extract all available features, "
      f"check clinical thresholds, and produce a structured report."
  )
  ```

- **When does it stop?** Never — it keeps watching until you press Ctrl+C.

#### Mode C: API Server (future — not yet implemented)

An external system (dashboard, hospital system, mobile app) sends an HTTP request:

```
POST /analyze
{
    "file_path": "data/raw/patient_01.csv",
    "task": "ppg_analysis"
}
```

The API handler constructs a prompt and triggers the agent, then returns the report as JSON.

### Data Flow Summary

```
                    ┌─────────────────────────────────────────┐
                    │          DATA SOURCES                     │
                    │                                          │
                    │  CLI prompt    Folder watcher   [API]    │
                    │  (manual)      (automatic)     (future)  │
                    └──────────┬──────────┬──────────┬────────┘
                               │          │          │
                               ▼          ▼          ▼
                    ┌─────────────────────────────────────────┐
                    │          AGENT CORE                       │
                    │                                          │
                    │  System prompt = task plan + rules        │
                    │  User prompt   = "Analyze this file"     │
                    │                                          │
                    │  LLM reasons → calls tools → observes    │
                    └──────────────────────┬──────────────────┘
                                           │
                               tool calls  │  tool results
                                           ▼
                    ┌─────────────────────────────────────────┐
                    │          TOOL LAYER                       │
                    │                                          │
                    │  load_signal_file() ← reads actual file  │
                    │  compute_sqi()      ← calls vital-sqi   │
                    │  preprocess_ppg()   ← calls vitalDSP     │
                    │  extract_hrv()      ← calls vitalDSP     │
                    │  ...                                     │
                    └──────────────────────┬──────────────────┘
                                           │
                                           ▼
                    ┌─────────────────────────────────────────┐
                    │          OUTPUT                           │
                    │                                          │
                    │  Structured JSON report                   │
                    │  → saved to data/processed/              │
                    │  → or returned via API                   │
                    └─────────────────────────────────────────┘
```

---

## Q2: Can I build this fully locally without calling external LLM APIs?

### Short Answer: Yes. That is exactly the current design.

vital-agent uses **Ollama** — a local LLM server that runs on your machine. No API keys, no cloud services, no data leaving your computer.

### How It Works

```
┌──────────────────────────────────────────────────────────┐
│                    YOUR MACHINE                           │
│                                                           │
│   ┌──────────────┐   HTTP (localhost)  ┌───────────────┐ │
│   │ vital-agent   │ ─────────────────▶ │   Ollama      │ │
│   │ (Python)      │                    │   (local)     │ │
│   │               │ ◀───────────────── │               │ │
│   │ • agent loop  │   LLM responses    │ • Qwen3-8B   │ │
│   │ • tools       │                    │ • loaded in   │ │
│   │ • task plans  │                    │   RAM / GPU   │ │
│   └──────────────┘                     └───────────────┘ │
│                                                           │
│   Everything stays on this machine.                       │
│   No internet connection needed after model download.     │
└──────────────────────────────────────────────────────────┘
```

### Communication Path

Your Python code sends HTTP requests to `localhost:11434` (Ollama's default port). The relevant code:

```python
# agent/core.py — OllamaAgent._call_ollama()
resp = requests.post(
    f"{self.base_url}/api/chat",      # http://localhost:11434/api/chat
    json={
        "model": self.model,           # "qwen3:8b"
        "messages": messages,
        "tools": self._tool_schemas(),
        "stream": False,
    },
    timeout=120,
)
```

This is a local HTTP call — same as talking to a database on your machine. No data goes to the internet.

### Open Models You Can Use

All of these are free, open-weight models that run locally via Ollama:

| Model | Command | Size | Tool-Calling | Best For |
|---|---|---|---|---|
| **Qwen3-8B** | `ollama pull qwen3:8b` | ~5 GB | Good | Default choice, good balance |
| **Qwen3-14B** | `ollama pull qwen3:14b` | ~9 GB | Better | Better reasoning, needs more RAM |
| **Qwen3-32B** | `ollama pull qwen3:32b` | ~19 GB | Best Qwen | Best quality, needs 24+ GB VRAM |
| Llama 3.1-8B | `ollama pull llama3.1:8b` | ~5 GB | Good | Meta's model, strong general |
| Mistral 7B | `ollama pull mistral:7b` | ~4 GB | Good | Fastest, lightest |
| DeepSeek-R1-8B | `ollama pull deepseek-r1:8b` | ~5 GB | Decent | Strong reasoning |
| Gemma 2-9B | `ollama pull gemma2:9b` | ~5 GB | Decent | Google's open model |
| Phi-3-mini | `ollama pull phi3:mini` | ~2 GB | Basic | Runs on very low-end hardware |

### Switching Models

Change one line in `config.yaml` — no code changes needed:

```yaml
llm:
  model: qwen3:14b   # change this to any model you've pulled
```

### Hardware Requirements

| Setup | Model Size | RAM Needed | Performance |
|---|---|---|---|
| CPU only, no GPU | 8B | 8 GB RAM | 30-120s per agent step |
| NVIDIA GPU (6 GB VRAM) | 8B | 8 GB RAM + 6 GB VRAM | 2-10s per step |
| NVIDIA GPU (12 GB VRAM) | 14B | 16 GB RAM + 12 GB VRAM | 5-15s per step |
| NVIDIA GPU (24 GB VRAM) | 32B | 32 GB RAM + 24 GB VRAM | 10-20s per step |

CPU-only is completely fine for development and small batch jobs. GPU matters for real-time monitoring or large batch processing.

### Can I Also Use Cloud APIs If I Want To?

Yes. The `config.yaml` has a `provider` field:

```yaml
llm:
  provider: ollama           # "ollama" | "openai" | "anthropic"
```

If you later want to use GPT-4 or Claude for better quality, you'd:
1. Change `provider` to `"openai"` or `"anthropic"`
2. Add an API key
3. Minor code changes to `agent/core.py` to support the new provider

But this is entirely optional. The local Ollama setup is the primary and recommended approach.

---

## Q3: Which LLM is the core engine? How do I "train" the agent?

### The LLM as the Core Engine

The LLM (currently Qwen3-8B) is the **decision-making engine**. It doesn't do any signal processing itself — it decides **which tools to call and in what order** based on:

1. The system prompt (role, rules, task plan)
2. The user's request
3. The results of previous tool calls

Think of it this way:

```
LLM = the doctor who reads the chart and decides what tests to order
Tools = the lab equipment that runs the actual tests
Task Plan = the clinical protocol the doctor follows
```

The doctor doesn't run the blood test — they order it, read the result, and decide what to do next.

### You Don't "Train" the Agent — You Configure It

This is the most important concept. There are **6 levels** of customization, ordered from easiest to hardest. You almost never need to go past level 4.

### Level 1: Edit Task Plan YAML (easiest, most common)

**What it does:** Changes what workflow the agent follows.

**When to use:** You want to add a step, change the order, add a condition.

**Example:** Adding a respiratory rate step to PPG analysis:

```yaml
# tasks/ppg_analysis.yaml — just add a new step
steps:
  # ... existing steps ...
  - id: respiratory_rate
    description: >
      Extract respiratory rate from PPG amplitude modulation.
      Skip if signal is shorter than 30 seconds.
    tool: extract_respiratory_features
    depends_on: [preprocess]
    condition: "signal duration >= 30 seconds"
```

No code changes. No retraining. The LLM reads the updated YAML in the next run.

### Level 2: Edit Behavior Rules in the System Prompt

**What it does:** Changes how the agent makes decisions.

**When to use:** The agent is doing the right steps but making bad judgments.

**Example:** You notice the agent is reporting results without warning when SQI is borderline. Add a rule:

```python
# In the system prompt:
"7. If SQI is between 0.4 and 0.6, add a note: 'Signal quality is borderline. 
    Results should be verified with a longer recording or better sensor placement.'"
```

### Level 3: Add New Tools

**What it does:** Gives the agent new capabilities.

**When to use:** You need the agent to do something it currently can't.

**Example:** You want the agent to plot signals:

```python
@tool
def plot_signal(signal: list, fs: int = 100, title: str = "Signal") -> dict:
    """
    Create a plot of the signal and save as PNG.
    Returns the path to the saved image.
    """
    import matplotlib.pyplot as plt
    # ... create plot ...
    return {"plot_path": "/path/to/plot.png", "title": title}
```

Register it in `agent/core.py`, and the LLM can now decide to plot signals when appropriate. No retraining — the LLM reads the tool's docstring and understands when to use it.

### Level 4: Switch to a Better Model

**What it does:** Improves reasoning quality across the board.

**When to use:** The agent makes logical mistakes, misunderstands complex instructions, or produces poorly structured output.

```yaml
# config.yaml
llm:
  model: qwen3:32b    # upgraded from qwen3:8b
```

Larger models reason better, follow instructions more precisely, and produce better structured output. Same tools, same prompts — just smarter execution.

### Level 5: Add Few-Shot Examples to the System Prompt

**What it does:** Shows the LLM exactly what good behavior looks like.

**When to use:** The agent understands the task but produces output in the wrong format or makes consistent mistakes.

**Example:** Add to the system prompt:

```
## Example interaction

User: "Analyze data/raw/patient_01_ppg.csv"

Your correct approach:
1. Call load_signal_file("data/raw/patient_01_ppg.csv", column="ppg", fs=100)
2. Call compute_sqi(signal=<loaded signal>, fs=100)
3. Result: sqi_score=0.82, quality="good" → continue with high confidence
4. Call preprocess_ppg(signal=<loaded signal>, fs=100)
5. Call extract_hrv_features(rr_intervals_ms=<from preprocess>)
6. Call check_clinical_thresholds(heart_rate_bpm=72.3, sqi_score=0.82)
7. Call build_report(signal_path="data/raw/patient_01_ppg.csv", ...)

Your final report:
{
    "patient_id": null,
    "timestamp": "2026-04-16T10:00:00",
    "sqi": {"score": 0.82, "quality": "good"},
    "hrv": {"sdnn_ms": 45.2, "rmssd_ms": 32.1, ...},
    "heart_rate_bpm": 72.3,
    "flags": [],
    "confidence": "high"
}
```

This is extremely effective. The LLM learns the exact pattern you want by seeing a concrete example.

### Level 6: Fine-Tune the Model (advanced, rarely needed)

**What it does:** Modifies the actual model weights with your domain-specific training data.

**When to use:** Only if levels 1-5 are insufficient. This means:
- The model consistently fails at your domain despite good prompts
- You need the model to be smaller but still domain-expert
- You have hundreds of (input, expected_output) pairs to train on

**How it works:**
1. Collect training data: pairs of (prompt + tool calls + expected report)
2. Use a fine-tuning framework (e.g., Unsloth, Axolotl, LLaMA-Factory)
3. Fine-tune Qwen3-8B on your data (needs GPU, takes hours)
4. Deploy the fine-tuned model via Ollama

**Why you probably don't need this:**
- Prompt engineering (levels 1-5) solves 90%+ of issues
- Fine-tuning requires significant effort and can make the model worse at other things
- Every time you update the base model (Qwen3 → Qwen4), you'd need to re-fine-tune

### Customization Decision Flowchart

```
Agent doing something wrong?
    │
    ├── Wrong workflow / missing step?
    │   └── Edit task plan YAML (Level 1)
    │
    ├── Right steps but bad judgment?
    │   └── Edit behavior rules in prompt (Level 2)
    │
    ├── Needs a capability it doesn't have?
    │   └── Add a new tool (Level 3)
    │
    ├── Generally poor reasoning?
    │   └── Try a bigger model (Level 4)
    │
    ├── Correct reasoning but wrong output format?
    │   └── Add few-shot examples (Level 5)
    │
    └── All above tried, still not good enough?
        └── Fine-tune the model (Level 6) — last resort
```

### What "Training" Really Means for This Project

In practice, "training the agent" for vital-agent means:

1. **Writing good tool docstrings** — The LLM reads these to understand capabilities
2. **Writing clear task plans** — The LLM follows these as workflow guides
3. **Writing precise behavior rules** — The LLM obeys these as constraints
4. **Adding few-shot examples** — The LLM learns patterns from examples
5. **Iterating on prompts** — Run the agent, see where it fails, improve the prompt

This is an iterative process. You run the agent, observe its behavior (with `verbose: true`), identify mistakes, and refine the prompts/rules/examples. Each iteration makes the agent better — without touching model weights.

---

## Summary Table

| Question | Answer |
|---|---|
| Does the LLM read files directly? | No — your code loads YAML/data and injects as text into prompts |
| How does data reach the agent? | Via tools (load_signal_file), triggered by CLI, folder watcher, or API |
| Can the agent auto-process new data? | Yes — the folder watcher polls data/raw/ and triggers automatically |
| Can I run fully locally? | Yes — Ollama runs the LLM on your machine, no internet needed |
| What open models can I use? | Qwen3, Llama 3.1, Mistral, DeepSeek, Gemma — all via Ollama |
| Do I need API keys? | No — Ollama is free and local |
| How do I "train" the agent? | Edit prompts, tools, task plans, and behavior rules — not model weights |
| Do I need to fine-tune? | Almost certainly not — prompt engineering handles 90%+ of needs |
| What if the agent makes mistakes? | Improve system prompt, add few-shot examples, or try a bigger model |
