import anthropic
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from agents._llm import call_and_parse
from agents._trace import timed_trace
from agents.config import ANTHROPIC_API_KEY
from agents.types import PipelineHalted, ProjectPlan, ProjectState, Ticket

console = Console()
AGENT_NAME = "project-architect"

# ---------------------------------------------------------------------------
# System prompt
# ---------------------------------------------------------------------------

ARCHITECT_SYSTEM = """\
You are an engineering architect translating a requirements document into a buildable ticket backlog.

Return a JSON object with exactly these fields:

{
  "tech_stack": {
    "language": str,               // e.g. "Python"
    "backend_framework": str|null, // e.g. "Flask", or null for static-only projects
    "frontend": str,               // e.g. "HTML + Tailwind CDN + vanilla JS"
    "storage": str,                // e.g. "JSON file (server-side)"
    "rationale": str               // why this stack fits the project
  },
  "tickets": [
    {
      "id": str,                   // "T001", "T002", ... sequential
      "title": str,                // imperative voice, one line
      "description": str,          // what done looks like, 1-3 sentences
      "acceptance_criteria": [str],// specific, testable bullet points
      "effort_hours": int,         // 1-8 inclusive — split anything larger
      "priority": str,             // exactly one of: "high", "medium", "low"
      "depends_on": [str]          // ticket IDs this must wait for, [] if none
    }
  ],
  "estimated_total_hours": int,    // must equal the sum of all effort_hours
  "architecture_summary": str      // 3-5 sentences describing the overall system
}

Stack defaults (deviate only when requirements clearly demand it — justify in rationale):
- Language: Python
- Backend: Flask
- Frontend: HTML + Tailwind CDN + vanilla JS (no build step)
- Storage: JSON file stored server-side

Ticket rules:
- T001 must be a minimal but visibly working version. It includes the project setup AND one core feature working end-to-end. Not just a hello-world or empty file structure. For a web app: the page should already render and at least one form/action should work. For a CLI: the tool should run and handle at least one real command. Subsequent tickets add features on top. depends_on must be [].
- Every ticket is 1-8 hours. Split anything that would be larger.
- Dependencies must be acyclic. Each ticket may only depend on tickets with lower IDs.
- All IDs referenced in depends_on must exist in the tickets list.
- estimated_total_hours must exactly equal the sum of all ticket effort_hours.

Return only the JSON object. No markdown fences, no explanation.\
"""


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def _validate_dependencies(tickets: list[Ticket]) -> None:
    """Check that all depends_on refs exist and the graph is acyclic."""
    ids = {t.id for t in tickets}

    # Missing reference check
    for ticket in tickets:
        for dep in ticket.depends_on:
            if dep not in ids:
                raise PipelineHalted(
                    f"Ticket {ticket.id} references unknown dependency {dep!r} — "
                    f"not found in plan. Known IDs: {sorted(ids)}"
                )

    # Cycle detection via DFS with three-colour marking
    adjacency = {t.id: list(t.depends_on) for t in tickets}
    color = {t.id: 0 for t in tickets}  # 0=unvisited, 1=in-path, 2=done

    def dfs(node: str, path: list[str]) -> None:
        color[node] = 1
        for dep in adjacency[node]:
            if color[dep] == 1:
                cycle_start = path.index(dep)
                cycle = " → ".join(path[cycle_start:] + [dep])
                raise PipelineHalted(f"Cyclic dependency detected: {cycle}")
            if color[dep] == 0:
                dfs(dep, path + [dep])
        color[node] = 2

    for ticket in tickets:
        if color[ticket.id] == 0:
            dfs(ticket.id, [ticket.id])


# ---------------------------------------------------------------------------
# Display
# ---------------------------------------------------------------------------

PRIORITY_STYLE = {"high": "bold red", "medium": "bold yellow", "low": "green"}


def _display_plan(plan: ProjectPlan) -> None:
    console.print()
    console.rule("[bold blue]Project Plan[/bold blue]")
    console.print()

    # Tech stack panel
    ts = plan.tech_stack
    stack_lines = [
        f"[bold]Language:[/bold]  {ts.language}",
        f"[bold]Backend:[/bold]   {ts.backend_framework or 'none'}",
        f"[bold]Frontend:[/bold]  {ts.frontend}",
        f"[bold]Storage:[/bold]   {ts.storage}",
        f"\n[dim]{ts.rationale}[/dim]",
    ]
    console.print(
        Panel("\n".join(stack_lines), title="[bold blue]Tech Stack[/bold blue]", border_style="blue")
    )

    # Architecture summary
    console.print()
    console.print(Panel(plan.architecture_summary, title="[bold]Architecture Summary[/bold]", border_style="dim"))

    # Ticket table
    console.print()
    table = Table(
        show_header=True,
        header_style="bold",
        border_style="dim",
        show_lines=True,
    )
    table.add_column("ID", style="cyan", no_wrap=True, width=6)
    table.add_column("Pri", no_wrap=True, width=6)
    table.add_column("Title", min_width=30)
    table.add_column("Hrs", justify="right", no_wrap=True, width=4)
    table.add_column("Depends On", no_wrap=True, width=14)

    for t in plan.tickets:
        pri_style = PRIORITY_STYLE.get(t.priority, "")
        table.add_row(
            t.id,
            f"[{pri_style}]{t.priority}[/{pri_style}]",
            t.title,
            str(t.effort_hours),
            ", ".join(t.depends_on) if t.depends_on else "—",
        )

    console.print(table)
    console.print(
        f"  [bold]Total estimated effort:[/bold] {plan.estimated_total_hours} hours "
        f"across {len(plan.tickets)} tickets\n"
    )


# ---------------------------------------------------------------------------
# Agent entry point
# ---------------------------------------------------------------------------

def run(state: ProjectState) -> ProjectState:
    assert state.requirements is not None, "requirements must be set before project architect runs"

    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    console.print("\n[bold blue]Project Architect[/bold blue] — planning tickets")

    messages = [
        {
            "role": "user",
            "content": (
                "Requirements document:\n\n"
                + state.requirements.model_dump_json(indent=2)
            ),
        }
    ]

    plan_payload: dict = {}
    with timed_trace(AGENT_NAME, "plan", plan_payload):
        plan = call_and_parse(client, ARCHITECT_SYSTEM, messages, ProjectPlan)
        plan_payload.update(plan.model_dump())

    _validate_dependencies(plan.tickets)

    _display_plan(plan)

    state.plan = plan
    return state
