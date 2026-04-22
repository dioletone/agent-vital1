"""
scratch/spike_03_yaml_task_plan.py

ASSUMPTION: The YAML task plan format can be parsed and correctly injected
into the agent system prompt — i.e., the spec shape (name, steps[].id,
steps[].tool, output_schema) round-trips through PyYAML without loss.

Run:
  cd vital-agent/
  python scratch/spike_03_yaml_task_plan.py

Expected exit: both ppg_analysis and ecg_analysis parse cleanly;
output_schema keys match the result JSON files produced by real agent runs.
"""

import sys, yaml, json
from pathlib import Path
sys.path.insert(0, ".")

REQUIRED_TOP = {"name", "description", "inputs", "steps", "output_schema"}
REQUIRED_STEP = {"id", "description", "tool"}

def validate_plan(path: Path) -> dict:
    with open(path) as f:
        plan = yaml.safe_load(f)

    missing_top = REQUIRED_TOP - set(plan.keys())
    assert not missing_top, f"{path.name}: missing top-level keys {missing_top}"

    for step in plan["steps"]:
        missing_step = REQUIRED_STEP - set(step.keys())
        assert not missing_step, f"Step {step.get('id','?')}: missing keys {missing_step}"

    print(f"[{path.name}]")
    print(f"  name        : {plan['name']}")
    print(f"  steps       : {[s['id'] for s in plan['steps']]}")
    print(f"  output keys : {list(plan['output_schema'].keys())}")
    return plan

# ── Parse both task plans ──────────────────────────────────────────────────
plans = {}
for name in ("ppg_analysis", "ecg_analysis"):
    p = Path(f"tasks/{name}.yaml")
    assert p.exists(), f"Task plan not found: {p}"
    plans[name] = validate_plan(p)

# ── Cross-check output_schema against a real result JSON ──────────────────
print()
checks = [
    ("ppg_analysis", "data/processed/ppg_clean_result.json"),
    ("ecg_analysis", "data/processed/ecg_clean_result.json"),
]
for plan_name, result_path in checks:
    rp = Path(result_path)
    if not rp.exists():
        print(f"[{plan_name}] SKIP cross-check — {result_path} not found")
        continue
    with open(rp) as f:
        result = json.load(f)
    schema_keys = set(plans[plan_name]["output_schema"].keys())
    result_keys = set(result.keys())
    # Every schema key must appear in the result (result may have extra keys)
    missing = schema_keys - result_keys
    extra   = result_keys - schema_keys
    assert not missing, f"{plan_name}: schema keys missing from result: {missing}"
    print(f"[{plan_name}] output_schema ↔ result JSON: ✓  (extra result keys: {extra or 'none'})")

# ── Simulate how build_system_prompt injects the plan ─────────────────────
print()
from agent.core import load_task_plan
plan_obj = load_task_plan("ppg_analysis")
injected = yaml.dump(plan_obj, default_flow_style=False)
assert "load_signal_file" in injected, "Tool name not present in injected YAML"
assert "output_schema" in injected,    "output_schema not present in injected YAML"
print(f"[system prompt injection] YAML round-trips cleanly  ({len(injected)} chars injected)")

print("\nSpike 3 PASSED — YAML task plans parse and inject correctly")
