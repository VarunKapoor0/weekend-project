import time

import anthropic
import requests
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from agents._llm import call_and_parse
from agents._trace import log_trace
from agents.config import ANTHROPIC_API_KEY, GITHUB_API_BASE, GITHUB_HEADERS
from agents.types import PipelineHalted, ProjectState, QualityReport

console = Console()
AGENT_NAME = "quality-analyst"

DIFF_SIZE_LIMIT = 50_000

ASSESSMENT_STYLE = {
    "ship":              ("green",  "✓  SHIP"),
    "ship-with-followup": ("yellow", "⚠  SHIP WITH FOLLOWUP"),
    "needs-revision":    ("red",    "✗  NEEDS REVISION"),
}

# ---------------------------------------------------------------------------
# System prompt
# ---------------------------------------------------------------------------

QA_SYSTEM = """\
You are a senior code reviewer. You are reviewing a pull request that claims to implement \
a specific ticket. Your job is to assess whether it actually does what it claims.

Return a JSON object with exactly these fields:

{
  "ticket_id": str,
  "pr_number": int,
  "meets_acceptance_criteria": {criterion_text: bool},
  "code_quality_notes": [str],
  "security_concerns": [str],
  "suggestions_for_next_pr": [str],
  "overall_assessment": str,
  "rationale": str
}

Assessment rules:
- meets_acceptance_criteria: key is the exact criterion text, value is true/false.
  Be strict — a criterion is met only if the code demonstrably implements it.
  A form with no handler is false. A write that only happens in JS state is false.
- code_quality_notes: issues that affect correctness or maintainability. Not formatting or naming style.
- security_concerns: specific and named — cite the variable or line, not a vague category.
  (e.g. "user input in `task_name` is written to HTML without escaping — XSS risk")
- suggestions_for_next_pr: 2-5 specific, actionable items for follow-up work.
- overall_assessment: exactly one of "ship", "ship-with-followup", "needs-revision".
  "ship" only if all criteria are true and no serious concerns exist.
  "ship-with-followup" if all criteria are true but real concerns need follow-up.
  "needs-revision" if any criterion is false.
- rationale: 2-3 sentences citing specific evidence from the diff.

Return only the JSON object. No markdown fences, no explanation.\
"""


# ---------------------------------------------------------------------------
# Diff fetching
# ---------------------------------------------------------------------------

def _fetch_diff(owner: str, name: str, pr_number: int) -> tuple[str, int, bool]:
    """Fetch and assemble the PR diff. Returns (diff_text, num_files, truncated)."""
    response = requests.get(
        f"{GITHUB_API_BASE}/repos/{owner}/{name}/pulls/{pr_number}/files",
        headers=GITHUB_HEADERS,
    )
    if not response.ok:
        raise PipelineHalted(
            f"Failed to fetch PR diff: HTTP {response.status_code}\n{response.text}"
        )

    files = response.json()
    parts: list[str] = []
    for f in files:
        patch = f.get("patch")
        if patch:
            parts.append(f"--- {f['filename']} ({f['status']}) ---\n{patch}")

    assembled = "\n\n".join(parts)
    truncated = len(assembled) > DIFF_SIZE_LIMIT
    if truncated:
        assembled = (
            assembled[:DIFF_SIZE_LIMIT]
            + "\n\n[TRUNCATED: diff exceeded 50,000 characters — review may be incomplete]"
        )

    return assembled, len(files), truncated


# ---------------------------------------------------------------------------
# Display
# ---------------------------------------------------------------------------

def _display_report(report: QualityReport) -> None:
    console.print()
    console.rule("[bold blue]Quality Report[/bold blue]")
    console.print()

    # Overall assessment — first, coloured panel with rationale
    style, label = ASSESSMENT_STYLE.get(
        report.overall_assessment, ("white", report.overall_assessment.upper())
    )
    console.print(
        Panel(
            f"[bold {style}]{label}[/bold {style}]\n\n{report.rationale}",
            title="[bold]Overall Assessment[/bold]",
            border_style=style,
        )
    )
    console.print()

    # Acceptance criteria table
    table = Table(show_header=True, header_style="bold", border_style="dim", show_lines=True)
    table.add_column("Criterion", min_width=40)
    table.add_column("Met?", justify="center", width=6)

    for criterion, met in report.meets_acceptance_criteria.items():
        mark = "[green]✓[/green]" if met else "[red]✗[/red]"
        row_style = "" if met else "red"
        table.add_row(criterion, mark, style=row_style)

    console.print(table)
    console.print()

    # Code quality notes
    if report.code_quality_notes:
        console.print("[bold]Code Quality Notes[/bold]")
        for note in report.code_quality_notes:
            console.print(f"  • {note}")
        console.print()

    # Security concerns
    if report.security_concerns:
        items = "\n".join(f"  [yellow bold]![/yellow bold]  {c}" for c in report.security_concerns)
        console.print(
            Panel(items, title="[bold yellow]⚠  Security Concerns[/bold yellow]", border_style="yellow")
        )
    else:
        console.print("[green]✓ No security concerns.[/green]")
    console.print()

    # Suggestions
    if report.suggestions_for_next_pr:
        console.print("[bold]Suggestions for Next PR[/bold]")
        for i, suggestion in enumerate(report.suggestions_for_next_pr, 1):
            console.print(f"  {i}. {suggestion}")
    console.print()


# ---------------------------------------------------------------------------
# Agent entry point
# ---------------------------------------------------------------------------

def run(state: ProjectState) -> ProjectState:
    assert state.first_pr is not None, "first_pr must be set before quality analyst runs"
    assert state.plan is not None, "plan must be set"
    assert state.repo is not None, "repo must be set"

    pr = state.first_pr
    repo = state.repo
    ticket = next(t for t in state.plan.tickets if t.id == pr.ticket_id)

    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    console.print("\n[bold blue]Quality Analyst[/bold blue] — reviewing PR")

    # --- Fetch diff ---
    t0 = time.monotonic()
    diff_text, num_files, truncated = _fetch_diff(repo.owner, repo.name, pr.number)
    log_trace(
        AGENT_NAME, "diff-fetched",
        {
            "pr_number": pr.number,
            "num_files": num_files,
            "total_chars": len(diff_text),
            "truncated": truncated,
        },
        duration_ms=int((time.monotonic() - t0) * 1000),
    )
    console.print(
        f"  [dim]Diff: {num_files} file(s), {len(diff_text):,} chars"
        + (" [TRUNCATED]" if truncated else "") + "[/dim]"
    )

    # --- Build user message ---
    criteria_lines = "\n".join(f"- {c}" for c in ticket.acceptance_criteria)
    user_message = (
        f"Ticket: {ticket.id} — {ticket.title}\n\n"
        f"Description:\n{ticket.description}\n\n"
        f"Acceptance Criteria (assess each one):\n{criteria_lines}\n\n"
        f"PR #{pr.number} diff:\n\n{diff_text}"
    )

    # --- Claude call ---
    console.print("  Calling Claude for review...")
    t0 = time.monotonic()
    report = call_and_parse(
        client,
        QA_SYSTEM,
        [{"role": "user", "content": user_message}],
        QualityReport,
    )
    log_trace(
        AGENT_NAME, "report",
        report.model_dump(),
        duration_ms=int((time.monotonic() - t0) * 1000),
    )

    # --- Display ---
    _display_report(report)

    state.quality_report = report
    return state
