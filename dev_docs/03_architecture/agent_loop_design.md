# Agent Loop Design

## 1. The Fundamental Loop

Every AI agent follows the same abstract loop, regardless of framework:

```
                    ┌─────────────────────┐
                    │    USER PROMPT       │
                    │ "Analyze patient.csv"│
                    └──────────┬──────────┘
                               │
                               ▼
              ┌────────────────────────────────┐
              │        SYSTEM PROMPT           │
              │  role + task plan + thresholds  │
              └────────────────┬───────────────┘
                               │
                    ┌──────────▼──────────┐
             ┌────▶│       REASON        │◀────┐
             │     │  LLM reads context   │     │
             │     │  and decides next     │     │
             │     │  action               │     │
             │     └──────────┬──────────┘     │
             │                │                 │
             │     ┌──────────▼──────────┐     │
             │     │     TOOL CALL?       │     │
             │     └──────┬────────┬─────┘     │
             │            │        │            │
             │         Yes│        │No          │
             │            │        │            │
             │     ┌──────▼────┐   │            │
             │     │  EXECUTE  │   │            │
             │     │   TOOL    │   │            │
             │     └──────┬────┘   │            │
             │            │        │            │
             │     ┌──────▼────┐   │            │
             │     │  OBSERVE  │   │            │
             │     │  result   │───┘            │
             │     └──────┬────┘                │
             │            │                     │
             │            └─────────────────────┘
             │                  (loop)
             │
             │     ┌─────────────────────┐
             └────▶│    FINAL ANSWER     │
                   │  structured JSON     │
                   │  report              │
                   └─────────────────────┘
```

## 2. smolagents CodeAgent — How It Works Internally

### What Makes CodeAgent Different

Most agent frameworks use **JSON tool-calling**: the LLM outputs `{"tool": "compute_sqi", "args": {"signal": [...]}}` and the framework dispatches it. This works but is limiting for data analysis because:

- You can't easily pass intermediate results between tools
- Conditional logic is awkward
- You can't do simple math inline

`smolagents` `CodeAgent` takes a different approach: **the LLM writes Python code**.

### Execution Flow

```
Step 1 — LLM generates code:

    data = load_signal_file("data/raw/patient_01.csv", column="ppg", fs=100)
    sqi_result = compute_sqi(data["signal"], fs=data["fs"])

    if sqi_result["sqi_score"] < 0.5:
        confidence = "low"
    else:
        confidence = "high"

    pp = preprocess_ppg(data["signal"], fs=data["fs"])

Step 2 — smolagents executes in sandbox:

    - Each tool call is intercepted and run
    - Variables are preserved between steps
    - Results are captured and formatted

Step 3 — Results fed back to LLM:

    LLM sees the output of each tool call and decides what to do next
    (or produces the final answer)
```

### Key Configuration

```python
agent = CodeAgent(
    tools=tools,              # list of @tool-decorated functions
    model=model,              # OllamaModel pointing to Qwen3
    system_prompt=system_prompt,  # from build_system_prompt()
    max_steps=15,             # safety limit
    verbose=True,             # print reasoning trace
)
result = agent.run(prompt)
```

### Why This Fits Wearable Signal Analysis

| Feature | Benefit for Signal Analysis |
|---|---|
| Code-based tool calls | Natural: `hrv = extract_hrv_features(pp["rr_intervals_ms"])` |
| Variable persistence | Pass results between steps without re-serializing |
| Inline conditionals | `if sqi < 0.5: confidence = "low"` |
| Inline math | `mean_hr = 60000 / mean_rr_ms` |
| Error handling | LLM can wrap tool calls in try/except and adapt |

## 3. Raw Ollama Mode — How It Works

### When to Use Raw Mode

- When you need **full control** over the message format
- When debugging tool-call schemas
- When `smolagents` has compatibility issues with a specific model
- When you want to **log every message** in the conversation

### Execution Flow

```
┌─────────┐      POST /api/chat       ┌─────────┐
│ Ollama  │◀─────────────────────────│  Agent  │
│ Agent   │  messages + tools schema  │  Core   │
│         │                           │         │
│         │─────────────────────────▶│         │
│         │  response with            │         │
│         │  tool_calls[] or text     │         │
└─────────┘                           └─────────┘
```

### Message Format

```json
// 1. Initial request
[
  {"role": "system", "content": "You are a clinical wearable data analysis agent..."},
  {"role": "user", "content": "Analyze data/raw/patient_01.csv"}
]

// 2. LLM responds with tool call
{
  "message": {
    "role": "assistant",
    "tool_calls": [{
      "function": {
        "name": "load_signal_file",
        "arguments": {"file_path": "data/raw/patient_01.csv"}
      }
    }]
  }
}

// 3. Agent executes and feeds back
[
  ...previous messages...,
  {"role": "assistant", "content": null, "tool_calls": [...]},
  {"role": "tool", "name": "load_signal_file", "content": "{\"signal\": [...], ...}"}
]

// 4. Loop continues until LLM responds with text (no tool_calls)
```

### Current Limitations (to fix)

1. Only 5 of 8 tool schemas declared — LLM cannot call `estimate_spo2`, `extract_ppg_dc_layer`, `compute_sqi_windowed`
2. Schemas are manually written — should auto-generate from function signatures
3. No retry logic — if Ollama request fails, agent crashes
4. No streaming — waits for full response (120s timeout)

## 4. Memory Design (to be implemented)

### Purpose

The agent needs to remember:
- What it already computed in this session (avoid re-computing)
- Results from previous analyses (for comparison)
- Failed steps (so it doesn't retry the same failure)

### Proposed Interface

```python
class AgentMemory:
    def __init__(self, window: int = 10):
        self.window = window
        self.steps: list[StepResult] = []
        self.session_vars: dict = {}

    def add_step(self, tool_name: str, args: dict, result: dict): ...
    def get_recent(self, n: int = None) -> list[StepResult]: ...
    def get_by_tool(self, tool_name: str) -> list[StepResult]: ...
    def summarize(self) -> str: ...  # for injecting into prompt
```

### Integration Points

- `agent/core.py` creates memory at session start
- Each tool call result is stored in memory
- `build_system_prompt()` injects memory summary for context
- Memory is cleared between sessions (or optionally persisted to disk)

## 5. Prompt Engineering Strategy

### System Prompt Components

```
┌─────────────────────────────────────────┐
│           SYSTEM PROMPT                  │
│                                          │
│  1. Role definition                      │
│     "You are a clinical wearable         │
│      data analysis agent..."             │
│                                          │
│  2. Task plan (from YAML)               │
│     Steps, tools, dependencies,          │
│     conditions, output schema            │
│                                          │
│  3. Behavior rules                       │
│     SQI-first, graceful degradation,     │
│     structured output, conciseness       │
│                                          │
│  4. Thresholds (from config)            │
│     HR min/max, SpO2 min, SQI min       │
│                                          │
│  5. Memory summary (if available)       │
│     "Previous analyses in this session:  │
│      patient_01: HR=72, SQI=0.85..."    │
│                                          │
│  6. Current datetime                     │
│     For timestamping reports             │
└─────────────────────────────────────────┘
```

### Key Prompt Design Decisions

1. **Task plan as YAML, not prose** — The LLM reads structured YAML better than paragraph descriptions. Each step has `id`, `tool`, `depends_on`, `on_fail`, `condition`.

2. **Behavior rules are explicit** — "Always check SQI first", "If SQI < 0.5, mark confidence low". These prevent the LLM from improvising dangerous shortcuts.

3. **Output schema is enforced** — The task YAML defines `output_schema` and the system prompt tells the LLM to match it. The `build_report` tool will validate compliance.

4. **Low temperature (0.1)** — For deterministic, reproducible tool calling. Higher creativity is counterproductive for clinical analysis.
