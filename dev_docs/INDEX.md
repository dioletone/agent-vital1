# vital-agent Developer Documentation

> Comprehensive planning and specification docs for the vital-agent project.
> Review all sections before implementing. Each folder is numbered in reading order.

## Document Map

| # | Folder | Document | Purpose |
|---|--------|----------|---------|
| 1 | `01_overview/` | [what_is_an_agent.md](01_overview/what_is_an_agent.md) | What an AI agent is, how it differs from pipelines/chatbots, and why it fits wearable signal analysis |
| 1 | `01_overview/` | [project_vision.md](01_overview/project_vision.md) | What vital-agent is, where vitalDSP and vital-sqi fit, and the end goal |
| 1 | `01_overview/` | [faq.md](01_overview/faq.md) | How data flows into the agent, running locally without APIs, and how to customize/train the agent |
| 2 | `02_audit/` | [repo_audit.md](02_audit/repo_audit.md) | Full audit of the current codebase — what exists, what's missing, what's broken |
| 2 | `02_audit/` | [gap_analysis.md](02_audit/gap_analysis.md) | Detailed gap-by-gap breakdown with severity and fix priority |
| 3 | `03_architecture/` | [system_architecture.md](03_architecture/system_architecture.md) | Full system architecture: layers, data flow, component interactions |
| 3 | `03_architecture/` | [agent_loop_design.md](03_architecture/agent_loop_design.md) | How the agent loop works internally (smolagents vs raw Ollama) |
| 4 | `04_implementation_plan/` | [roadmap.md](04_implementation_plan/roadmap.md) | Phased implementation plan with priorities and dependencies |
| 4 | `04_implementation_plan/` | [task_breakdown.md](04_implementation_plan/task_breakdown.md) | Granular task list with file paths, estimated effort, and acceptance criteria |
| 5 | `05_specifications/` | [tool_layer_spec.md](05_specifications/tool_layer_spec.md) | Every tool: existing, missing, interface contracts, I/O schemas |
| 5 | `05_specifications/` | [agent_core_spec.md](05_specifications/agent_core_spec.md) | Agent core, memory, prompt engineering specifications |
| 5 | `05_specifications/` | [task_plans_spec.md](05_specifications/task_plans_spec.md) | YAML task plan design, existing plans, new plans needed |
| 6 | `06_testing/` | [testing_strategy.md](06_testing/testing_strategy.md) | Testing layers: unit, integration, agent-loop, and mocking strategy |
| 7 | `07_setup/` | [dependencies_and_setup.md](07_setup/dependencies_and_setup.md) | Dependency management, packaging, environment setup, Ollama configuration |
| 8 | `08_contributing/` | [STUDENT_AND_SUPERVISOR_GUIDE.md](08_contributing/STUDENT_AND_SUPERVISOR_GUIDE.md) | Git workflow, review rules, data safety, PR template, supervisor checklist — **start here for supervised implementation** |
| 8 | `08_contributing/` | [WEEK1_GETTING_STARTED.md](08_contributing/WEEK1_GETTING_STARTED.md) | Week 1 milestones for students (self-paced): read → plan (~60%) → spike → review → implement (~40%) |

## How to Read

1. Start with **01_overview/** to understand the "what" and "why"
2. Read **02_audit/** to see exactly where the codebase stands today
3. Read **03_architecture/** to understand the target design
4. Read **04_implementation_plan/** for the phased build-out roadmap
5. Read **05_specifications/** when implementing each component
6. Read **06_testing/** before writing any tests
7. Read **07_setup/** for environment and dependency setup
8. If you are a **student or supervisor** implementing the repo under guidance, read **08_contributing/** first for process, then loop back through 1–7 for technical depth

## Context

- **vitalDSP** — your signal processing library (filtering, HRV, SpO2, peak detection)
- **vital-sqi** — your signal quality validation library (SQI scoring)
- **vital-agent** — this project: an agentic system that uses both libraries (+ others) to autonomously analyze wearable data
