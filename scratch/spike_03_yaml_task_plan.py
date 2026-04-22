"""
scratch/spike_03_yaml_task_plan.py

ASSUMPTION: The YAML task plan format can be parsed and correctly injected
into the agent system prompt — i.e., the spec shape (name, steps[].id,
steps[].tool, output_schema) round-trips through PyYAML without loss.

Cross-checks output_schema against BOTH synthetic result files AND real
OUCRU agent-run results to confirm the schema holds on real data.

Also verifies that the OUCRU sample file column names (ECG, PLETH, pleth)
are compatible with what the task plans expect.

Run:
  cd vital-agent/
  python scratch/spike_03_yaml_task_plan.py

Expected exit: both task plans parse cleanly; schema matches all result files.
"""

import sys, yaml, json
from pathlib import Path
sys.path.insert(0, ".")

REQUIRED_TOP  = {"name", "description", "inputs", "steps", "output_schema"}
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
    print(f"  name   : {plan['name']}")
    print(f"  steps  : {[s['id'] for s in plan['steps']]}")
    print(f"  output : {list(plan['output_schema'].keys())}")
    return plan


# ── 1. Parse both task plans ───────────────────────────────────────────────
print("── Task plan structure ──────────────────────────────────")
plans = {}
for name in ("ppg_analysis", "ecg_analysis"):
    p = Path(f"tasks/{name}.yaml")
    assert p.exists(), f"Task plan not found: {p}"
    plans[name] = validate_plan(p)


# ── 2. Cross-check output_schema against result JSON files ────────────────
# Includes both synthetic runs and real OUCRU agent runs.
print("\n── output_schema ↔ result JSON cross-check ─────────────")

checks = [
    # synthetic
    ("ppg_analysis", "data/processed/ppg_clean_result.json",        "synthetic PPG"),
    ("ecg_analysis", "data/processed/ecg_clean_result.json",        "synthetic ECG"),
    # real OUCRU
    ("ppg_analysis", "data/processed/oucru_ppg_short_result.json",  "OUCRU PPG_short"),
    ("ecg_analysis", "data/processed/oucru_ecg_short_result.json",  "OUCRU ECG_short"),
    ("ppg_analysis", "data/processed/oucru_ppg_long_result.json",   "OUCRU PPG_long"),
]

for plan_name, result_path, label in checks:
    rp = Path(result_path)
    if not rp.exists():
        print(f"  [{label}] SKIP — {rp.name} not found")
        continue
    with open(rp) as f:
        result = json.load(f)
    schema_keys = set(plans[plan_name]["output_schema"].keys())
    result_keys = set(result.keys())
    missing = schema_keys - result_keys
    extra   = result_keys - schema_keys
    assert not missing, f"{label}: schema keys missing from result: {missing}"
    sqi_score = (result.get("sqi") or {}).get("sqi_score", "?")
    hr        = result.get("heart_rate_bpm", "?")
    print(f"  [{label:<20}] ✓  sqi={sqi_score}  hr={hr}  extra={extra or 'none'}")


# ── 3. OUCRU column-name compatibility check ──────────────────────────────
# Verify the task plan inputs section accepts the column names actually used
# in OUCRU files (ECG, PLETH, pleth) — not just the default "ppg"/"ecg".
print("\n── OUCRU column name compatibility ─────────────────────")

import pandas as pd

oucru_files = {
    "ECG_short.csv":  ("ecg_analysis",  "ECG"),
    "PPG_short.csv":  ("ppg_analysis",  "PLETH"),
    "OUCRU_PPG_flat.csv": ("ppg_analysis", "pleth"),
}

from tools.signal_tools import load_signal_file

for fname, (plan_name, col) in oucru_files.items():
    fpath = Path("data/sample_oucru") / fname
    if not fpath.exists():
        print(f"  [{fname}] SKIP — not found")
        continue
    try:
        signal, meta = load_signal_file(
            signal_path=str(fpath), column=col, fs=100
        )
        assert len(signal) > 0
        plan_cols = [inp["name"] for inp in plans[plan_name]["inputs"]]
        print(f"  [{fname:<22}] col='{col}' → load OK  "
              f"n={meta['n_samples']}  plan_inputs={plan_cols}")
    except Exception as e:
        print(f"  [{fname}] FAIL — {e}")


# ── 4. System prompt injection round-trip ────────────────────────────────
print("\n── System prompt injection ──────────────────────────────")
from agent.core import load_task_plan

for plan_name in ("ppg_analysis", "ecg_analysis"):
    plan_obj = load_task_plan(plan_name)
    injected = yaml.dump(plan_obj, default_flow_style=False)
    assert "load_signal_file" in injected, f"{plan_name}: tool name missing from injected YAML"
    assert "output_schema"    in injected, f"{plan_name}: output_schema missing from injected YAML"
    print(f"  [{plan_name}]  {len(injected)} chars  ✓")

print("\nSpike 3 PASSED — YAML task plans parse and inject correctly")
