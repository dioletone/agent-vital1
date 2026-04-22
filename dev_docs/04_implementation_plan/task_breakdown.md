# Task Breakdown

> Granular task list with exact file paths, what to implement, and acceptance criteria.
> Tasks are ordered within each phase by dependency.

---

## Phase 1: Foundation & PPG Workflow

### Task 1.1 — Add `__init__.py` Files

**Files to create:**
- `agent/__init__.py`
- `tools/__init__.py`
- `tests/__init__.py`

**What to do:**
- Each file should be minimal — just enough to make Python treat the directory as a package
- `agent/__init__.py`: export `run_with_smolagents`, `OllamaAgent`, `load_config`
- `tools/__init__.py`: export all tool functions for easy importing
- `tests/__init__.py`: empty

**Acceptance:**
- `from agent.core import run_with_smolagents` works without `sys.path.insert`
- `from tools.signal_tools import preprocess_ppg` works without `sys.path.insert`

---

### Task 1.2 — Add `.gitignore`

**File to create:** `.gitignore`

**Contents should include:**
```
__pycache__/
*.pyc
*.pyo
.env
.venv/
data/raw/*
data/processed/*
data/.processed_files.json
!data/raw/.gitkeep
!data/processed/.gitkeep
*.egg-info/
dist/
build/
.pytest_cache/
.mypy_cache/
*.log
.idea/
.vscode/
```

---

### Task 1.3 — Create `pyproject.toml`

**File to create:** `pyproject.toml`

**What to include:**
- `[project]` section: name, version, description, dependencies (from requirements.txt)
- `[project.optional-dependencies]`: vitalDSP, vital-sqi as optional/local deps
- `[project.scripts]`: entry points for CLI
- `[tool.pytest.ini_options]`: test configuration

**Acceptance:**
- `pip install -e .` installs the package in development mode
- `pip install -e ".[signal]"` installs with vitalDSP/vital-sqi

---

### Task 1.4 — Fix requirements.txt

**File to edit:** `requirements.txt`

**What to do:**
- Add clear instructions for vitalDSP and vital-sqi installation
- Consider using `pip install -e .` workflow instead of raw `requirements.txt`

---

### Task 1.5 — Implement `build_report` Tool

**File to create:** `tools/report_tools.py`

**Interface:**
```python
@tool
def build_report(
    signal_path: str,
    fs: int,
    sqi_result: Optional[dict] = None,
    preprocess_result: Optional[dict] = None,
    hrv_result: Optional[dict] = None,
    spo2_result: Optional[dict] = None,
    threshold_result: Optional[dict] = None,
    patient_id: Optional[str] = None,
    notes: str = "",
) -> dict:
    """
    Compile analysis results into a structured report matching
    the output_schema defined in the task plan.
    """
```

**Return schema (must match ppg_analysis.yaml output_schema):**
```json
{
    "patient_id": "str | null",
    "timestamp": "ISO 8601",
    "signal_path": "str",
    "fs": 100,
    "sqi": {"score": 0.82, "quality": "good"},
    "hrv": {"mean_rr_ms": 857, "sdnn_ms": 45, "rmssd_ms": 32, ...},
    "spo2_pct": 98.0,
    "heart_rate_bpm": 72.3,
    "flags": [],
    "confidence": "high",
    "notes": ""
}
```

**Logic:**
- Accept results from each previous step (all optional — agent may skip steps)
- Derive `confidence` from SQI: good SQI + no flags = "high", low SQI or some flags = "medium", poor SQI or critical flags = "low"
- Add `timestamp` as current ISO 8601
- Merge `flags` from threshold_result and SQI-based flags
- If a step result is None, fill with null/empty defaults

**Acceptance:**
- Returns a valid dict matching output_schema
- Handles partial results (e.g., no SpO2, no SQI)
- Confidence derivation is correct

---

### Task 1.6 — Add Missing Raw-Mode Tool Schemas

**File to edit:** `agent/core.py` (method `_tool_schemas` in class `OllamaAgent`)

**What to do:**
Add schemas for:
1. `estimate_spo2` — args: `red_signal` (array), `ir_signal` (array), `fs` (int)
2. `extract_ppg_dc_layer` — args: `signal` (array), `fs` (int)
3. `compute_sqi_windowed` — args: `signal` (array), `fs` (int), `window_sec` (int), `step_sec` (int), `signal_type` (str)

**Consider:** Auto-generating schemas from function signatures + docstrings using `inspect` module, to avoid manual schema maintenance going forward.

**Acceptance:**
- `OllamaAgent._tool_schemas()` returns 8 schemas
- All schema parameter types match the actual function signatures

---

### Task 1.7 — Add Missing Tool Tests

**File to create:** `tests/test_sqi_tools.py`
**File to edit:** `tests/test_tools.py`

**Tests to add:**

```python
# test_sqi_tools.py
def test_compute_sqi():
    """Test with clean synthetic PPG → expect SQI > 0.5"""

def test_compute_sqi_noisy():
    """Test with very noisy signal → expect SQI < 0.5"""

def test_compute_sqi_windowed():
    """Test with 60s signal, 10s windows → expect multiple windows"""

# test_tools.py (add to existing)
def test_estimate_spo2():
    """Test with synthetic red + IR channels → expect SpO2 in 90-100 range"""
```

**Acceptance:**
- All new tests pass with synthetic data
- Tests don't require real patient data or Ollama running

---

### Task 1.8 — Register `build_report` in Agent Core

**File to edit:** `agent/core.py`

**What to do:**
- Import `build_report` from `tools.report_tools`
- Add to `tools` list in `run_with_smolagents()`
- Add to `self._tools` dict in `OllamaAgent._load_tools()`
- Add schema to `_tool_schemas()`

---

### Task 1.9 — Fix `ppg_analysis.yaml` Tool References

**File to edit:** `tasks/ppg_analysis.yaml`

**What to do:**
- Step `generate_report` references `build_report` — this is now valid after Task 1.5
- Verify all other step tool references match actual function names
- No changes needed if `build_report` is implemented as specified

---

### Task 1.10 — Update README

**File to edit:** `README.md`

**What to do:**
- Mark which files are implemented vs. planned
- Add installation instructions for vitalDSP/vital-sqi
- Add link to dev_docs/
- Update project structure to reflect reality

---

## Phase 2: Expand Capabilities

### Task 2.1 — Implement `agent/memory.py`

**File to create:** `agent/memory.py`

**Classes:**

```python
@dataclass
class StepResult:
    step_index: int
    tool_name: str
    args: dict
    result: dict
    timestamp: str
    success: bool

class AgentMemory:
    def __init__(self, window: int = 10): ...
    def add_step(self, tool_name: str, args: dict, result: dict, success: bool = True): ...
    def get_recent(self, n: int = None) -> list[StepResult]: ...
    def get_by_tool(self, tool_name: str) -> list[StepResult]: ...
    def get_last_result(self, tool_name: str) -> Optional[dict]: ...
    def has_run(self, tool_name: str) -> bool: ...
    def summarize_for_prompt(self) -> str: ...
    def clear(self): ...
    def to_dict(self) -> dict: ...
    def save(self, path: str): ...
    def load(self, path: str): ...
```

**Key behaviors:**
- `window` limits how many past steps are kept (from config `memory_window: 10`)
- `summarize_for_prompt()` returns a concise text summary suitable for injection into the system prompt
- `save()`/`load()` enable persistence between sessions (optional)

---

### Task 2.2 — Integrate Memory into Agent Loop

**File to edit:** `agent/core.py`

**What to do:**
- Create `AgentMemory` instance at start of `run_with_smolagents()` and `OllamaAgent.run()`
- After each tool execution, call `memory.add_step()`
- Inject `memory.summarize_for_prompt()` into system prompt (if memory has content)
- Return memory summary as part of final result

---

### Task 2.3 — Implement `agent/prompts.py`

**File to create:** `agent/prompts.py`

**Functions:**
- `build_system_prompt(task_plan, config, memory=None)` — extracted from core.py
- `build_comparison_prompt(file_a, file_b, task_plan, config)` — for comparing two recordings
- `build_batch_prompt(file_list, task_plan, config)` — for batch analysis
- `build_followup_prompt(previous_result, question)` — for follow-up questions

---

### Task 2.4 — Implement `tools/analysis_tools.py`

**File to create:** `tools/analysis_tools.py`

**Tools to implement:**

```python
@tool
def process_ecg(signal: list, fs: int = 500) -> dict:
    """Process ECG signal using neurokit2: detect R-peaks, compute intervals, basic morphology."""
    # Uses neurokit2.ecg_process()

@tool
def detect_arrhythmia_flags(rr_intervals_ms: list) -> dict:
    """Screen RR interval series for arrhythmia indicators."""
    # Checks for: irregular rhythm, premature beats, pauses, AF patterns

@tool
def extract_respiratory_rate(signal: list, fs: int = 100, method: str = "ppg") -> dict:
    """Extract respiratory rate from PPG modulation or ECG RSA."""
    # Uses neurokit2.rsp_rrv() or custom PPG amplitude modulation analysis
```

---

### Task 2.5 — Implement `extract_ppg_ac_features`

**File to add to:** `tools/signal_tools.py` (or new `tools/hemodynamic_tools.py`)

```python
@tool
def extract_ppg_ac_features(signal: list, peaks_indices: list, fs: int = 100) -> dict:
    """
    Extract AC component features from PPG.
    Returns: pulse_amplitude_variation, perfusion_index, mean_pulse_amplitude
    """
```

---

### Task 2.6 — Implement `compute_ptt`

**File:** `tools/analysis_tools.py`

```python
@tool
def compute_ptt(ecg_r_peaks: list, ppg_peaks: list, fs_ecg: int = 500, fs_ppg: int = 100) -> dict:
    """
    Compute Pulse Transit Time from ECG R-peak to PPG systolic peak.
    PTT inversely correlates with blood pressure.
    """
```

---

### Task 2.7 — Implement `extract_respiratory_features`

**File:** `tools/analysis_tools.py`

```python
@tool
def extract_respiratory_features(signal: list, fs: int = 100, signal_type: str = "ppg") -> dict:
    """
    Detect respiratory rate from PPG amplitude and frequency modulation.
    Returns: respiratory_rate_bpm, respiratory_sinus_arrhythmia, modulation_depth
    """
```

---

### Task 2.8 — Implement `estimate_fluid_responsiveness`

**File:** `tools/signal_tools.py` or `tools/hemodynamic_tools.py`

```python
@tool
def estimate_fluid_responsiveness(
    pulse_amplitudes: list,
    respiratory_rate_bpm: float,
    fs: int = 100,
) -> dict:
    """
    Estimate fluid responsiveness using PPG-derived pulse pressure variation proxy.
    Score > 0.13 suggests fluid responsiveness in mechanically ventilated patients.
    """
```

---

### Task 2.9 — Create `tasks/ecg_analysis.yaml`

**File to create:** `tasks/ecg_analysis.yaml`

**Steps:**
1. `load_signal` — load ECG from file
2. `check_sqi` — SQI on ECG signal
3. `process_ecg` — R-peak detection, intervals
4. `extract_hrv` — HRV from RR intervals
5. `detect_arrhythmia` — screen for arrhythmia flags
6. `check_thresholds` — clinical threshold check
7. `generate_report` — build final report

---

### Task 2.10 — Fix `tasks/fluid_response.yaml`

**File to edit:** `tasks/fluid_response.yaml`

**What to do:**
- Update tool references to match implemented function names from Tasks 2.5-2.8
- Verify step dependencies are correct
- Update output_schema if tool return values differ from original plan

---

### Tasks 2.11-2.13 — Registration, Integration Test, Tool Tests

See Phase 2 section in [roadmap.md](roadmap.md) for details.

---

## Phase 3: Polish & Production

### Task 3.1 — EDF Loader

**File to create:** `tools/data_tools.py`

```python
@tool
def load_edf_file(file_path: str, channels: str = "all", fs_resample: Optional[int] = None) -> dict:
    """Load signals from EDF/EDF+ files (hospital monitor exports)."""
    # Uses pyedflib
```

### Task 3.2 — Batch Scanner

**Add to:** `tools/data_tools.py`

```python
@tool
def scan_data_directory(directory: str, extensions: str = ".csv,.parquet,.edf") -> dict:
    """Scan a directory for signal files and return metadata."""
```

### Tasks 3.3-3.8

See Phase 3 section in [roadmap.md](roadmap.md) for details.
