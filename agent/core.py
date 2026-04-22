"""
agent/core.py

The agent core: builds the system prompt from a task plan YAML,
manages the tool-call loop with a local Ollama LLM, and returns
a structured result.

Two modes:
  1. smolagents CodeAgent  — LLM writes Python code to call tools (recommended)
  2. raw Ollama loop       — manual JSON tool-call parsing (fallback / more control)

Set USE_SMOLAGENTS = True in config or env to choose.
"""

from __future__ import annotations
import json
import os
import yaml
import requests
from pathlib import Path
from datetime import datetime
from typing import Any

# ---------------------------------------------------------------------------
# Config loader
# ---------------------------------------------------------------------------

def load_config(config_path: str = "config.yaml") -> dict:
    with open(config_path) as f:
        return yaml.safe_load(f)


def load_task_plan(task_name: str, tasks_dir: str = "tasks") -> dict:
    """Load a task plan YAML by name (e.g. 'ppg_analysis')."""
    path = Path(tasks_dir) / f"{task_name}.yaml"
    if not path.exists():
        raise FileNotFoundError(
            f"Task plan '{task_name}' not found at {path}. "
            f"Available plans: {[p.stem for p in Path(tasks_dir).glob('*.yaml')]}"
        )
    with open(path) as f:
        return yaml.safe_load(f)


# ---------------------------------------------------------------------------
# System prompt builder
# ---------------------------------------------------------------------------

def build_system_prompt(task_plan: dict, config: dict) -> str:
    """
    Inject the task plan into the system prompt so the LLM understands
    the workflow, available tools, and expected output schema.
    """
    plan_yaml = yaml.dump(task_plan, default_flow_style=False, allow_unicode=True)

    return f"""You are a clinical wearable data analysis agent.
You have access to a set of Python tools for signal processing and quality assessment.

## Your task plan
The following YAML describes the analysis workflow you should follow.
Read it carefully to understand the steps, their order, and the expected output schema.

```yaml
{plan_yaml}
```

## CRITICAL RULES — violations cause immediate failure

### Tools
- ALL tools are already available as global functions. NEVER write `import` or
  `from X import Y` for any tool. Calling `load_signal_file(...)` works immediately
  without any import. The tools available are:
  load_signal_file, preprocess_ppg, extract_hrv_features, estimate_spo2,
  extract_ppg_dc_layer, check_clinical_thresholds, compute_sqi, compute_sqi_windowed,
  build_report, extract_ppg_ac_features, compute_ptt, extract_respiratory_features,
  estimate_fluid_responsiveness.

### Signal loading
- Call load_signal_file() EXACTLY ONCE at the start. Assign its return value:
    signal, metadata = load_signal_file(signal_path="<the exact path>", column="<col>", fs=<fs>)
- After that, use the `signal` variable directly for all subsequent tool calls.
  NEVER call load_signal_file() again in later steps.
- Use the exact absolute file path given in the user prompt. NEVER invent or
  shorten a path (e.g. never use "data/ppg.csv" if the prompt says
  "/Users/.../data/raw/ppg_clean.csv").

### Code format (smolagents requirement)
- Every response that contains code MUST wrap it in <code> tags:
    <code>
    # your python here
    </code>
- End EVERY analysis with: final_answer(report)  — this terminates the run.
- NEVER output raw JSON as your response. NEVER explain steps in prose.
  Only write executable Python inside <code> tags.

### No plotting
- NEVER use matplotlib, plt, or any GUI library. They crash in this environment.
- NEVER call plt.show(), plt.figure(), or any matplotlib function.

### Behavior rules
1. Always check signal quality (SQI) before running heavy analysis.
2. If SQI < {config['thresholds']['sqi_min']}, still attempt analysis but set confidence="low".
3. If a tool call raises an error, check the argument types and retry once with
   corrected arguments. Do not re-load the signal.
4. produce a final structured JSON report matching the output_schema in the task plan.
5. Be concise — call tools, collect results, call final_answer(). No explanations.

## Worked example (follow this EXACT pattern — substitute real values from the prompt)
<code>
# IMPORTANT: replace THE_SIGNAL_PATH and THE_COLUMN with the actual values from the user prompt
signal, metadata = load_signal_file(signal_path=THE_SIGNAL_PATH, column=THE_COLUMN, fs=THE_FS)
sqi = compute_sqi(signal=signal, fs=THE_FS, signal_type=THE_SIGNAL_TYPE)
processed = preprocess_ppg(signal=signal, fs=THE_FS)
hrv = extract_hrv_features(signal=processed, fs=THE_FS)
flags = check_clinical_thresholds(heart_rate_bpm=hrv["heart_rate_bpm"], sqi_score=sqi["score"])
report = build_report(signal_path=THE_SIGNAL_PATH, fs=THE_FS, sqi=sqi, hrv=hrv,
                      heart_rate_bpm=hrv["heart_rate_bpm"], flags=flags["flags"],
                      confidence="high" if sqi["score"] >= 0.5 else "low")
final_answer(report)
</code>
Replace THE_SIGNAL_PATH with the exact path string from the prompt (e.g. '/Users/.../ppg_clean.csv').
Replace THE_COLUMN with "ppg" or "ecg". Replace THE_FS with the fs integer. Replace THE_SIGNAL_TYPE with "ppg" or "ecg".
Note: build_report() does NOT accept sqi_windows directly — pass it via extra={{"sqi_windows": sqi_windows}}.

## Today's datetime
{datetime.now().isoformat()}

## Thresholds (from config)
{yaml.dump(config.get('thresholds', {}), default_flow_style=True)}
"""


# ---------------------------------------------------------------------------
# Mode 1: smolagents CodeAgent (recommended)
# ---------------------------------------------------------------------------

def run_with_smolagents(
    prompt: str,
    task_name: str,
    config_path: str = "config.yaml",
) -> dict:
    """
    Run the agent using smolagents CodeAgent.

    The CodeAgent makes the LLM write actual Python code to call tools —
    this is more flexible than JSON tool-calling for data analysis tasks.
    """
    from smolagents import CodeAgent, OpenAIServerModel
    from tools.signal_tools import (
        load_signal_file, preprocess_ppg, extract_hrv_features,
        estimate_spo2, extract_ppg_dc_layer, check_clinical_thresholds,
        build_report,
    )
    from tools.sqi_tools import compute_sqi, compute_sqi_windowed
    from tools.hemodynamic_tools import (
        extract_ppg_ac_features, compute_ptt,
        extract_respiratory_features, estimate_fluid_responsiveness,
    )

    cfg = load_config(config_path)
    task_plan = load_task_plan(task_name)
    system_prompt = build_system_prompt(task_plan, cfg)

    llm_cfg = cfg["llm"]
    # smolagents >= 1.9: OllamaModel replaced by OpenAIServerModel
    # Ollama exposes an OpenAI-compatible endpoint at /v1
    model = OpenAIServerModel(
        model_id=llm_cfg["model"],
        api_base=llm_cfg["base_url"].rstrip("/") + "/v1",
        api_key="ollama",          # Ollama accepts any non-empty string
    )

    tools = [
        load_signal_file,
        preprocess_ppg,
        extract_hrv_features,
        estimate_spo2,
        extract_ppg_dc_layer,
        check_clinical_thresholds,
        compute_sqi,
        compute_sqi_windowed,
        build_report,
        extract_ppg_ac_features,
        compute_ptt,
        extract_respiratory_features,
        estimate_fluid_responsiveness,
    ]

    from smolagents.monitoring import LogLevel
    # smolagents runs generated Python in a restricted interpreter. If the LLM
    # attempts `import numpy` (etc.), execution can fail unless we allowlist it.
    # We still instruct the LLM to prefer tools over imports, but allowlisting
    # makes the agent robust to occasional import attempts.
    additional_imports = cfg.get("agent", {}).get(
        "additional_authorized_imports",
        ["numpy", "pandas", "scipy", "matplotlib", "matplotlib.pyplot"],
    )

    try:
        agent = CodeAgent(
            tools=tools,
            model=model,
            instructions=system_prompt,
            max_steps=cfg["agent"]["max_steps"],
            verbosity_level=LogLevel.INFO if cfg["agent"]["verbose"] else LogLevel.WARNING,
            additional_authorized_imports=additional_imports,
        )
    except TypeError:
        # Backward compatibility if smolagents version doesn't support this arg.
        agent = CodeAgent(
            tools=tools,
            model=model,
            instructions=system_prompt,
            max_steps=cfg["agent"]["max_steps"],
            verbosity_level=LogLevel.INFO if cfg["agent"]["verbose"] else LogLevel.WARNING,
        )

    result = agent.run(prompt)
    return result


# ---------------------------------------------------------------------------
# Mode 2: Raw Ollama loop (full control, no framework dependency)
# ---------------------------------------------------------------------------

class OllamaAgent:
    """
    Minimal agent loop using Ollama's /api/chat endpoint directly.
    Uses Ollama's native tool-calling format (compatible with Qwen3, Llama3).

    Workflow:
      1. Build messages = [system] + [user prompt]
      2. Send to Ollama → get tool_calls or final text
      3. Execute tool calls, append results as tool messages
      4. Loop until no more tool calls (agent is done)
    """

    def __init__(self, config_path: str = "config.yaml"):
        self.cfg = load_config(config_path)
        llm = self.cfg["llm"]
        self.model = llm["model"]
        self.base_url = llm["base_url"].rstrip("/")
        self.max_steps = self.cfg["agent"]["max_steps"]
        self.verbose = self.cfg["agent"]["verbose"]
        self._tools = self._load_tools()

    def _load_tools(self) -> dict:
        """Return a dict of {tool_name: callable}."""
        from tools.signal_tools import (
            load_signal_file, preprocess_ppg, extract_hrv_features,
            estimate_spo2, extract_ppg_dc_layer, check_clinical_thresholds,
            build_report,
        )
        from tools.sqi_tools import compute_sqi, compute_sqi_windowed
        from tools.hemodynamic_tools import (
            extract_ppg_ac_features, compute_ptt,
            extract_respiratory_features, estimate_fluid_responsiveness,
        )

        return {
            "load_signal_file": load_signal_file,
            "preprocess_ppg": preprocess_ppg,
            "extract_hrv_features": extract_hrv_features,
            "estimate_spo2": estimate_spo2,
            "extract_ppg_dc_layer": extract_ppg_dc_layer,
            "check_clinical_thresholds": check_clinical_thresholds,
            "compute_sqi": compute_sqi,
            "compute_sqi_windowed": compute_sqi_windowed,
            "build_report": build_report,
            "extract_ppg_ac_features": extract_ppg_ac_features,
            "compute_ptt": compute_ptt,
            "extract_respiratory_features": extract_respiratory_features,
            "estimate_fluid_responsiveness": estimate_fluid_responsiveness,
        }

    def _tool_schemas(self) -> list[dict]:
        """Generate Ollama-compatible tool schemas from function docstrings."""
        # In production: auto-generate from type hints + docstrings
        # Here: minimal manual schemas for clarity
        return [
            {
                "type": "function",
                "function": {
                    "name": "load_signal_file",
                    "description": "Load a physiological signal from CSV or Parquet.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "file_path": {"type": "string"},
                            "column": {"type": "string", "default": "ppg"},
                            "fs": {"type": "integer", "default": 100},
                        },
                        "required": ["file_path"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "compute_sqi",
                    "description": "Compute signal quality index (0–1) for PPG or ECG.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "signal": {"type": "array", "items": {"type": "number"}},
                            "fs": {"type": "integer", "default": 100},
                            "signal_type": {"type": "string", "default": "ppg"},
                        },
                        "required": ["signal"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "preprocess_ppg",
                    "description": "Filter, normalize and detect peaks in PPG/ECG signal.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "signal": {"type": "array", "items": {"type": "number"}},
                            "fs": {"type": "integer", "default": 100},
                            "signal_type": {"type": "string", "default": "ppg"},
                        },
                        "required": ["signal"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "extract_hrv_features",
                    "description": "Extract time and frequency domain HRV features.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "rr_intervals_ms": {"type": "array", "items": {"type": "number"}},
                            "fs": {"type": "integer", "default": 100},
                        },
                        "required": ["rr_intervals_ms"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "check_clinical_thresholds",
                    "description": "Flag HR, SpO2, or SQI values outside clinical thresholds.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "heart_rate_bpm": {"type": "number"},
                            "spo2_pct": {"type": "number"},
                            "sqi_score": {"type": "number"},
                        },
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "estimate_spo2",
                    "description": "Estimate SpO2 from red and infrared PPG channels using ratio-of-ratios.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "red_signal": {"type": "array", "items": {"type": "number"}},
                            "ir_signal":  {"type": "array", "items": {"type": "number"}},
                            "fs":         {"type": "integer", "default": 100},
                        },
                        "required": ["red_signal", "ir_signal"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "extract_ppg_dc_layer",
                    "description": "Extract the DC (low-frequency baseline) component of a PPG signal for hemodynamic monitoring.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "signal": {"type": "array", "items": {"type": "number"}},
                            "fs":     {"type": "integer", "default": 100},
                        },
                        "required": ["signal"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "compute_sqi_windowed",
                    "description": "Compute SQI over sliding windows of a long signal. Returns per-window scores and good_windows list.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "signal":      {"type": "array", "items": {"type": "number"}},
                            "fs":          {"type": "integer", "default": 100},
                            "window_sec":  {"type": "integer", "default": 30},
                            "step_sec":    {"type": "integer", "default": 10},
                            "signal_type": {"type": "string", "default": "ppg"},
                        },
                        "required": ["signal"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "build_report",
                    "description": "Compile all analysis results into a structured JSON report. Call as the final step.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "patient_id":      {"type": "string"},
                            "signal_path":     {"type": "string"},
                            "fs":              {"type": "integer"},
                            "sqi":             {"type": "object"},
                            "hrv":             {"type": "object"},
                            "spo2_pct":        {"type": "number"},
                            "heart_rate_bpm":  {"type": "number"},
                            "flags":           {"type": "array", "items": {"type": "string"}},
                            "confidence":      {"type": "string"},
                            "notes":           {"type": "string"},
                            "extra":           {"type": "object"},
                        },
                    },
                },
            },
        ]

    def _call_ollama(self, messages: list[dict]) -> dict:
        """Call Ollama with exponential backoff retry (1s, 2s, 4s)."""
        import time
        last_error = None
        for attempt in range(3):
            try:
                resp = requests.post(
                    f"{self.base_url}/api/chat",
                    json={
                        "model": self.model,
                        "messages": messages,
                        "tools": self._tool_schemas(),
                        "stream": False,
                        "options": {
                            "temperature": self.cfg["llm"]["temperature"],
                            "num_predict": self.cfg["llm"]["max_tokens"],
                        },
                    },
                    timeout=120,
                )
                resp.raise_for_status()
                return resp.json()
            except Exception as e:
                last_error = e
                wait = 2 ** attempt  # 1s, 2s, 4s
                if self.verbose:
                    print(f"  [Ollama] attempt {attempt + 1} failed: {e}. "
                          f"Retrying in {wait}s...")
                time.sleep(wait)
        raise RuntimeError(
            f"Ollama unreachable after 3 attempts. Last error: {last_error}"
        )

    def _execute_tool(self, name: str, args: dict) -> Any:
        if name not in self._tools:
            return {"error": f"Unknown tool: {name}"}
        try:
            return self._tools[name](**args)
        except Exception as e:
            return {"error": str(e), "tool": name, "args": args}

    def run(self, prompt: str, task_name: str) -> dict:
        """Run the agent loop for a given prompt and task plan."""
        cfg = self.cfg
        task_plan = load_task_plan(task_name)
        system_prompt = build_system_prompt(task_plan, cfg)

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt},
        ]

        for step in range(self.max_steps):
            if self.verbose:
                print(f"\n[Agent step {step + 1}/{self.max_steps}]")

            response = self._call_ollama(messages)
            msg = response.get("message", {})
            tool_calls = msg.get("tool_calls", [])

            # No more tool calls → agent is done
            if not tool_calls:
                final_text = msg.get("content", "")
                if self.verbose:
                    print(f"[Done] {final_text[:200]}")
                # Try to parse JSON from the final response
                try:
                    return json.loads(final_text)
                except Exception:
                    return {"result": final_text, "raw": True}

            # Execute each tool call and feed results back
            messages.append({"role": "assistant", "content": None, "tool_calls": tool_calls})

            for tc in tool_calls:
                fn = tc.get("function", {})
                name = fn.get("name", "")
                args = fn.get("arguments", {})
                if isinstance(args, str):
                    args = json.loads(args)

                if self.verbose:
                    print(f"  → tool: {name}({list(args.keys())})")

                result = self._execute_tool(name, args)

                if self.verbose and "error" not in result:
                    # Print a short preview of result
                    preview = json.dumps(result)[:150]
                    print(f"  ← {preview}...")

                messages.append({
                    "role": "tool",
                    "content": json.dumps(result),
                    "name": name,
                })

        return {"error": f"Agent reached max_steps ({self.max_steps}) without finishing."}
