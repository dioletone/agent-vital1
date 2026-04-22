# Testing Strategy

## 1. Testing Layers

vital-agent has four distinct testing layers, each catching different categories of bugs:

```
Layer 4:  End-to-end test (real Ollama)      ← manual / CI with GPU
Layer 3:  Agent integration test (mocked LLM) ← automated, no GPU needed
Layer 2:  Tool unit tests                     ← automated, fast
Layer 1:  Library validation                  ← confirms vitalDSP/vital-sqi work
```

| Layer | What It Tests | Requires Ollama? | Requires vitalDSP? | Speed |
|---|---|---|---|---|
| 1. Library validation | vitalDSP/vital-sqi installed correctly | No | Yes | Fast |
| 2. Tool unit tests | Each tool function in isolation | No | Yes | Fast |
| 3. Agent integration | Full agent loop with mocked LLM | No | Yes | Medium |
| 4. End-to-end | Real LLM + real tools + real data | Yes | Yes | Slow |

## 2. Layer 1: Library Validation

### Purpose
Confirm that vitalDSP and vital-sqi are installed and their APIs haven't changed.

### Location
`tests/test_libraries.py` (new)

### Tests

```python
def test_vitaldsp_import():
    """vitalDSP is installed and core modules are importable."""
    from vitaldsp.signal_processing import SignalProcessing
    from vitaldsp.peak_detection import PeakDetection
    from vitaldsp.hrv_analysis import HRVAnalysis
    from vitaldsp.spo2_analysis import SpO2Analysis

def test_vital_sqi_import():
    """vital-sqi is installed and core module is importable."""
    from vital_sqi.signal_quality.quality_assessment import SignalQualityAssessment

def test_vitaldsp_basic_filter():
    """vitalDSP bandpass filter produces correct output shape."""
    sig = np.random.randn(1000)
    sp = SignalProcessing(sig, fs=100)
    filtered = sp.bandpass_filter(lowcut=0.5, highcut=8.0)
    assert len(filtered) == len(sig)

def test_vital_sqi_basic_score():
    """vital-sqi produces an SQI score between 0 and 1."""
    sig = np.sin(np.linspace(0, 10 * np.pi, 1000))
    sqa = SignalQualityAssessment(sig, fs=100, signal_type="ppg")
    scores = sqa.compute_all()
    assert 0 <= scores["overall_sqi"] <= 1
```

### When to Run
- After installing/updating vitalDSP or vital-sqi
- In CI before running higher-level tests

## 3. Layer 2: Tool Unit Tests

### Purpose
Test each tool function in isolation with synthetic data. No LLM, no agent loop.

### Location
- `tests/test_tools.py` (exists — 5 tests)
- `tests/test_sqi_tools.py` (new)
- `tests/test_analysis_tools.py` (new, Phase 2)
- `tests/test_report_tools.py` (new, Phase 1)

### Shared Test Fixtures

Create `tests/conftest.py` with reusable synthetic signal generators:

```python
import pytest
import numpy as np

@pytest.fixture
def synthetic_ppg():
    """30s clean PPG-like signal at 100 Hz."""
    fs = 100
    duration = 30
    t = np.linspace(0, duration, duration * fs)
    hr_hz = 70 / 60
    signal = (
        0.6 * np.sin(2 * np.pi * hr_hz * t)
        + 0.2 * np.sin(2 * np.pi * 2 * hr_hz * t)
        + 0.05 * np.random.randn(len(t))
    )
    return {"signal": signal.tolist(), "fs": fs, "duration": duration}

@pytest.fixture
def synthetic_ppg_noisy():
    """30s PPG with heavy noise (SQI should be low)."""
    fs = 100
    duration = 30
    t = np.linspace(0, duration, duration * fs)
    hr_hz = 70 / 60
    signal = (
        0.3 * np.sin(2 * np.pi * hr_hz * t)
        + 0.7 * np.random.randn(len(t))  # heavy noise
    )
    return {"signal": signal.tolist(), "fs": fs, "duration": duration}

@pytest.fixture
def synthetic_dual_channel():
    """Synthetic red + IR channels for SpO2 testing."""
    fs = 100
    duration = 30
    t = np.linspace(0, duration, duration * fs)
    hr_hz = 70 / 60
    red = 0.5 + 0.1 * np.sin(2 * np.pi * hr_hz * t) + 0.02 * np.random.randn(len(t))
    ir = 0.8 + 0.15 * np.sin(2 * np.pi * hr_hz * t) + 0.02 * np.random.randn(len(t))
    return {"red": red.tolist(), "ir": ir.tolist(), "fs": fs}

@pytest.fixture
def synthetic_ecg():
    """60s synthetic ECG-like signal at 500 Hz."""
    fs = 500
    duration = 60
    t = np.linspace(0, duration, duration * fs)
    hr_hz = 72 / 60
    # Simplified ECG: sharp QRS-like peaks
    qrs = np.zeros_like(t)
    for peak_t in np.arange(0, duration, 60 / 72):
        idx = int(peak_t * fs)
        if idx < len(qrs) - 10:
            qrs[idx:idx+5] = np.array([0.2, 0.8, 1.0, 0.4, -0.3])
    signal = qrs + 0.05 * np.random.randn(len(t))
    return {"signal": signal.tolist(), "fs": fs, "duration": duration}

@pytest.fixture
def tmp_csv(tmp_path, synthetic_ppg):
    """Write synthetic PPG to a temp CSV file."""
    import pandas as pd
    path = tmp_path / "test_ppg.csv"
    pd.DataFrame({"ppg": synthetic_ppg["signal"]}).to_csv(path, index=False)
    return str(path)
```

### Existing Tests (test_tools.py) — Keep and Enhance

| Test | Status | Enhancement Needed |
|---|---|---|
| `test_load_signal` | Pass | Use `tmp_csv` fixture instead of hardcoded path |
| `test_preprocess_ppg` | Pass | Add assertion for HR range (50-100 for synthetic 70 bpm) |
| `test_extract_hrv` | Pass | Add freq-domain assertions for 60s signal |
| `test_threshold_checker` | Pass | Add edge cases (exactly at threshold boundary) |
| `test_dc_layer` | Pass | Add assertion for mean_dc range |

### New Tests to Add

**`tests/test_sqi_tools.py`:**
```python
def test_compute_sqi_clean(synthetic_ppg):
    """Clean PPG should have SQI > 0.5."""

def test_compute_sqi_noisy(synthetic_ppg_noisy):
    """Very noisy signal should have SQI < 0.5."""

def test_compute_sqi_returns_all_fields(synthetic_ppg):
    """Verify all expected output keys are present."""

def test_compute_sqi_windowed(synthetic_ppg):
    """30s signal with 10s windows and 5s step → expect multiple windows."""

def test_compute_sqi_windowed_short_signal():
    """Signal shorter than window → expect 0 windows."""
```

**`tests/test_report_tools.py`:**
```python
def test_build_report_full():
    """All step results provided → full report with high confidence."""

def test_build_report_partial():
    """Only SQI + preprocess provided → report with null SpO2, etc."""

def test_build_report_no_sqi():
    """No SQI result → confidence should be 'medium'."""

def test_build_report_critical_flags():
    """Critical flags → confidence should be 'low'."""

def test_build_report_schema_compliance():
    """Output must match ppg_analysis.yaml output_schema."""
```

**`tests/test_tools.py` — add:**
```python
def test_estimate_spo2(synthetic_dual_channel):
    """Dual channel → SpO2 in reasonable range (85-100)."""

def test_estimate_spo2_confidence(synthetic_dual_channel):
    """Check that confidence derivation is correct."""
```

## 4. Layer 3: Agent Integration Tests

### Purpose
Test the full agent loop without a real LLM. Mock the LLM to return predefined tool call sequences, then verify the agent:
1. Executes tools in the correct order
2. Passes results between tools correctly
3. Produces a valid final report
4. Handles errors gracefully

### Location
`tests/test_agent.py` (new)

### Mocking Strategy

**For smolagents mode:**
```python
from unittest.mock import patch, MagicMock

def test_ppg_workflow_smolagents():
    """Full PPG workflow with mocked CodeAgent."""
    with patch("smolagents.CodeAgent") as MockAgent:
        mock_instance = MockAgent.return_value
        mock_instance.run.return_value = {
            "patient_id": None,
            "timestamp": "2026-04-16T10:00:00",
            "sqi": {"score": 0.82, "quality": "good"},
            "hrv": {"sdnn_ms": 45.2, "rmssd_ms": 32.1},
            "heart_rate_bpm": 72.3,
            "flags": [],
            "confidence": "high",
        }

        result = run_with_smolagents("Analyze test.csv", "ppg_analysis")
        assert result["confidence"] == "high"
        assert result["flags"] == []
```

**For raw Ollama mode:**
```python
def test_ppg_workflow_raw():
    """Full PPG workflow with mocked Ollama API."""
    agent = OllamaAgent("config.yaml")

    # Mock the Ollama API responses
    mock_responses = [
        # Step 1: LLM calls load_signal_file
        {"message": {"tool_calls": [{"function": {"name": "load_signal_file", "arguments": {"file_path": "test.csv"}}}]}},
        # Step 2: LLM calls compute_sqi
        {"message": {"tool_calls": [{"function": {"name": "compute_sqi", "arguments": {"signal": [...], "fs": 100}}}]}},
        # ... more steps ...
        # Final: LLM returns text (no tool calls)
        {"message": {"content": '{"sqi": {"score": 0.82}, "confidence": "high"}'}},
    ]

    with patch.object(agent, "_call_ollama", side_effect=mock_responses):
        result = agent.run("Analyze test.csv", "ppg_analysis")
        assert "error" not in result
```

### Integration Test Scenarios

| Scenario | What It Tests |
|---|---|
| Happy path PPG | Full workflow, all tools succeed, no flags |
| Low SQI PPG | Agent continues with low confidence |
| Tool failure | One tool raises exception, agent handles gracefully |
| Max steps reached | Agent hits limit, returns partial results |
| Missing channels | SpO2 step skipped (no red/IR), rest completes |
| Unknown tool call | LLM requests tool that doesn't exist |

## 5. Layer 4: End-to-End Tests (Manual / CI)

### Purpose
Run the actual agent with real Ollama, real tools, and sample data. This catches:
- Prompt regressions (LLM misunderstands task plan)
- Tool-call format issues between LLM and framework
- Performance and latency issues

### Prerequisites
- Ollama running with `qwen3:8b` pulled
- vitalDSP and vital-sqi installed
- Sample data in `data/raw/`

### Test Script

```bash
# Run PPG analysis
python scripts/run_agent.py \
    --prompt "Analyze data/raw/test_ppg.csv" \
    --task ppg_analysis \
    --output data/processed/test_result.json

# Validate output
python -c "
import json
with open('data/processed/test_result.json') as f:
    r = json.load(f)
assert 'sqi' in r or 'result' in r, 'Missing expected fields'
print('E2E test passed')
"
```

### When to Run
- Before releases
- After changing system prompts
- After updating LLM model
- After major tool changes

## 6. Test Configuration

### `conftest.py` Location
`tests/conftest.py` — shared fixtures available to all test files.

### pytest Configuration

In `pyproject.toml`:
```toml
[tool.pytest.ini_options]
testpaths = ["tests"]
python_files = ["test_*.py"]
python_functions = ["test_*"]
addopts = "-v --tb=short"
markers = [
    "slow: marks tests as slow (deselect with '-m \"not slow\"')",
    "integration: marks integration tests requiring mocked LLM",
    "e2e: marks end-to-end tests requiring Ollama",
]
```

### Running Tests

```bash
# All unit tests (fast, no Ollama needed)
pytest tests/ -v -m "not integration and not e2e"

# Include integration tests
pytest tests/ -v -m "not e2e"

# Everything including e2e (requires Ollama)
pytest tests/ -v

# Specific test file
pytest tests/test_sqi_tools.py -v

# With coverage
pytest tests/ -v --cov=agent --cov=tools --cov-report=term-missing
```

## 7. Test Coverage Targets

| Module | Current Coverage | Target (Phase 1) | Target (Phase 2) |
|---|---|---|---|
| `tools/signal_tools.py` | ~70% (5/6 tools tested) | 100% | 100% |
| `tools/sqi_tools.py` | 0% | 100% | 100% |
| `tools/report_tools.py` | N/A | 100% | 100% |
| `tools/analysis_tools.py` | N/A | N/A | 80%+ |
| `agent/core.py` | 0% | 30% (mocked) | 60% |
| `agent/memory.py` | N/A | N/A | 80%+ |
| `scripts/watch_folder.py` | 0% | 0% | 50% |

## 8. Continuous Integration Notes

For a CI pipeline (GitHub Actions, etc.):

```yaml
# Suggested CI workflow
jobs:
  test:
    steps:
      - Install Python 3.10+
      - pip install -e ".[dev]"
      - pip install -e /path/to/vitalDSP (or from PyPI if published)
      - pip install -e /path/to/vital-sqi (or from PyPI if published)
      - pytest tests/ -v -m "not e2e" --cov

  e2e:  # optional, requires Ollama
    steps:
      - Install Ollama
      - ollama pull qwen3:8b
      - pytest tests/ -v -m "e2e"
```
