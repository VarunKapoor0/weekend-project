# Project Context — Read This First

You are helping Varun build a multi-agent system that demonstrates end-to-end agentic project delivery: from meeting minutes → requirements → repo → working code.

**Read these files before writing any code:**

1. `ARCHITECTURE.md` — the 5-agent design and data flow
2. `BUILD_PLAN.md` — step-by-step build order
3. `agents/specs/*.md` — the spec for each agent
4. `example/mock-mom.md` — the example input the system runs against

After reading, summarize back what you understand. Do not write code until Varun confirms your understanding.

## Tech stack (LOCKED — do not deviate without asking)

- **Python 3.11+** (Python 3.14 is installed; if any package breaks, we'll handle it case-by-case)
- **`uv`** for environment and dependencies — install it with the official Astral installer if not present. Use `uv init`, `uv add`, `uv run`.
- **Direct Anthropic SDK** (`anthropic` package). Default model: `claude-sonnet-4-5`. Configure in `agents/config.py`.
- **`pydantic` v2** for all inter-agent message types and structured outputs
- **`requests`** for GitHub API. No PyGithub. We want the API calls visible.
- **`rich`** for terminal output formatting (the agent traces should be readable)
- **NO frameworks**: no LangChain, no LangGraph, no CrewAI, no AutoGen. Write orchestration as plain Python functions. This is intentional and part of the demonstration.

## Architectural principles (do not violate)

### 1. Each agent has a focused role and a focused tool set

The MoM Interviewer cannot touch GitHub. The Repo Bootstrapper cannot read files. The Quality Analyst has no tools — it only reasons over reports it receives. Principle of least privilege per agent. If you find yourself giving an agent extra tools "just in case", stop.

### 2. Inter-agent messages are typed pydantic models

No raw strings between agents. Every agent has a typed input and a typed output. Validation errors propagate; we do not catch and swallow.

### 3. The Orchestrator is dumb

It routes and dispatches. It does not analyze, summarize, or interpret. All thinking happens in specialists. If you find yourself adding logic to the orchestrator beyond routing and state management, that logic belongs in a specialist.

### 4. State flows explicitly

There is a `ProjectState` object that gets passed through the pipeline. Each agent receives it, produces its addition, and returns the updated state. No global state. No hidden mutation.

### 5. Every Claude call is visible

Log inputs and outputs of every agent's LLM call to a structured trace file. The trace is part of the demo deliverable — viewers should be able to see what each agent did.

## Naming and structure

- Folder names: `kebab-case` if multi-word
- Python modules: `snake_case`
- Pydantic models: `PascalCase`
- Functions: `snake_case`
- Constants: `SCREAMING_SNAKE_CASE`
- One file per agent in `agents/`
- Shared types in `agents/types.py`
- Orchestrator in `orchestrator.py` at project root
- Entry point: `main.py` at project root

## What NOT to do

- Do not use any agent framework (LangChain, LangGraph, CrewAI, AutoGen, etc.)
- Do not store global state — pass `ProjectState` explicitly
- Do not let one agent reach for another's tools
- Do not silently catch and ignore errors — let them propagate or handle them visibly
- Do not bundle multiple agents into one Claude call to "save tokens"
- Do not implement features that aren't in the current agent's spec
- Do not add tests beyond what's specified — we have time for one happy-path integration test, no more

## How to work with Varun

- He spec'd the system, you implement
- When uncertain, ask before guessing
- When the spec is ambiguous, flag it — don't fill in with assumptions
- He may interrupt with redirects; treat those as architectural decisions, not corrections
- Commit frequently — every working agent should be its own commit

## Demo deliverable

When the pipeline runs end-to-end:

1. Reads `example/mock-mom.md`
2. MoM Interviewer produces structured requirements (with a brief human-confirmation step)
3. Project Architect produces tickets with estimates
4. Repo Bootstrapper creates a real public GitHub repo under `VarunKapoor0`, populates issues
5. Coding Agent picks the first ticket, implements it, commits and pushes
6. Quality Analyst reviews the implementation, produces a structured report
7. Pipeline prints a final summary showing the full agent trace

The repo URL at the end is the artifact. Anyone can click it and verify the system did real work.
