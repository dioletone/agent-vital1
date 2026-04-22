# Dependencies and Setup Guide

## 1. System Requirements

| Requirement | Minimum | Recommended |
|---|---|---|
| Python | 3.10+ | 3.11 or 3.12 |
| RAM | 8 GB | 16 GB (for Qwen3-8B) |
| Disk | 5 GB free | 10 GB (model weights) |
| GPU | Not required (CPU works) | NVIDIA with 6+ GB VRAM |
| OS | Linux, macOS, Windows | Any |

## 2. Dependency Map

```
vital-agent
├── LLM / Agent Framework
│   ├── smolagents >= 1.0.0       # Agent loop, CodeAgent, OllamaModel
│   └── ollama >= 0.3.0           # Python client for Ollama API
│
├── Your Signal Libraries
│   ├── vitalDSP                   # Signal processing, HRV, SpO2, peaks
│   └── vital-sqi                  # Signal quality assessment
│
├── Signal Processing
│   ├── numpy >= 1.24.0
│   ├── scipy >= 1.11.0
│   └── neurokit2 >= 0.2.7        # Supplementary biosignal analysis
│
├── Data I/O
│   ├── pandas >= 2.0.0
│   ├── pyarrow >= 14.0.0         # Parquet support
│   └── pyedflib >= 0.1.30        # EDF file support (hospital monitors)
│
├── Config / Utils
│   ├── pyyaml >= 6.0
│   └── requests >= 2.31.0        # HTTP client for Ollama API
│
└── Dev / Testing
    └── pytest >= 7.4.0
```

## 3. Installation Steps

### Step 1: Clone the Repository

```bash
git clone <your-repo-url> vital_agent
cd vital_agent
```

### Step 2: Create Virtual Environment

```bash
python -m venv .venv

# Linux / macOS
source .venv/bin/activate

# Windows
.venv\Scripts\activate
```

### Step 3: Install vital-agent (after pyproject.toml is created)

```bash
# Development install (editable)
pip install -e ".[dev]"
```

Or with requirements.txt (current approach):
```bash
pip install -r requirements.txt
```

### Step 4: Install vitalDSP and vital-sqi

These are your custom libraries. Install them from your local repos:

```bash
# Replace paths with your actual vitalDSP / vital-sqi repo locations
pip install -e /path/to/vitalDSP
pip install -e /path/to/vital-sqi
```

Or if published to PyPI:
```bash
pip install vitalDSP vital-sqi
```

### Step 5: Install and Configure Ollama

```bash
# Install Ollama (see https://ollama.ai for your OS)
# Linux:
curl -fsSL https://ollama.ai/install.sh | sh

# Windows:
# Download from https://ollama.ai/download

# Pull the model
ollama pull qwen3:8b

# Verify it's running
ollama list
# Should show: qwen3:8b
```

### Step 6: Verify Installation

```bash
# Run tool tests (no Ollama needed)
pytest tests/test_tools.py -v

# Quick agent test (requires Ollama running)
python scripts/run_agent.py --prompt "Hello, list your available tools" --task ppg_analysis
```

## 4. Ollama Configuration

### Default Configuration (in config.yaml)

```yaml
llm:
  provider: ollama
  model: qwen3:8b
  base_url: http://localhost:11434
  temperature: 0.1
  max_tokens: 4096
```

### Starting Ollama

```bash
# Ollama runs as a background service
# Linux: starts automatically after install
# macOS: starts automatically (menu bar app)
# Windows: starts automatically (system tray)

# To start manually:
ollama serve

# The API is available at http://localhost:11434
```

### Model Options

| Model | Size | VRAM Needed | Quality | Speed |
|---|---|---|---|---|
| `qwen3:8b` | 4.9 GB | ~6 GB | Good | Fast |
| `qwen3:14b` | 8.7 GB | ~10 GB | Better | Medium |
| `qwen3:32b` | 19 GB | ~24 GB | Best | Slow |
| `llama3.1:8b` | 4.7 GB | ~6 GB | Good | Fast |
| `mistral:7b` | 4.1 GB | ~5 GB | Good | Fast |

To switch models, update `config.yaml`:
```yaml
llm:
  model: qwen3:14b  # or any model you've pulled
```

### CPU-Only Mode

Ollama works on CPU without GPU, just slower:
```bash
# No special config needed — Ollama auto-detects
ollama pull qwen3:8b
# Will use CPU if no GPU available
```

## 5. Proposed `pyproject.toml`

```toml
[build-system]
requires = ["setuptools>=68.0", "wheel"]
build-backend = "setuptools.backends._legacy:_Backend"

[project]
name = "vital-agent"
version = "0.1.0"
description = "Agentic system for wearable physiological signal analysis"
readme = "README.md"
requires-python = ">=3.10"
license = {text = "MIT"}

dependencies = [
    "smolagents>=1.0.0",
    "ollama>=0.3.0",
    "numpy>=1.24.0",
    "scipy>=1.11.0",
    "pandas>=2.0.0",
    "neurokit2>=0.2.7",
    "pyyaml>=6.0",
    "requests>=2.31.0",
    "pyarrow>=14.0.0",
]

[project.optional-dependencies]
edf = ["pyedflib>=0.1.30"]
dev = [
    "pytest>=7.4.0",
    "pytest-cov>=4.1.0",
]
all = ["vital-agent[edf,dev]"]

[project.scripts]
vital-agent = "scripts.run_agent:main"
vital-watch = "scripts.watch_folder:main"

[tool.setuptools.packages.find]
include = ["agent*", "tools*", "tasks*", "scripts*"]

[tool.pytest.ini_options]
testpaths = ["tests"]
python_files = ["test_*.py"]
python_functions = ["test_*"]
addopts = "-v --tb=short"
markers = [
    "slow: marks tests as slow",
    "integration: agent integration tests",
    "e2e: end-to-end tests requiring Ollama",
]
```

## 6. Proposed `.gitignore`

```
# Python
__pycache__/
*.py[cod]
*$py.class
*.so
*.egg-info/
dist/
build/
*.egg

# Virtual environments
.venv/
venv/
env/

# IDE
.vscode/
.idea/
*.swp
*.swo
*~

# Data (don't commit patient data)
data/raw/*
data/processed/*
data/.processed_files.json
!data/raw/.gitkeep
!data/processed/.gitkeep

# Secrets
.env
*.key
credentials.*

# OS
.DS_Store
Thumbs.db

# Testing
.pytest_cache/
.coverage
htmlcov/
.mypy_cache/

# Logs
*.log
```

## 7. Environment Variables (Optional)

No environment variables are required — everything is in `config.yaml`. But you can override:

```bash
# Override Ollama URL (e.g., remote server)
export OLLAMA_BASE_URL=http://192.168.1.100:11434

# Override model
export VITAL_AGENT_MODEL=qwen3:14b
```

To support these, `load_config()` in `agent/core.py` should check environment variables as overrides.

## 8. Troubleshooting

### "Connection refused" when running agent

Ollama is not running:
```bash
ollama serve    # start Ollama
ollama list     # verify model is available
```

### "ModuleNotFoundError: No module named 'vitaldsp'"

vitalDSP is not installed:
```bash
pip install -e /path/to/vitalDSP
```

### "ModuleNotFoundError: No module named 'vital_sqi'"

vital-sqi is not installed:
```bash
pip install -e /path/to/vital-sqi
```

### "ModuleNotFoundError: No module named 'agent'"

Running from wrong directory, or `__init__.py` files are missing:
```bash
# Option A: Install the package
pip install -e .

# Option B: Run from project root
cd /path/to/vital_agent
python scripts/run_agent.py ...
```

### "Agent reached max_steps without finishing"

The LLM is going in circles. Try:
1. Increase `max_steps` in config.yaml
2. Simplify the task plan
3. Check if a tool is always returning errors (verbose mode shows this)
4. Try a larger model (qwen3:14b)

### Slow response times

- CPU-only: expect 30-120s per agent step with 8B model
- GPU: expect 2-10s per step
- Reduce `max_tokens` if responses are longer than needed
- Use `stream: true` in Ollama config for faster first-token time (requires code change)
