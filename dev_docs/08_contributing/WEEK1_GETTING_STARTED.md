# Week 1 & 2 — Getting Started (Students)

Week 1 & 2 is **not** about writing production code. It is about understanding the project, producing a **written plan** your supervisor can review, and building a tiny **spike** that proves the plan is feasible.

We follow a simple loop:

> **Docs-first ~60% → implement ~40% of that plan → review → update docs.**

This page describes the **milestones** you should move through in Week 1 (sorry, a bit late, so it can be week 1 and 2) and what are expected to hand in by the end. **You schedule your own time.** Treat the milestones as an ordered checklist, not a day-by-day script — we trust you to manage your week.

---

## Learning objectives (end of Week 1 & 2)

By the end of the week you should be able to:

1. Clone, set up, and run whatever already works in this repo.
2. Explain, in your own words, **what `vital-agent` is**, **why it exists**, and **where `vitalDSP` / `vital-sqi` fit**.
3. Identify **your assigned slice** of work (one task or a small group from the task breakdown).
4. Deliver a **written plan** for that slice and a **small spike** proving the key assumption.
5. Know the **Git workflow** and **safety rules** well enough to open a first PR confidently.

---

## Our working style (and why)

- **Docs-first (~60%)**: before coding, write a short design doc explaining **what**, **why**, **how**, and **what could break**. It lives in `dev_docs/` next to the specs it touches.
- **Implement ~40%**: after plan review, build a **vertical slice** (end-to-end on a small surface). One working tool with tests beats five half-done tools.
- **Review**: plan is reviewed **before** coding; code is reviewed **before** merging.
- **Update docs in the same PR** that changes behavior. Docs and code never drift.

This is slower than “just code” on day one, but it dramatically reduces rework and gives you a real artifact — the plan — that you can reuse in your thesis or report.

---

## Milestones 

Move through these in order. Spend as much or as little time on each as you need; if you finish quickly, great — use the spare time to deepen the plan or the tests.

### Overview

- Read **[dev_docs/INDEX.md](../INDEX.md)** and the **`01_overview/`** docs ([project_vision](../01_overview/project_vision.md), [what_is_an_agent](../01_overview/what_is_an_agent.md), [faq](../01_overview/faq.md)).
- Read **[02_audit/repo_audit.md](../02_audit/repo_audit.md)** so you know what already exists vs. what is missing.
- Start a personal scratch note (local, not committed) for questions and observations as you read.

**Exit signal:** you can describe the project in 3–5 sentences and point to the three layers (entry points → agent core → tools).

---

### Set up and run

- Follow **[07_setup/dependencies_and_setup.md](../07_setup/dependencies_and_setup.md)** for environment, Python deps, and Ollama (only if your slice needs the LLM).
- Run what exists (e.g. `scripts/run_agent.py`, `scripts/watch_folder.py`) and note anything that fails. Capture errors in your scratch note; **don’t fix them yet**.

**Exit signal:** environment is reproducible on your machine, and you have a list of setup issues (if any) ready for the supervisor.

---

### Architecture and specs

- Read **[03_architecture/system_architecture.md](../03_architecture/system_architecture.md)** and **[agent_loop_design.md](../03_architecture/agent_loop_design.md)**.
- Read the specs relevant to your slice: **[tool_layer_spec.md](../05_specifications/tool_layer_spec.md)**, **[task_plans_spec.md](../05_specifications/task_plans_spec.md)**, **[agent_core_spec.md](../05_specifications/agent_core_spec.md)**.
- Re-read **only your task(s)** in **[04_implementation_plan/task_breakdown.md](../04_implementation_plan/task_breakdown.md)** and **[roadmap.md](../04_implementation_plan/roadmap.md)**.
- Write down **unknowns** and **assumptions** — these feed the plan and the spike.

**Exit signal:** you can state your slice in one sentence, and list the 3–5 things you are unsure about.

---

### Research: core LLM for the agent

The agent's reasoning quality depends heavily on which **LLM** we use as the core engine. The repo currently assumes **Qwen3-8B via Ollama** ([README.md](../../README.md)), but this is **not locked in** — we want you to challenge or confirm that choice with evidence.

Produce a short **model research note** that answers:

- **Candidates considered** (at least 3), e.g. Qwen3 variants, Llama 3.x Instruct, Mistral / Mixtral Instruct, Phi, Gemma, DeepSeek, or a small hosted model if local is infeasible. Cite sources.
- **Selection criteria**, tailored to `vital-agent`:
  - **Agentic / tool-use ability** (function or JSON calling, `smolagents` compatibility).
  - **Reasoning quality** on structured, multi-step tasks (not just chat).
  - **Context window** — enough for task YAML + signal summaries + tool outputs.
  - **Runs locally via Ollama** (or justify why not): RAM/VRAM footprint, quantization, throughput.
  - **Licensing** suitable for research / clinical-adjacent use.
  - **Language support** if any prompts or reports must be non-English.
- **Rough benchmarking plan**: 1–3 small prompts representative of our workflow (e.g. "given this PPG summary, decide the next tool to call") and the metrics you will eyeball (correct tool choice, valid JSON, latency).
- **Recommendation**: one primary model, one fallback, and what would make you change your mind.

Where to put this note:

- If it is a decision doc for the whole team, add it at `dev_docs/05_specifications/llm_choice.md` (new file).
- If it is scoped to your own plan, fold it into **§3 Approach** of your plan file.

Keep it ~1–2 pages; cite sources (model cards, leaderboards, your own small benchmark logs). Do **not** change `config.yaml` or the README model pin in this milestone — that's a follow-up PR after the supervisor agrees.

**Exit signal:** a written, cited recommendation the supervisor can react to in the plan review.

---

### Write the plan (the ~60%)

Create a plan file:

```
dev_docs/08_contributing/plans/<github-handle>__<slice-name>.md
```

Example: `dev_docs/08_contributing/plans/alice__build_report_tool.md`.

Use the **Plan template** in §“Plan template” below. Aim for **1–3 pages**; longer is usually worse.

Open a **Draft PR** with only this file so your supervisor can comment inline:

```bash
git checkout main && git pull
git checkout -b plan/<slice-name>
# add your plan file, commit, push
git push -u origin plan/<slice-name>
```

Use the PR description template from [STUDENT_AND_SUPERVISOR_GUIDE.md §6](STUDENT_AND_SUPERVISOR_GUIDE.md#6-pull-request-description-template).

**Exit signal:** Draft PR opened with a complete (if imperfect) plan; unknowns are named explicitly, not hidden.

---

### Experiments (small, honest proof)

Build the **smallest possible code** (usually 20–100 lines) that proves the riskiest assumption in your plan. Examples:

- Can I load a sample signal and run **one** `vitalDSP` function end-to-end?
- Can I call a tool from `smolagents` with a mocked LLM?
- Can the YAML task plan be parsed into the shape the spec describes?

Put the spike in a clearly experimental location (`scratch/`, `experimental/`, or a local notebook). It does **not** need to be production-quality. The point is to find out whether your plan is buildable.

Capture the result (terminal log, screenshot, tiny notebook) and link it from the plan PR description.

**Exit signal:** you can answer “is this feasible?” with evidence, not a guess.

---

### Plan review with supervisor

Bring to the meeting (in person or async in the PR):

- The plan PR (still Draft).
- The spike output.
- Your list of unknowns from M3.

Update the plan with the decisions made, then mark the plan PR **Ready for review** only when the supervisor signs off.

**Exit signal:** plan is approved (or has clear, written follow-ups).

---

### First vertical slice (the ~40%, optional in Week 1 & 2)

Only after the plan is approved. This milestone is **optional** for Week 1 — if it fits your remaining time, start it; otherwise it rolls into Week 2.

- Branch from `main`:

  ```bash
  git checkout main && git pull
  git checkout -b feature/<slice-name>
  ```

- Build **one vertical slice**: a single function / single YAML plan / single agent behavior, all the way through (function → tests → doc update).
- Add tests per **[06_testing/testing_strategy.md](../06_testing/testing_strategy.md)** (Layer 2 unit tests minimum).
- Update the docs your change touches (tool spec, setup, or task plan spec).
- Open a PR using the template, linking back to the plan file.

**Exit signal:** a small, correct, reviewed slice > a large, unreviewed blob.

---

## Plan template

Copy this into your plan file and fill it in:

```markdown
# Plan: <slice name>

**Task reference:** <Task 1.x from task_breakdown.md or roadmap.md>

## 1. Problem
What exactly needs to exist after this slice? 2–5 sentences.

## 2. Context
- Relevant specs: <links into dev_docs>
- Existing code touched: <files/functions, with links>
- Out of scope: <what you will NOT do>

## 3. Approach
How you will solve it. Include a short diagram if useful (the OUCRU team often use draw.io - work quite well).
Note alternatives you considered and rejected, and why.

## 4. Interfaces (contracts)
Public function signatures, YAML keys, config keys, or CLI flags you will
add or change. Match the existing specs unless you are proposing a spec
change — call that out explicitly.

## 5. Data
Inputs / outputs, where they live, sizes, fixtures you need.
No real patient data — synthetic or approved anonymized only.

## 6. Risks and unknowns (Not required )
- R1: <risk> — mitigation / spike result
- R2: ...

## 7. Test plan
- Layer 2 unit tests to add (list them).
- Any integration/mocked-LLM tests.
- Manual steps if needed.

## 8. Rollout
- Docs to update (exact paths).
- Migration notes, if any.

## 9. Effort estimate (rough)
- Planning + spike: ~X hours
- Implementation (~40% of plan): ~X hours
- Review loops: ~X hours
```

Being honest ("I don't know yet - is totally acceptable") is **better** than pretending to have all the answers.

---

## What you hand in at the end of Week 1 & 2

A single **plan PR** containing:

1. `dev_docs/08_contributing/plans/<handle>__<slice>.md` — filled-in plan template.
2. A note in the PR description pointing to your **spike** (commit, notebook, or log).
3. The list of **decisions made** in the plan review (who decided, what).

No implementation PR is required in Week 1  & 2. If M7 fits your time, open a **separate** feature PR with the first vertical slice.

---


## Quick links

- [STUDENT_AND_SUPERVISOR_GUIDE.md](STUDENT_AND_SUPERVISOR_GUIDE.md) — full process, Git rules, PR template
- [dev_docs/INDEX.md](../INDEX.md) — technical doc map
- [task_breakdown.md](../04_implementation_plan/task_breakdown.md) — tasks and acceptance criteria
- [testing_strategy.md](../06_testing/testing_strategy.md) — testing layers
- [dependencies_and_setup.md](../07_setup/dependencies_and_setup.md) — environment + Ollama
