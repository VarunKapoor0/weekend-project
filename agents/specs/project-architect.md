# Agent: Project Architect

## Role

Take a `RequirementsDoc` and produce a `ProjectPlan`: tech stack choice + ordered ticket backlog with effort estimates and dependencies.

## Input

`state.requirements: RequirementsDoc`

## Output

```python
class ProjectPlan(BaseModel):
    tech_stack: TechStack
    tickets: list[Ticket]
    estimated_total_hours: int       # sum of ticket efforts
    architecture_summary: str         # 3-5 sentences

class TechStack(BaseModel):
    language: str                    # "Python", "JavaScript", etc.
    backend_framework: str | None    # "Flask", "FastAPI", None
    frontend: str                    # "HTML+Tailwind CDN+vanilla JS", or "CustomTkinter", etc.
    storage: str                     # "JSON file", "SQLite", etc.
    rationale: str                   # why this stack for this project

class Ticket(BaseModel):
    id: str                          # "T001", "T002", ...
    title: str                       # imperative voice: "Implement add-todo endpoint"
    description: str                 # what done looks like, 1-3 sentences
    acceptance_criteria: list[str]   # testable bullet points
    effort_hours: int                # 1-8 inclusive
    priority: Literal["high", "medium", "low"]
    depends_on: list[str]            # other ticket IDs
```

## Pattern

Single Claude call with a strongly typed output. No human-in-the-loop for this agent — the architect produces, the human can reject the whole plan via the next checkpoint.

System prompt highlights:

- "You are an engineering architect translating requirements into a buildable backlog."
- "Pick a simple, appropriate tech stack. Bias toward boring, well-understood choices."
- "For a web app: HTML + Tailwind CDN + vanilla JS + Flask is the default. Justify deviations."
- "Tickets are 1-8 hours of focused work. Anything bigger gets split."
- "First ticket should be 'project scaffolding' — set up the structure and a hello-world version. Subsequent tickets build features incrementally on top."
- "Dependencies must be acyclic. The first ticket has no dependencies."
- "Output must match the JSON schema exactly."

## Tech stack decision

For this demo, the system is building a fancy GUI todo app. The Architect should arrive at:

- Language: Python
- Backend: Flask
- Frontend: HTML + Tailwind CDN + vanilla JS (no build step)
- Storage: JSON file (no DB for simplicity)

The Architect MIGHT deviate. That's fine. If the Architect picks something defensible (e.g., SQLite for storage), accept it. If it picks something silly (e.g., a Rust backend), the human can reject the plan.

## Ticket roster (target shape)

A todo app should produce roughly:

- T001: Project scaffolding — Flask app skeleton, static file serving, JSON storage helper (3-4 hours)
- T002: Render todo list UI — Tailwind-styled list, server returns existing todos (2-3 hours)
- T003: Add new todo — form with input, POST endpoint, persist to JSON (2-3 hours)
- T004: Mark todo complete — checkbox, PATCH endpoint, visual state change (2-3 hours)
- T005: Delete todo — button, DELETE endpoint, optimistic UI update (2-3 hours)
- T006: Categories / tags — multi-select per todo, filter UI (3-5 hours)
- T007: Polish — empty state, animations, keyboard shortcuts (2-4 hours)

The Architect doesn't have to produce these exact tickets, but the rough scope should be similar. Total around 16-25 hours of work — realistic for "a fancy todo app."

## Error handling

- Invalid JSON: retry once with error
- Validation fails: retry once with the validation error message
- Architect produces a cyclic dependency graph: raise `PipelineHalted` with the cycle described

## Trace logging

One entry: `agent="project-architect", phase="plan"`, payload contains the full ProjectPlan.

## What this agent does NOT do

- Does not write code
- Does not create GitHub resources
- Does not ask the human anything
- Does not produce tickets bigger than 8 hours
