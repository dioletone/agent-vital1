"""
scratch/spike_02_smolagents_tool.py

ASSUMPTION: smolagents CodeAgent can call our @tool-decorated functions
without an LLM — a mock model that returns a fixed code snippet is enough
to prove tool injection, sandboxed execution, and result capture all work.

Uses real OUCRU sample data (PPG_short.csv) so the full data-loading path
is exercised inside the sandboxed agent, not just synthetic arrays.

Run:
  cd vital-agent/
  python scratch/spike_02_smolagents_tool.py

Expected exit: agent loads OUCRU PPG_short.csv, computes SQI + windowed SQI,
returns a result dict — all via mocked LLM, no Ollama required.
"""

import sys
from pathlib import Path
sys.path.insert(0, ".")

from smolagents import CodeAgent
from tools.signal_tools import load_signal_file
from tools.sqi_tools import compute_sqi, compute_sqi_windowed

OUCRU_PPG = str(Path("data/sample_oucru/PPG_short.csv").resolve())

# ── Mock LLM ───────────────────────────────────────────────────────────────
class MockModel:
    """
    Minimal smolagents-compatible model.
    Returns one fixed code block that loads a real OUCRU file and computes SQI,
    then terminates. Proves tool injection + sandboxed execution without Ollama.
    """
    model_id = "mock"

    def generate(self, messages, stop_sequences=None, **kwargs):
        from smolagents.models import ChatMessage
        if not getattr(self, "_called", False):
            self._called = True
            content = (
                "<code>\n"
                f"signal, metadata = load_signal_file(\n"
                f"    signal_path='{OUCRU_PPG}',\n"
                f"    column='PLETH',\n"
                f"    fs=100,\n"
                f")\n"
                "sqi_score, sqi_details = compute_sqi(\n"
                "    signal=signal, fs=100, signal_type='ppg'\n"
                ")\n"
                "sqi_windows = compute_sqi_windowed(\n"
                "    signal=signal, fs=100, window_sec=30,\n"
                "    step_sec=10, signal_type='ppg'\n"
                ")\n"
                "final_answer({\n"
                "    'signal_path': metadata['signal_path'],\n"
                "    'n_samples':   metadata['n_samples'],\n"
                "    'duration_sec': metadata['duration_sec'],\n"
                "    'sqi_score':   sqi_score,\n"
                "    'quality':     sqi_details['quality_label'],\n"
                "    'total_windows': sqi_windows['total_windows'],\n"
                "    'mean_sqi':    sqi_windows['mean_sqi'],\n"
                "})\n"
                "</code>"
            )
        else:
            content = "<code>\nfinal_answer('done')\n</code>"
        return ChatMessage(role="assistant", content=content)


# ── Run agent ──────────────────────────────────────────────────────────────
agent = CodeAgent(
    tools=[load_signal_file, compute_sqi, compute_sqi_windowed],
    model=MockModel(),
    max_steps=3,
    verbosity_level=1,
    additional_authorized_imports=["numpy", "pandas", "pathlib"],
)

result = agent.run(
    f"Load {OUCRU_PPG}, compute SQI on PLETH column at 100 Hz"
)

print(f"\nAgent result: {result}")

assert isinstance(result, dict),                   "Result must be a dict"
assert "sqi_score" in result,                      "Missing sqi_score"
assert 0.0 <= result["sqi_score"] <= 1.0,          f"SQI out of range: {result['sqi_score']}"
assert result["n_samples"] > 0,                    "n_samples must be > 0"
assert result["total_windows"] >= 3,               "Expected >= 3 SQI windows for 130s signal"

print(f"\nSpike 2 PASSED — smolagents CodeAgent loaded real OUCRU data via mocked LLM")
print(f"  file        : {Path(result['signal_path']).name}")
print(f"  n_samples   : {result['n_samples']}  duration={result['duration_sec']}s")
print(f"  SQI         : {result['sqi_score']}  quality={result['quality']}")
print(f"  SQI windows : {result['total_windows']} windows  mean={result['mean_sqi']}")
