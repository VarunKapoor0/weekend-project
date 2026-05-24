import sys
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.rule import Rule

from agents.types import PipelineHalted
from orchestrator import run_pipeline

console = Console()

ASSESSMENT_STYLE = {
    "ship":               ("green",  "✓  SHIP"),
    "ship-with-followup": ("yellow", "⚠  SHIP WITH FOLLOWUP"),
    "needs-revision":     ("red",    "✗  NEEDS REVISION"),
}


def _print_summary(state) -> None:
    console.print()
    console.print(Rule("[bold blue]Pipeline Complete[/bold blue]"))
    console.print()

    req = state.requirements
    repo = state.repo
    pr = state.first_pr
    qr = state.quality_report

    lines: list[str] = []

    if req:
        lines.append(f"[bold]Project:[/bold]  {req.project_name}")
        lines.append(f"[bold]Summary:[/bold]  {req.one_line_summary}")

    if repo:
        lines.append(f"[bold]Repo:[/bold]     [cyan]{repo.url}[/cyan]")

    if pr:
        lines.append(f"[bold]PR:[/bold]       [cyan]{pr.url}[/cyan]")

    if qr:
        style, label = ASSESSMENT_STYLE.get(
            qr.overall_assessment, ("white", qr.overall_assessment.upper())
        )
        lines.append(
            f"[bold]Quality:[/bold]  [{style}]{label}[/{style}] — {qr.rationale}"
        )

    lines.append(f"[bold]Trace:[/bold]    trace.jsonl")

    console.print(Panel("\n".join(lines), title="[bold]Summary[/bold]", border_style="blue"))
    console.print()


def main() -> None:
    if len(sys.argv) < 2:
        console.print("[red]Usage: uv run main.py <path-to-mom-file>[/red]")
        sys.exit(1)

    mom_path = Path(sys.argv[1])
    if not mom_path.exists():
        console.print(f"[red]File not found: {mom_path}[/red]")
        sys.exit(1)

    try:
        state = run_pipeline(mom_path)
    except PipelineHalted:
        sys.exit(1)

    _print_summary(state)


if __name__ == "__main__":
    main()
