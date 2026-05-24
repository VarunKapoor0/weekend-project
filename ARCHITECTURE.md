# Architecture — 5-Agent Pipeline

A multi-agent system that turns a client meeting into a working software project.

## High-level flow

```
   mock-mom.md (input)
        │
        ▼
┌───────────────────┐
│  Orchestrator     │  ← dumb router. Holds ProjectState. Dispatches in order.
└────────┬──────────┘
         │
         ▼
┌─────────────────────┐
│ 1. MoM Interviewer  │  Reads MoM → asks clarifying questions → produces RequirementsDoc
└────────┬────────────┘   Tools: none (pure reasoning, human-in-the-loop)
         │
         ▼
┌─────────────────────┐
│ 2. Project Architect│  Reads Requirements → produces ProjectPlan (stack + tickets + estimates)
└────────┬────────────┘   Tools: none
         │
         ▼
┌─────────────────────┐
│ 3. Repo Bootstrapper│  Reads ProjectPlan → creates GitHub repo, issues, labels
└────────┬────────────┘   Tools: GitHub API (create_repo, create_issue, add_label)
         │
         ▼
┌─────────────────────┐
│ 4. Coding Agent     │  Reads Ticket #1 → writes code → commits → opens PR
└────────┬────────────┘   Tools: file system, git, GitHub API (create_pr)
         │
         ▼
┌─────────────────────┐
│ 5. Quality Analyst  │  Reads PR diff + ticket spec → produces QualityReport
└────────┬────────────┘   Tools: GitHub API (get_pr_diff)
         │
         ▼
   Final summary printed to terminal
   + agent trace logged to trace.jsonl
   + repo URL surfaced
```

## ProjectState (the thing that flows through the pipeline)

Defined in `agents/types.py`. Conceptually:

```python
class ProjectState(BaseModel):
    # Filled by orchestrator at start
    mom_path: Path
    
    # Filled by MoM Interviewer
    requirements: RequirementsDoc | None
    
    # Filled by Project Architect
    plan: ProjectPlan | None
    
    # Filled by Repo Bootstrapper
    repo: RepoInfo | None    # owner, name, url, issue_numbers[]
    
    # Filled by Coding Agent
    first_pr: PRInfo | None   # number, url, branch, files_changed[]
    
    # Filled by Quality Analyst
    quality_report: QualityReport | None
    
    # Filled at every step
    trace: list[TraceEvent]  # what each agent did
```

Each agent receives the current `ProjectState`, adds its piece, returns it.

## Per-agent contracts

### 1. MoM Interviewer

**Input:** path to MoM markdown file
**Output:** `RequirementsDoc` (structured)
**Tools:** none
**Pattern:** Read MoM → call Claude with extraction prompt → produce draft requirements → ask up to 3 clarifying questions to human via CLI → incorporate answers → produce final RequirementsDoc

Human-in-the-loop is mandatory for this agent. The whole demo's premise is that the AI works WITH a human, not in place of them.

### 2. Project Architect

**Input:** `RequirementsDoc`
**Output:** `ProjectPlan` (tech stack choice + ticket list with effort estimates and dependencies)
**Tools:** none
**Pattern:** Single Claude call with strong system prompt about producing realistic, actionable tickets. Output must be valid pydantic; we retry on validation failure with the error included in the retry prompt.

Tickets must include:
- title (one line, imperative voice)
- description (what done looks like)
- acceptance_criteria (testable list)
- effort_hours (1-8 range, no epics)
- depends_on (list of other ticket IDs, may be empty)
- priority (one of: high, medium, low)

### 3. Repo Bootstrapper

**Input:** `ProjectPlan`
**Output:** `RepoInfo` (repo created, issues created)
**Tools:** GitHub API
**Pattern:** Deterministic execution, no Claude call needed. This agent is glue — it takes the structured plan and makes real GitHub resources. The "agentic" part is that the Architect produced the plan; this agent is the executor.

Creates:
- Public repo named after the project
- README.md with project description from RequirementsDoc
- Labels: priority/high, priority/medium, priority/low, status/todo, status/in-progress, status/done
- One issue per ticket, with priority label and status/todo

### 4. Coding Agent

**Input:** `ProjectState` (specifically: `plan`, `repo`, picks first ticket from `plan.tickets`)
**Output:** `PRInfo`
**Tools:** local file system (read/write), git (commit/push), GitHub API (create PR, comment on issue)
**Pattern:** This is the hardest agent. The minimum viable approach:

1. Clone the repo locally into `.workspace/<repo-name>/`
2. Create a branch `feat/<ticket-id>-<slugified-title>`
3. Call Claude with: ticket spec + relevant existing files (initially just README) + system prompt to "implement this ticket". Iterate up to 3 times if validation/build fails.
4. Claude returns a list of file modifications (full file contents, not diffs)
5. Apply modifications, run any obvious sanity check (e.g., python parses), commit, push
6. Open PR linking to the issue, change issue label to status/in-progress

**Important: the Coding Agent only does the FIRST ticket.** Picking which ticket is the first one is the Project Architect's job (the one with no dependencies and highest priority).

### 5. Quality Analyst

**Input:** `PRInfo`, original `ticket` (for acceptance criteria)
**Output:** `QualityReport`
**Tools:** GitHub API (read PR diff)
**Pattern:** Single Claude call. Reads the PR diff and the original ticket. Produces structured report:

- meets_acceptance_criteria: dict[criterion: str, bool]
- code_quality_notes: list[str]
- security_concerns: list[str]
- suggestions_for_next_pr: list[str]
- overall_assessment: one of [ship, ship-with-followup, needs-revision]

This agent has no decision authority — it just reports. The orchestrator/human decides what to do with the report.

## Trace logging

Every agent call writes to `trace.jsonl` at the project root. Each entry:

```json
{
  "timestamp": "...",
  "agent": "mom-interviewer",
  "phase": "request",  // or "response"
  "payload": { ... },
  "duration_ms": 1234
}
```

This trace is the most important demo artifact. Viewers can see exactly what each agent did. We display a summarized version at the end of the pipeline run.

## Failure modes (handle these explicitly)

- Claude returns invalid JSON for a structured output → retry once with the error included
- GitHub API call fails → log error, surface to user, pipeline halts (do not silently continue)
- Coding Agent's implementation breaks Python parsing → retry once with the error included
- Human says "no" during MoM Interviewer's confirmation → pipeline halts gracefully
