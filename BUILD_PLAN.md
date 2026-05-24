# Build Plan — Order of Operations

The build proceeds in 8 phases. Don't skip phases. Each phase has a checkpoint where you commit and verify before moving on.

## Phase 0: Project setup (15 min)

1. `cd D:\Varun\bitcot\weekend-project`
2. `git init` and create `.gitignore` (Python, .env, .workspace/, *.jsonl, recordings/)
3. Install uv if not present: `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`
4. `uv init --python 3.14` (or 3.12 if 3.14 causes pain)
5. `uv add anthropic pydantic requests rich python-dotenv`
6. Create initial folder structure:
   ```
   agents/
     __init__.py
     types.py
     config.py
     mom_interviewer.py
     project_architect.py
     repo_bootstrapper.py
     coding_agent.py
     quality_analyst.py
     specs/   (already populated with .md specs)
   main.py
   orchestrator.py
   ```
7. First commit: "scaffold project structure"

## Phase 1: Shared types and config (20 min)

Build `agents/types.py` with all pydantic models from ARCHITECTURE.md:
- `RequirementsDoc`, `Ticket`, `ProjectPlan`, `RepoInfo`, `PRInfo`, `QualityReport`, `TraceEvent`, `ProjectState`

Build `agents/config.py`:
- Anthropic model name (default `claude-sonnet-4-5`)
- API key loading from env
- GitHub token loading from env
- Default GitHub owner (`varun-kapoor0`)
- Trace file path

Build `agents/_trace.py`:
- `log_trace(agent, phase, payload)` function
- Writes JSON line to `trace.jsonl`
- Includes timestamp and duration helpers

Commit: "shared types, config, trace logging"

**Checkpoint:** All types import cleanly. `python -c "from agents.types import *"` succeeds.

## Phase 2: MoM Interviewer (60 min)

Read `agents/specs/mom-interviewer.md`.

Implement `agents/mom_interviewer.py`:
- Function `run(state: ProjectState) -> ProjectState`
- Reads `state.mom_path`
- Calls Claude with extraction prompt
- Produces draft RequirementsDoc
- Asks human up to 3 clarifying questions via CLI (Rich prompts)
- Incorporates answers, produces final RequirementsDoc
- Returns updated state

Test with `example/mock-mom.md` standalone before integrating.

Commit: "mom interviewer agent"

**Checkpoint:** Run agent in isolation, get a clean RequirementsDoc back.

## Phase 3: Project Architect (45 min)

Read `agents/specs/project-architect.md`.

Implement `agents/project_architect.py`:
- Function `run(state: ProjectState) -> ProjectState`
- Reads `state.requirements`
- Calls Claude with planning prompt
- Returns updated state with `state.plan` populated

Validation: retry once if pydantic parsing fails (include error in retry).

Commit: "project architect agent"

**Checkpoint:** Run with a hardcoded RequirementsDoc, get a valid ProjectPlan with 4-7 tickets.

## Phase 4: Repo Bootstrapper (45 min)

Read `agents/specs/repo-bootstrapper.md`.

Implement `agents/repo_bootstrapper.py`:
- Function `run(state: ProjectState) -> ProjectState`
- Uses GitHub API directly via `requests`
- Creates public repo
- Creates labels (priority/*, status/*)
- Creates one issue per ticket with appropriate labels
- Writes README.md with project description
- Returns updated state with `state.repo` populated

No Claude call needed in this agent. It's the executor.

Commit: "repo bootstrapper agent"

**Checkpoint:** Run end-to-end through agents 1, 2, 3. A real public repo appears on GitHub with issues.

## Phase 5: Coding Agent (75 min — the hardest)

Read `agents/specs/coding-agent.md`.

Implement `agents/coding_agent.py`:
- Function `run(state: ProjectState) -> ProjectState`
- Identifies first ticket (no deps, highest priority)
- Clones repo locally to `.workspace/<repo-name>/`
- Creates branch
- Calls Claude with ticket spec to produce file modifications
- Applies modifications (write files)
- Basic sanity check (Python parses, files non-empty)
- Commits and pushes
- Opens PR via GitHub API
- Adds comment on the issue
- Returns updated state with `state.first_pr` populated

This is where you'll spend the most time. Keep the implementation prompt focused — the Coding Agent doesn't need to produce production-grade code; it needs to produce code that satisfies the ticket's acceptance criteria.

Commit: "coding agent"

**Checkpoint:** Pipeline runs through agents 1-4. A PR appears on the new repo with real code.

## Phase 6: Quality Analyst (30 min)

Read `agents/specs/quality-analyst.md`.

Implement `agents/quality_analyst.py`:
- Function `run(state: ProjectState) -> ProjectState`
- Fetches PR diff via GitHub API
- Calls Claude with diff + acceptance criteria
- Produces structured QualityReport
- Returns updated state

Commit: "quality analyst agent"

**Checkpoint:** Full pipeline runs end-to-end. QualityReport at the end matches what a human reviewer would say.

## Phase 7: Orchestrator and main entry point (30 min)

Implement `orchestrator.py`:
- Function `run_pipeline(mom_path: Path) -> ProjectState`
- Initializes ProjectState
- Calls each agent in sequence
- Catches and logs errors at each step
- Returns final state

Implement `main.py`:
- Argument: path to MoM file
- Calls `run_pipeline`
- At end, prints summary using `rich`: repo URL, PR URL, quality report highlights, agent trace summary

Commit: "orchestrator and main entry point"

**Checkpoint:** `uv run main.py example/mock-mom.md` runs the whole pipeline.

## Phase 8: Polish and record (varies)

- Run the pipeline end-to-end at least twice to verify it's reliable
- Record the final demo run with OBS
- Record any moments worth capturing (Claude Code interventions, intermediate testing)
- Write `reflections.md` — what worked, what didn't, what's next
- Update `README.md` with final state and instructions

Commit: "final demo polish"

## Time budget

- Phase 0: 15 min
- Phase 1: 20 min
- Phase 2: 60 min
- Phase 3: 45 min
- Phase 4: 45 min
- Phase 5: 75 min
- Phase 6: 30 min
- Phase 7: 30 min
- Phase 8: variable (60-120 min for recording + README)

Total build: ~5-6 hours. Plus recording and write-up: ~7-8 hours.

## When to ask Varun before proceeding

- A spec is genuinely ambiguous (not just "I want to assume")
- A pydantic model needs a field that isn't specified
- Claude produces consistently broken output despite retry logic
- A GitHub API call fails in a way that suggests permission issues
- The Coding Agent's first attempt at the ticket produces something obviously wrong

When to NOT ask:
- Naming a variable
- Formatting a docstring
- Choosing between two equivalent ways to write a loop

Use judgment.
