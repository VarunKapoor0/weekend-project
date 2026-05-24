# Agentic Pipeline — MoM to Working Code

A multi-agent system that takes a client meeting transcript and produces a real GitHub repo with a working first feature shipped via PR.

Built in one weekend using Claude Code. The build itself is part of the demonstration — see `recordings/` for the screen-capture story.

## What it does

```
   Meeting minutes (markdown)
            ↓
    [1] MoM Interviewer    →  Structured requirements (with human confirmation)
            ↓
    [2] Project Architect  →  Tech stack + ticket backlog with effort estimates
            ↓
    [3] Repo Bootstrapper  →  Real GitHub repo + labels + issues
            ↓
    [4] Coding Agent       →  First ticket implemented + PR opened
            ↓
    [5] Quality Analyst    →  Structured review report

   Output: a real, public GitHub repo with a feature already shipped.
```

Run `uv run main.py example/mock-mom.md` and watch the system go from a meeting transcript to a real codebase in ~5-10 minutes.

## Why this matters

In 2026, "build a small app" is increasingly a coordination problem, not a coding problem. The hard parts are no longer "write the function." The hard parts are:

- Translating fuzzy human requirements into concrete tickets
- Setting up the project infrastructure (repo, issues, conventions)
- Picking the right starting point
- Verifying the work actually meets the spec

This system delegates each of those to a specialist agent. The result isn't an autonomous developer; it's an engineering team where each role is an agent with focused responsibilities. The human is in the loop where it matters (confirming requirements, reviewing the final output) and out of the loop where it doesn't (creating repo labels, writing boilerplate).

## Architecture

See `ARCHITECTURE.md` for the full design.

5 agents. Plain Python orchestration. No frameworks. Each agent has a focused tool set (principle of least privilege). All inter-agent communication is via typed pydantic models. Every Claude API call is logged to a structured trace.

## How it was built

See `BUILD_PLAN.md` for the build sequence used.

The build itself was done with Claude Code as the implementation partner. The artifacts of that process:

- `CLAUDE.md` — context file Claude Code reads on startup
- `agents/specs/*.md` — per-agent specifications, given to Claude Code as the implementation target
- Frequent commits at each working state (see `git log`)

`reflections.md` covers what went well, what didn't, and what I'd do differently.

## Tech stack

- Python 3.14 (or 3.12 if 3.14 causes dependency issues)
- `anthropic` SDK directly (Claude Sonnet 4.5)
- `pydantic` v2 for all structured types
- `requests` for GitHub API
- `rich` for terminal output
- `uv` for package management

No frameworks (no LangChain, LangGraph, CrewAI, AutoGen). The orchestration is plain Python functions calling each other.

## Running it

Prereqs:

```bash
# Anthropic API key
export ANTHROPIC_API_KEY="sk-ant-..."

# GitHub Personal Access Token with: Contents, Issues, Pull requests, Administration, Metadata
export GITHUB_TOKEN="github_pat_..."
```

Run:

```bash
uv run main.py example/mock-mom.md
```

The pipeline will:
1. Extract requirements from the MoM, asking 1-3 clarifying questions
2. Produce a backlog and ask you to confirm
3. Create a public repo under your GitHub account
4. Implement the first ticket and open a PR
5. Generate a quality report

Total runtime: 5-15 minutes depending on Claude latency and how many clarifying questions are asked.

## Output artifacts

After a successful run:

- A real public GitHub repo, named after the project (e.g., `fancy-todo-app`)
- 6-7 issues with priority and status labels
- 1 open PR with real working code
- `trace.jsonl` — full structured log of every agent's actions
- Terminal output with summary

## Future extensions

The natural next phases, in order of likely impact:

1. **Test Agent + sandboxed code execution.** Generate tests from acceptance criteria and run them in a sandboxed environment. Quality Analyst's verdict becomes evidence-backed rather than diff-reasoned.

2. **Multi-ticket execution loop.** The current Coding Agent ships one ticket. Loop the Coding Agent → Quality Analyst cycle until the backlog is drained or the budget runs out.

3. **Progress Strategist agent.** Reviews completed work, remaining backlog, and time/budget consumed. Recommends "ship now / continue / cut scope." Essential for any pipeline running longer than one ticket.

4. **Memory across runs.** Stateful pipeline that can resume work on an existing project, with context from previous runs.

5. **Self-correction loops.** When Quality Analyst returns "needs-revision," route back to Coding Agent with the specific concerns rather than reporting and stopping.

6. **Cost and token awareness.** Track resource use across the pipeline. Stop or cut scope when a ceiling is hit.

## What's in this folder

```
weekend-project/
├── README.md              ← you are here
├── ARCHITECTURE.md        ← 5-agent design
├── BUILD_PLAN.md          ← step-by-step build order
├── CLAUDE.md              ← context for Claude Code
├── reflections.md         ← what I learned (post-build)
├── agents/
│   ├── specs/             ← per-agent specifications
│   ├── types.py           ← shared pydantic models
│   ├── config.py          ← configuration
│   ├── _trace.py          ← structured trace logging
│   ├── mom_interviewer.py
│   ├── project_architect.py
│   ├── repo_bootstrapper.py
│   ├── coding_agent.py
│   └── quality_analyst.py
├── example/
│   └── mock-mom.md        ← sample meeting transcript
├── recordings/            ← video clips from the build process
├── orchestrator.py        ← pipeline coordinator
└── main.py                ← entry point
```

## License

MIT. Built by Varun Kapoor.
