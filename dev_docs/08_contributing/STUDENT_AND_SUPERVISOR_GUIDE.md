# Student and Supervisor Guide — vital-agent

This document is the **operating agreement** for anyone implementing **vital-agent** in a supervised setting (course, lab, or internship). It complements the technical specs in `dev_docs/`; read those for *what* to build, and read this for *how* to work safely and professionally.

---

## 1. Roles and expectations

### Students

- Deliver **small, reviewable changes** that map to a **single task** or a clearly scoped subset of [task_breakdown.md](../04_implementation_plan/task_breakdown.md).
- Keep `main` stable: **no direct pushes** to `main` if the remote is protected; use **feature branches** and **pull requests**.
- Run **tests** and any **manual checks** described in the PR template before requesting review.
- Ask early when a spec is ambiguous; **do not invent behavior** that contradicts [tool_layer_spec.md](../05_specifications/tool_layer_spec.md) or [agent_core_spec.md](../05_specifications/agent_core_spec.md) without supervisor sign-off.

### Supervisors

- Maintain **branch protection** on `main` (require PR, reviews, CI where applicable).
- Assign work from the **roadmap** and **task breakdown**, with explicit **acceptance criteria**.
- Review for **correctness**, **safety (data/secrets)**, **tests**, and **alignment with specs** — not style nitpicks unless the repo adopts a formatter.
- Unblock students on **architecture decisions**; avoid letting multiple students edit the same hot files without coordination.

---

## 1b. Working style: docs-first, then vertical slice

This repo follows a **docs-first** practice for supervised work:

1. **~60% planning/docs** — read the specs, write a short design doc in `dev_docs/08_contributing/plans/`, and run a small **spike** to prove the riskiest assumption.
2. **Plan review** — supervisor reviews the plan **before** any production code.
3. **~40% implementation** — build one **vertical slice** (function → tests → doc update), not 40% of every file.
4. **Code review** — standard PR review against `main` (protected).
5. **Update docs in the same PR** that changes behavior, so docs and code never drift.

New students should start with **[WEEK1_GETTING_STARTED.md](WEEK1_GETTING_STARTED.md)**, which lays out this loop day-by-day for the first week.

## 2. Required reading order (technical)

Follow [INDEX.md](../INDEX.md). Minimum path before writing production code:

1. [project_vision.md](../01_overview/project_vision.md) — goals and context  
2. [repo_audit.md](../02_audit/repo_audit.md) — current state of the repo  
3. [system_architecture.md](../03_architecture/system_architecture.md) — layers and data flow  
4. [task_breakdown.md](../04_implementation_plan/task_breakdown.md) — your assigned tasks and acceptance criteria  
5. Relevant specs: [tool_layer_spec.md](../05_specifications/tool_layer_spec.md), [task_plans_spec.md](../05_specifications/task_plans_spec.md), [agent_core_spec.md](../05_specifications/agent_core_spec.md)  
6. [testing_strategy.md](../06_testing/testing_strategy.md) — before adding or changing tests  
7. [dependencies_and_setup.md](../07_setup/dependencies_and_setup.md) — environment and Ollama  

Skimming only is not enough for **tool interfaces** and **task YAML** — those are contracts.

---

## 3. Git and GitHub rules

### 3.1 Golden rules

| Rule | Rationale |
|------|-----------|
| **Never commit secrets** (API keys, passwords, tokens, private keys) | Irreversible exposure; use env vars and local config excluded by `.gitignore` |
| **Never commit real patient or identifiable physiological data** | Ethics and law; use synthetic or approved anonymized fixtures only |
| **Do not force-push to `main`** | Destroys shared history; branch protection should block this |
| **Do not rewrite shared branch history** without supervisor agreement | Rebasing a branch only you use is fine; rebasing `main` is not |
| **One logical change per PR** when possible | Easier review, easier bisect when something breaks |

### 3.2 Branch naming

Use a consistent prefix:

- `feature/<short-topic>` — new capability  
- `fix/<short-topic>` — bugfix  
- `docs/<short-topic>` — documentation only  
- `test/<short-topic>` — tests only  
- `chore/<short-topic>` — tooling, `.gitignore`, non-functional cleanup  

Examples: `feature/report-tools`, `fix/ppg-tool-nan-handling`.

### 3.3 Workflow (recommended)

1. **Sync** your local `main`: `git fetch origin` and `git checkout main` then `git pull` (or merge/rebase per team convention).  
2. **Create** a branch from `main`: `git checkout -b feature/your-task`.  
3. **Commit** often with clear messages (see §3.4).  
4. **Push** the branch: `git push -u origin feature/your-task`.  
5. **Open a Pull Request** into `main` with a filled-in description (see §6).  
6. **Address review** with additional commits or small fixups; avoid mixing unrelated work into the same PR.  
7. **Merge** only after approval (and green checks, if CI exists).

If the team uses **linear history**, supervisors may prefer “Squash and merge” or “Rebase and merge”; follow the repo default.

### 3.4 Commit messages

Use imperative, specific subjects (roughly [Conventional Commits](https://www.conventionalcommits.org/) style is fine):

- Good: `Add build_report tool and unit tests`  
- Good: `Fix off-by-one in batch scan when folder is empty`  
- Avoid: `update`, `fixes`, `wip`, or huge single commits that mix five tasks  

Body text is welcome for **why** a non-obvious change was made.

### 3.5 Merge conflicts

- Pull/rebase from `main` early and often on long branches.  
- Resolve conflicts **carefully** in spec-sensitive files (`agent/`, `tools/`, `tasks/*.yaml`).  
- If a conflict is unclear, **ask the supervisor** before choosing behavior.

---

## 4. Implementation practices

### 4.1 Scope control

- Implement **exactly** what the task and spec describe, or document a deliberate deviation in the PR description with supervisor approval.  
- Prefer **small PRs** (e.g. one task from [task_breakdown.md](../04_implementation_plan/task_breakdown.md), or one logical slice).  
- Do **not** “clean up” unrelated files, rename variables across the repo, or reformat large areas unless that is the assigned task.

### 4.2 Python and project conventions

- Match **existing** patterns in the repo: imports, logging, error handling, typing.  
- New **tools** should follow the contracts in [tool_layer_spec.md](../05_specifications/tool_layer_spec.md) (names, arguments, return shapes).  
- New or changed **YAML task plans** must follow [task_plans_spec.md](../05_specifications/task_plans_spec.md).  
- Keep **config** in `config.yaml` or task YAML — avoid hard-coding paths that only work on one machine.

### 4.3 LLM and Ollama

- Treat the LLM as **non-deterministic**: design tools and tests so that **Layer 2** (tool unit) tests do not require Ollama.  
- Layer 3/4 expectations are described in [testing_strategy.md](../06_testing/testing_strategy.md).  
- Document in the PR if a change **requires** a new model or Ollama version; update [dependencies_and_setup.md](../07_setup/dependencies_and_setup.md) when appropriate.

### 4.4 Data and outputs

- **Inputs**: place sample or synthetic data only under paths allowed by `.gitignore` policy (typically `data/raw/` is ignored for real files; use tiny committed fixtures in `tests/` if needed).  
- **Outputs**: processed reports and caches should remain **out of git** unless the task explicitly requires committed golden files.  
- Never commit **large binaries** without supervisor approval.

---

## 5. Testing and quality bar

Before every PR:

1. Run **pytest** (or the command your supervisor specifies):  
   `pytest` from the repo root, or `pytest tests/test_tools.py -v` for a narrow run.  
2. Add or update tests per [testing_strategy.md](../06_testing/testing_strategy.md):  
   - **Tool changes** → Layer 2 unit tests with synthetic signals.  
   - **Agent loop changes** → prefer Layer 3 patterns (mocked LLM) where feasible.  
3. If CI is not wired yet, **state in the PR** exactly what you ran locally.

“Tests not run” should be the exception and must be justified (e.g. environment missing vitalDSP — then say so and ask for a shared devcontainer or lab machine).

---

## 6. Pull request description (template)

Copy into each PR:

```markdown
## Summary
- What this PR does (1–3 sentences).

## Task / spec link
- Task breakdown: (e.g. Task 1.5 — build_report)
- Specs touched: (e.g. tool_layer_spec §x)

## How to test
- Commands run: `pytest ...`
- Manual steps (if any): ...

## Data / safety
- [ ] No secrets or credentials
- [ ] No real identifiable patient data
- [ ] Large files not added without approval

## Notes for reviewers
- Known limitations / follow-ups
```

---

## 7. Supervisor review checklist

Use this when approving or requesting changes:

- [ ] **Scope**: PR matches assigned task; no unrelated refactors.  
- [ ] **Spec alignment**: Public tool APIs and YAML match the written specs.  
- [ ] **Tests**: New behavior covered; failures are understandable.  
- [ ] **Safety**: No secrets; no inappropriate data; sensible defaults for paths and models.  
- [ ] **Docs**: README or `dev_docs` updated if behavior or setup changed.  
- [ ] **Merge strategy**: Appropriate for `main` protection (squash vs merge documented for students).

---

## 8. When something goes wrong

- **Revert** is preferable to “fix forward” on `main` if `main` was broken.  
- If a bad commit contained secrets or PHI: **notify the supervisor immediately**; rotating keys and scrubbing history may be required.  
- Use `git revert` for shared branches instead of destructive history edits unless everyone agrees.

---

## 9. Quick links

| Topic | Document |
|--------|----------|
| Doc map | [INDEX.md](../INDEX.md) |
| Tasks and acceptance criteria | [task_breakdown.md](../04_implementation_plan/task_breakdown.md) |
| Phases and priorities | [roadmap.md](../04_implementation_plan/roadmap.md) |
| Tool contracts | [tool_layer_spec.md](../05_specifications/tool_layer_spec.md) |
| Testing | [testing_strategy.md](../06_testing/testing_strategy.md) |
| Setup | [dependencies_and_setup.md](../07_setup/dependencies_and_setup.md) |
| Repo root overview | [README.md](../../README.md) |

---

## 10. Definition of Done (student work)

A task is **done** when:

1. Acceptance criteria in **task breakdown** (and any supervisor notes) are met.  
2. **Tests** pass locally (and in CI if present).  
3. **PR** is approved and merged according to team rules.  
4. **Specs/README** reflect any user-visible or setup change.  

Questions belong in PR comments or the channel your course uses — **do not merge spec ambiguity into `main` silently.**
