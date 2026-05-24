import json
import time
from typing import Any, TypeVar

import anthropic
from pydantic import ValidationError
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt

from agents._trace import timed_trace
from agents.config import ANTHROPIC_API_KEY, ANTHROPIC_MODEL
from agents.types import (
    DraftRequirementsDoc,
    PipelineHalted,
    ProjectState,
    RequirementsDoc,
)

console = Console()
AGENT_NAME = "mom-interviewer"

T = TypeVar("T")

# ---------------------------------------------------------------------------
# System prompts
# ---------------------------------------------------------------------------

DRAFT_SYSTEM = """\
You are extracting requirements from a client meeting transcript.

Return a JSON object with exactly these fields:

{
  "project_name": str,           // lowercase, hyphen-separated, valid GitHub repo name
  "one_line_summary": str,       // one sentence describing the project
  "target_users": [str],         // list of user types who will use this
  "core_features": [
    {
      "name": str,               // short feature name
      "description": str,        // what the feature does
      "user_value": str          // "so that [benefit to user]"
    }
  ],
  "non_functional_requirements": [str],  // e.g. "data stored locally", "no login required"
  "out_of_scope": [str],         // explicit non-goals mentioned in the meeting
  "open_questions": [str],       // ambiguities you noticed but could not resolve from the text
  "questions_for_human": [str]   // 0-3 high-leverage questions to ask before planning begins
}

Rules:
- Extract only what the transcript supports. Do not invent features.
- open_questions: record things that remain genuinely unclear after reading.
- questions_for_human: pick the 0-3 most important questions the planner needs answered.
  Each must be specific and answerable in one short sentence.
  Do NOT ask about effort, timeline, or budget — those are the planner's concern.
- Return only the JSON object. No markdown fences, no explanation.\
"""

FINAL_SYSTEM = """\
You are finalizing a requirements document after the human has answered clarifying questions.

You will receive a draft RequirementsDoc (JSON) and the human's answers. Incorporate the answers:
update any fields they affect, and remove resolved items from open_questions.

Return a JSON object with exactly these fields (same as draft, WITHOUT questions_for_human):

{
  "project_name": str,
  "one_line_summary": str,
  "target_users": [str],
  "core_features": [{"name": str, "description": str, "user_value": str}],
  "non_functional_requirements": [str],
  "out_of_scope": [str],
  "open_questions": [str]    // only items that remain genuinely unresolved
}

Return only the JSON object. No markdown fences, no explanation.\
"""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _strip_fences(text: str) -> str:
    """Remove markdown code fences if Claude wrapped the JSON in them."""
    text = text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        # Drop opening fence line and closing fence line
        inner = lines[1:-1] if lines[-1].strip() == "```" else lines[1:]
        text = "\n".join(inner).strip()
    return text


def _call_and_parse(
    client: anthropic.Anthropic,
    system: str,
    messages: list[dict],
    target_class: type[T],
) -> T:
    """Call Claude, parse the JSON response into target_class, retry once on failure."""
    last_exc: Exception | None = None
    for attempt in range(2):
        response = client.messages.create(
            model=ANTHROPIC_MODEL,
            max_tokens=4096,
            system=system,
            messages=messages,
        )
        raw = response.content[0].text
        text = _strip_fences(raw)
        try:
            data = json.loads(text)
            return target_class.model_validate(data)  # type: ignore[attr-defined]
        except (json.JSONDecodeError, ValidationError) as exc:
            last_exc = exc
            if attempt == 0:
                messages = [
                    *messages,
                    {"role": "assistant", "content": raw},
                    {
                        "role": "user",
                        "content": (
                            f"Your response failed validation with this error:\n\n{exc}\n\n"
                            "Fix the error and return only a valid JSON object, nothing else."
                        ),
                    },
                ]
    raise last_exc  # type: ignore[misc]


def _display_requirements(doc: RequirementsDoc) -> None:
    """Render the full RequirementsDoc to the terminal."""
    console.print()
    console.rule("[bold blue]Requirements Document[/bold blue]")
    console.print()

    # Project header
    console.print(
        Panel(
            f"[bold white]{doc.project_name}[/bold white]\n\n{doc.one_line_summary}",
            title="[bold blue]Project[/bold blue]",
            border_style="blue",
        )
    )

    # Target users
    console.print("\n[bold]Target Users[/bold]")
    for user in doc.target_users:
        console.print(f"  • {user}")

    # Core features — full detail
    console.print("\n[bold]Core Features[/bold]")
    for feature in doc.core_features:
        console.print(f"\n  [bold cyan]{feature.name}[/bold cyan]")
        console.print(f"    {feature.description}")
        console.print(f"    [dim italic]So that: {feature.user_value}[/dim italic]")

    # Non-functional requirements
    console.print("\n[bold]Non-Functional Requirements[/bold]")
    for nfr in doc.non_functional_requirements:
        console.print(f"  • {nfr}")

    # Out of scope
    console.print("\n[bold]Out of Scope[/bold]")
    for item in doc.out_of_scope:
        console.print(f"  • {item}")

    # Open questions — visually prominent
    console.print()
    if doc.open_questions:
        items = "\n".join(
            f"  [yellow bold]?[/yellow bold]  {q}" for q in doc.open_questions
        )
        console.print(
            Panel(
                items,
                title="[bold yellow]⚠  Open Questions — Review Before Proceeding[/bold yellow]",
                border_style="yellow",
            )
        )
    else:
        console.print(
            Panel(
                "[green]None — all questions resolved.[/green]",
                title="[bold green]Open Questions[/bold green]",
                border_style="green",
            )
        )
    console.print()


# ---------------------------------------------------------------------------
# Agent entry point
# ---------------------------------------------------------------------------

def run(state: ProjectState) -> ProjectState:
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    mom_text = state.mom_path.read_text(encoding="utf-8")
    console.print(
        f"\n[bold blue]MoM Interviewer[/bold blue] — reading [cyan]{state.mom_path.name}[/cyan]"
    )

    # --- First Claude call: extract draft ---
    first_messages = [
        {"role": "user", "content": f"Meeting transcript:\n\n{mom_text}"}
    ]
    draft_payload: dict = {}
    with timed_trace(AGENT_NAME, "draft", draft_payload):
        draft = _call_and_parse(client, DRAFT_SYSTEM, first_messages, DraftRequirementsDoc)
        draft_payload.update(draft.model_dump())

    console.print(
        f"[dim]Draft extracted. "
        f"{len(draft.core_features)} features, "
        f"{len(draft.questions_for_human)} clarifying question(s).[/dim]"
    )

    # --- Human clarifying questions ---
    answers: list[tuple[str, str]] = []
    if draft.questions_for_human:
        console.print(
            f"\n[bold yellow]Clarifying Questions "
            f"({len(draft.questions_for_human)})[/bold yellow]\n"
        )
        for question in draft.questions_for_human:
            answer = Prompt.ask(f"  [cyan]{question}[/cyan]")
            answers.append((question, answer))

    # --- Second Claude call: finalize ---
    qa_block = (
        "\n\n".join(f"Q: {q}\nA: {a}" for q, a in answers)
        if answers
        else "No clarifying questions were asked."
    )
    second_messages = [
        {
            "role": "user",
            "content": (
                f"Draft requirements:\n{draft.model_dump_json(indent=2)}\n\n"
                f"Human answers to clarifying questions:\n{qa_block}"
            ),
        }
    ]
    final_payload: dict = {}
    with timed_trace(AGENT_NAME, "final", final_payload):
        final_doc = _call_and_parse(client, FINAL_SYSTEM, second_messages, RequirementsDoc)
        final_payload.update(final_doc.model_dump())

    # --- Display full doc and get confirmation ---
    _display_requirements(final_doc)

    confirm = Prompt.ask(
        "[bold]Proceed with these requirements?[/bold] ([green]y[/green]/[red]n[/red])"
    )
    if confirm.strip().lower() != "y":
        raise PipelineHalted("User did not confirm requirements")

    state.requirements = final_doc
    return state
