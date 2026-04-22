# Agent Core Specification

## 1. Overview

The agent core is the brain of vital-agent. It:
- Loads configuration and task plans
- Builds the system prompt
- Manages the LLM interaction loop
- Dispatches tool calls
- Tracks memory across steps
- Returns structured results

**Files involved:**
- `agent/core.py` — agent loop, LLM client, tool dispatch (exists)
- `agent/memory.py` — session state and result history (to implement)
- `agent/prompts.py` — system prompt templates (to implement)

## 2. `agent/core.py` — Current State

### Functions

```python
load_config(config_path: str = "config.yaml") -> dict
```
Loads global config. Used by both modes.

```python
load_task_plan(task_name: str, tasks_dir: str = "tasks") -> dict
```
Loads a task YAML by name. Raises FileNotFoundError with available plans listed.

```python
build_system_prompt(task_plan: dict, config: dict) -> str
```
Injects task plan YAML + thresholds + behavior rules into system prompt. This function should eventually be moved to `agent/prompts.py`.

```python
run_with_smolagents(prompt: str, task_name: str, config_path: str = "config.yaml") -> dict
```
Creates a CodeAgent, registers tools, runs the loop. Returns result.

### Classes

```python
class OllamaAgent:
    __init__(config_path)
    _load_tools() -> dict[str, callable]
    _tool_schemas() -> list[dict]           # INCOMPLETE: only 5 of 8
    _call_ollama(messages) -> dict
    _execute_tool(name, args) -> Any
    run(prompt, task_name) -> dict
```

### Issues to Fix

1. `_tool_schemas()` missing 3 schemas (GAP-008)
2. No memory integration (GAP-003)
3. `build_system_prompt` should be extracted to `prompts.py` (GAP-004)
4. No retry logic on `_call_ollama()` HTTP request
5. No structured logging (uses print)
6. `build_report` tool not registered (GAP-001)

## 3. `agent/memory.py` — Specification

### Purpose

Track what the agent has done within a session so it can:
- Reference earlier results ("the SQI I computed earlier was 0.82")
- Avoid redundant computation
- Build context for the LLM across steps
- Provide session summaries for the final report

### Data Model

```python
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

@dataclass
class StepResult:
    """One completed tool call and its result."""
    step_index: int
    tool_name: str
    args: dict
    result: dict
    timestamp: str              # ISO 8601
    success: bool
    error_message: Optional[str] = None
    duration_ms: Optional[int] = None
```

### Class Interface

```python
class AgentMemory:
    """
    Session memory for the agent loop.
    Tracks tool call history and provides context for prompt injection.
    """

    def __init__(self, window: int = 10):
        """
        Args:
            window: Max number of past steps to retain.
                    Older steps are dropped (FIFO) to keep context manageable.
        """
        self.window = window
        self.steps: list[StepResult] = []
        self.session_id: str = ""
        self.session_start: str = ""

    def add_step(
        self,
        tool_name: str,
        args: dict,
        result: dict,
        success: bool = True,
        error_message: str = None,
        duration_ms: int = None,
    ) -> StepResult:
        """Record a completed tool call. Returns the StepResult."""

    def get_recent(self, n: int = None) -> list[StepResult]:
        """Get the N most recent steps (default: all within window)."""

    def get_by_tool(self, tool_name: str) -> list[StepResult]:
        """Get all steps that used a specific tool."""

    def get_last_result(self, tool_name: str) -> Optional[dict]:
        """Get the result dict of the most recent call to a tool. None if never called."""

    def has_run(self, tool_name: str) -> bool:
        """Whether a specific tool has been called in this session."""

    def summarize_for_prompt(self) -> str:
        """
        Generate a concise text summary of the session so far,
        suitable for injection into the system prompt.

        Example output:
            "Session so far (3 steps):
             1. load_signal_file → 3000 samples, 30.0s, fs=100
             2. compute_sqi → SQI=0.82 (good)
             3. preprocess_ppg → 35 peaks, HR=72.3 bpm"
        """

    def clear(self):
        """Reset memory for a new session."""

    def to_dict(self) -> dict:
        """Serialize memory to dict (for JSON export)."""

    def save(self, path: str):
        """Persist memory to JSON file."""

    @classmethod
    def load(cls, path: str) -> "AgentMemory":
        """Load memory from JSON file."""
```

### Integration with Agent Loop

**smolagents mode:**
```python
def run_with_smolagents(prompt, task_name, config_path="config.yaml"):
    cfg = load_config(config_path)
    memory = AgentMemory(window=cfg["agent"]["memory_window"])

    # ... build agent ...

    # smolagents CodeAgent doesn't natively support memory injection,
    # so we inject memory summary into the system prompt before each step
    # OR wrap tool calls to auto-record in memory

    result = agent.run(prompt)
    return {"result": result, "memory": memory.to_dict()}
```

**Raw Ollama mode:**
```python
def run(self, prompt, task_name):
    memory = AgentMemory(window=self.cfg["agent"]["memory_window"])

    for step in range(self.max_steps):
        # ... get LLM response ...

        for tc in tool_calls:
            start = time.time()
            result = self._execute_tool(name, args)
            duration = int((time.time() - start) * 1000)

            memory.add_step(
                tool_name=name,
                args=args,
                result=result,
                success="error" not in result,
                duration_ms=duration,
            )

    return {"result": final, "memory": memory.to_dict()}
```

## 4. `agent/prompts.py` — Specification

### Purpose

Centralize system prompt construction. Different task types and interaction modes need different prompts.

### Functions

```python
def build_system_prompt(
    task_plan: dict,
    config: dict,
    memory: Optional[AgentMemory] = None,
) -> str:
    """
    Build the main system prompt from task plan, config, and optional memory.
    This replaces the current build_system_prompt() in core.py.
    """

def build_comparison_prompt(
    file_a: str,
    file_b: str,
    task_plan: dict,
    config: dict,
) -> str:
    """
    Build a prompt for comparing two signal recordings.
    Used when user says "Compare patient_01 and patient_02".
    """

def build_batch_prompt(
    file_list: list[str],
    task_plan: dict,
    config: dict,
) -> str:
    """
    Build a prompt for batch analysis of multiple files.
    Instructs agent to analyze each file and produce a summary table.
    """

def build_followup_prompt(
    previous_result: dict,
    question: str,
) -> str:
    """
    Build a prompt for follow-up questions on a previous analysis.
    Injects the previous result as context.
    """
```

### Prompt Template Structure

```
ROLE DEFINITION
  "You are a clinical wearable data analysis agent..."

TASK PLAN (from YAML)
  Steps, tools, dependencies, conditions, output schema

BEHAVIOR RULES
  1. SQI first
  2. Graceful degradation
  3. Structured output
  4. Error handling
  5. Conciseness

THRESHOLDS (from config)
  HR, SpO2, SQI ranges

MEMORY CONTEXT (if available)
  Summary of prior steps in this session

DATETIME
  Current ISO timestamp
```

## 5. Configuration Reference

All agent core settings come from `config.yaml`:

```yaml
llm:
  provider: ollama
  model: qwen3:8b
  base_url: http://localhost:11434
  temperature: 0.1            # Low for deterministic tool calling
  max_tokens: 4096            # Max response length

agent:
  max_steps: 15               # Safety limit on tool calls per task
  verbose: true               # Print reasoning trace to stdout
  memory_window: 10           # Max steps to keep in memory
```

### Configuration Decisions

| Setting | Value | Why |
|---|---|---|
| `temperature: 0.1` | Very low | Tool-calling must be deterministic and reproducible. Higher values cause unpredictable tool arguments. |
| `max_steps: 15` | Moderate | PPG analysis needs ~7 steps. Fluid response needs ~8. Buffer for retries. |
| `memory_window: 10` | Matches max_steps | Keep all steps from a typical analysis in context. |
| `max_tokens: 4096` | Standard | Enough for code generation + reasoning. Increase if agent truncates. |

## 6. Error Handling Strategy

### Tool Execution Errors

```python
def _execute_tool(self, name, args):
    if name not in self._tools:
        return {"error": f"Unknown tool: {name}"}
    try:
        return self._tools[name](**args)
    except Exception as e:
        return {"error": str(e), "tool": name, "args": args}
```

The error dict is fed back to the LLM, which decides:
- Retry with different args
- Skip this step and continue
- Abort the task

### LLM Communication Errors

Currently: `requests.post()` with 120s timeout, raises on HTTP error.

Should add:
- Retry with exponential backoff (3 attempts)
- Graceful handling of Ollama being down
- Timeout configuration from config.yaml

### Max Steps Reached

Currently returns `{"error": "Agent reached max_steps (15) without finishing."}`.

Should also include partial results from memory so the user can see what was completed before the limit.
