from pathlib import Path

from rich.console import Console
from rich.panel import Panel

from agents import coding_agent, mom_interviewer, project_architect, quality_analyst, repo_bootstrapper
from agents.types import PipelineHalted, ProjectState

console = Console()


def run_pipeline(mom_path: Path) -> ProjectState:
    state = ProjectState(mom_path=mom_path)

    try:
        state = mom_interviewer.run(state)
        state = project_architect.run(state)
        state = repo_bootstrapper.run(state)
        state = coding_agent.run(state)
        state = quality_analyst.run(state)
    except PipelineHalted as exc:
        console.print(
            Panel(
                str(exc),
                title="[bold red]Pipeline Halted[/bold red]",
                border_style="red",
            )
        )
        raise

    return state
