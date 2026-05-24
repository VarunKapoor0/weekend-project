import base64
import time
from datetime import datetime, timezone

import requests
from rich.console import Console

from agents._trace import log_trace
from agents.config import GITHUB_API_BASE, GITHUB_HEADERS, GITHUB_OWNER
from agents.types import PipelineHalted, ProjectState, RepoInfo

console = Console()
AGENT_NAME = "repo-bootstrapper"

LABELS = [
    ("priority/high",    "d73a4a"),
    ("priority/medium",  "fbca04"),
    ("priority/low",     "0e8a16"),
    ("status/todo",      "c5def5"),
    ("status/in-progress", "1d76db"),
    ("status/done",      "0e8a16"),
]

MAX_NAME_ATTEMPTS = 5


# ---------------------------------------------------------------------------
# Low-level helpers
# ---------------------------------------------------------------------------

def _check(response: requests.Response, context: str) -> None:
    """Halt the pipeline on any unexpected API error."""
    if not response.ok:
        raise PipelineHalted(
            f"GitHub API error during {context}: "
            f"HTTP {response.status_code}\n{response.text}"
        )


def _b64(text: str) -> str:
    return base64.b64encode(text.encode()).decode()


# ---------------------------------------------------------------------------
# Step 1: Create repo (with name-collision retry)
# ---------------------------------------------------------------------------

def _create_repo(base_name: str, description: str) -> tuple[str, dict]:
    """Try to create the repo, appending -2/-3/... on 422. Returns (name, api_response)."""
    for i in range(MAX_NAME_ATTEMPTS):
        name = base_name if i == 0 else f"{base_name}-{i + 1}"
        response = requests.post(
            f"{GITHUB_API_BASE}/user/repos",
            headers=GITHUB_HEADERS,
            json={
                "name": name,
                "description": description,
                "private": False,
                "auto_init": True,
            },
        )
        if response.status_code == 422:
            console.print(f"  [yellow]Name {name!r} taken, trying next...[/yellow]")
            continue
        _check(response, f"create repo {name!r}")
        return name, response.json()
    raise PipelineHalted(
        f"Could not create repo after {MAX_NAME_ATTEMPTS} attempts — "
        f"all variants of {base_name!r} already exist."
    )


# ---------------------------------------------------------------------------
# Step 2: Update README
# ---------------------------------------------------------------------------

def _build_readme(requirements, plan, timestamp: str) -> str:
    title = requirements.project_name.replace("-", " ").title()
    lines = [
        f"# {title}",
        "",
        requirements.one_line_summary,
        "",
        "## Planned Features",
        "",
    ]
    for feature in requirements.core_features:
        lines.append(f"- **{feature.name}**: {feature.description}")
    lines += [
        "",
        "## Non-Functional Requirements",
        "",
    ]
    for nfr in requirements.non_functional_requirements:
        lines.append(f"- {nfr}")
    lines += [
        "",
        "## Tech Stack",
        "",
        f"- **Language:** {plan.tech_stack.language}",
        f"- **Backend:** {plan.tech_stack.backend_framework or 'none'}",
        f"- **Frontend:** {plan.tech_stack.frontend}",
        f"- **Storage:** {plan.tech_stack.storage}",
        "",
        "---",
        f"*Built by agentic pipeline — {timestamp}*",
    ]
    return "\n".join(lines)


def _update_readme(owner: str, name: str, requirements, plan, timestamp: str) -> None:
    # GET current file to retrieve its SHA
    get_resp = requests.get(
        f"{GITHUB_API_BASE}/repos/{owner}/{name}/contents/README.md",
        headers=GITHUB_HEADERS,
    )
    _check(get_resp, "get README sha")
    current_sha = get_resp.json()["sha"]

    content = _build_readme(requirements, plan, timestamp)
    put_resp = requests.put(
        f"{GITHUB_API_BASE}/repos/{owner}/{name}/contents/README.md",
        headers=GITHUB_HEADERS,
        json={
            "message": "docs: initialise README with project overview",
            "content": _b64(content),
            "sha": current_sha,
        },
    )
    _check(put_resp, "update README")


# ---------------------------------------------------------------------------
# Step 3: Create labels
# ---------------------------------------------------------------------------

def _create_labels(owner: str, name: str) -> list[str]:
    created = []
    for label_name, color in LABELS:
        response = requests.post(
            f"{GITHUB_API_BASE}/repos/{owner}/{name}/labels",
            headers=GITHUB_HEADERS,
            json={"name": label_name, "color": color},
        )
        _check(response, f"create label {label_name!r}")
        created.append(label_name)
        console.print(f"  [dim]  label {label_name}[/dim]")
        time.sleep(0.1)
    return created


# ---------------------------------------------------------------------------
# Step 4: Create issues
# ---------------------------------------------------------------------------

def _build_issue_body(ticket, issue_numbers: dict[str, int]) -> str:
    lines = [
        "## Description",
        "",
        ticket.description,
        "",
        "## Acceptance Criteria",
        "",
    ]
    for criterion in ticket.acceptance_criteria:
        lines.append(f"- [ ] {criterion}")
    lines += [
        "",
        "## Effort Estimate",
        "",
        f"~{ticket.effort_hours} hours",
        "",
        "## Dependencies",
        "",
    ]
    if ticket.depends_on:
        for dep_id in ticket.depends_on:
            issue_num = issue_numbers.get(dep_id, "?")
            lines.append(f"- {dep_id} (#{issue_num})")
    else:
        lines.append("None")
    lines += [
        "",
        "---",
        "*Created by Project Architect agent. Part of agentic pipeline demo.*",
    ]
    return "\n".join(lines)


def _create_issues(
    owner: str, name: str, plan
) -> dict[str, int]:
    issue_numbers: dict[str, int] = {}
    for ticket in plan.tickets:
        body = _build_issue_body(ticket, issue_numbers)
        response = requests.post(
            f"{GITHUB_API_BASE}/repos/{owner}/{name}/issues",
            headers=GITHUB_HEADERS,
            json={
                "title": ticket.title,
                "body": body,
                "labels": [f"priority/{ticket.priority}", "status/todo"],
            },
        )
        _check(response, f"create issue for {ticket.id}")
        issue_num = response.json()["number"]
        issue_numbers[ticket.id] = issue_num
        console.print(f"  [dim]  #{issue_num} {ticket.title}[/dim]")
        time.sleep(0.1)
    return issue_numbers


# ---------------------------------------------------------------------------
# Agent entry point
# ---------------------------------------------------------------------------

def run(state: ProjectState) -> ProjectState:
    assert state.requirements is not None, "requirements must be set"
    assert state.plan is not None, "plan must be set"

    requirements = state.requirements
    plan = state.plan
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    console.print("\n[bold blue]Repo Bootstrapper[/bold blue] — creating GitHub resources")

    # Step 1: repo
    console.print("  Creating repo...")
    t0 = time.monotonic()
    repo_name, repo_data = _create_repo(requirements.project_name, requirements.one_line_summary)
    repo_url = repo_data["html_url"]
    console.print(f"  [green]✓[/green] Repo created: [cyan]{repo_url}[/cyan]")
    log_trace(
        AGENT_NAME, "create-repo",
        {"owner": GITHUB_OWNER, "name": repo_name, "url": repo_url},
        duration_ms=int((time.monotonic() - t0) * 1000),
    )

    # Step 2: README
    console.print("  Updating README...")
    _update_readme(GITHUB_OWNER, repo_name, requirements, plan, timestamp)
    console.print("  [green]✓[/green] README updated")

    # Step 3: labels
    console.print("  Creating labels...")
    t0 = time.monotonic()
    created_labels = _create_labels(GITHUB_OWNER, repo_name)
    console.print(f"  [green]✓[/green] {len(created_labels)} labels created")
    log_trace(
        AGENT_NAME, "create-labels",
        {"labels": created_labels},
        duration_ms=int((time.monotonic() - t0) * 1000),
    )

    # Step 4: issues
    console.print("  Creating issues...")
    t0 = time.monotonic()
    issue_numbers = _create_issues(GITHUB_OWNER, repo_name, plan)
    console.print(f"  [green]✓[/green] {len(issue_numbers)} issues created")
    log_trace(
        AGENT_NAME, "create-issues",
        {"issue_numbers": issue_numbers},
        duration_ms=int((time.monotonic() - t0) * 1000),
    )

    state.repo = RepoInfo(
        owner=GITHUB_OWNER,
        name=repo_name,
        url=repo_url,
        issue_numbers=issue_numbers,
        clone_url=f"https://github.com/{GITHUB_OWNER}/{repo_name}.git",
    )
    return state
