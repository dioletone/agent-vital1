"""
scratch/spike_02_smolagents_tool.py

ASSUMPTION: smolagents CodeAgent can call our @tool-decorated functions
without an LLM — a mock model that returns a fixed code snippet is enough
to prove tool injection, sandboxed execution, and result capture all work.

Run:
  cd vital-agent/
  python scratch/spike_02_smolagents_tool.py

Expected exit: agent executes one step, calls compute_sqi, returns SQI result.
"""

import sys, numpy as np
sys.path.insert(0, ".")

from smolagents import CodeAgent, tool
from tools.sqi_tools import compute_sqi, compute_sqi_windowed

# ── Mock LLM: returns a hardcoded code block on the first call, then stops ─
class MockModel:
    """Minimal smolagents-compatible model that injects one fixed code step."""
    model_id = "mock"

    def generate(self, messages, stop_sequences=None, **kwargs):
        # smolagents CodeAgent calls model.generate(); return a ChatMessage.
        from smolagents.models import ChatMessage
        if not getattr(self, "_called", False):
            self._called = True
            content = (
                "<code>\n"
                "import numpy as np\n"
                "t = np.linspace(0, 30, 3000)\n"
                "sig = (0.6 * np.sin(2 * np.pi * (70/60) * t)).tolist()\n"
                "score, details = compute_sqi(sig, fs=100, signal_type='ppg')\n"
                "final_answer({'sqi_score': score, 'quality': details['quality_label']})\n"
                "</code>"
            )
        else:
            content = "<code>\nfinal_answer('done')\n</code>"
        return ChatMessage(role="assistant", content=content)


# ── Run the agent with the mock model ─────────────────────────────────────
agent = CodeAgent(
    tools=[compute_sqi, compute_sqi_windowed],
    model=MockModel(),
    max_steps=3,
    verbosity_level=1,
    additional_authorized_imports=["numpy"],
)

result = agent.run("Compute SQI for a synthetic PPG signal")

print(f"\nAgent result: {result}")
assert isinstance(result, dict), f"Expected dict, got {type(result)}"
assert "sqi_score" in result, "Missing sqi_score in result"
assert 0.0 <= result["sqi_score"] <= 1.0, f"SQI out of range: {result['sqi_score']}"

print(f"\nSpike 2 PASSED — smolagents CodeAgent called @tool function via mocked LLM")
print(f"  sqi_score={result['sqi_score']}  quality={result['quality']}")
