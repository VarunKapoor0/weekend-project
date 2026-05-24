import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import anthropic
import requests
from rich.console import Console

from agents._llm import call_and_parse
from agents._trace import log_trace
from agents.config import (
    ANTHROPIC_API_KEY,
    GITHUB_API_BASE,
    GITHUB_HEADERS,
    GITHUB_TOKEN,
)
from agents.types import (
    FileChange,
    ImplementationResult,
    PipelineHalted,
    PRInfo,
    ProjectState,
    RepoInfo,
    Ticket,
)

console = Console()
AGENT_NAME = "coding-agent"

PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2}
WORKSPACE_ROOT = Path(".workspace")


# ---------------------------------------------------------------------------
# Ticket selection
# ---------------------------------------------------------------------------

def _pick_ticket(plan) -> Ticket:
    candidates = [t for t in plan.tickets if not t.depends_on]
    if not candidates:
        raise PipelineHalted("No ticket with empty depends_on found — cannot pick first ticket")
    return min(candidates, key=lambda t: (PRIORITY_ORDER[t.priority], t.id))


# ---------------------------------------------------------------------------
# Branch naming
# ---------------------------------------------------------------------------

def _slugify(title: str, max_len: int = 40) -> str:
    slug = title.lower()
    slug = re.sub(r"[^a-z0-9-]", "-", slug)   # replace non-alphanumeric-or-hyphen
    slug = re.sub(r"-+", "-", slug)             # collapse consecutive hyphens
    slug = slug.strip("-")                       # strip leading/trailing hyphens
    slug = slug[:max_len]                        # truncate (last so no trailing hyphens after)
    return slug.rstrip("-")


# ---------------------------------------------------------------------------
# Git helpers
# ---------------------------------------------------------------------------

def _git_run(*args: str, workspace: Path) -> subprocess.CompletedProcess:
    """Run a git command inside workspace; raise PipelineHalted on non-zero exit."""
    result = subprocess.run(
        ["git", "-C", str(workspace), *args],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise PipelineHalted(
            f"`git {' '.join(args)}` failed:\n{result.stderr.strip()}"
        )
    return result


def _clone_repo(repo_info: RepoInfo, workspace: Path) -> None:
    if workspace.exists():
        shutil.rmtree(workspace)
    workspace.parent.mkdir(parents=True, exist_ok=True)

    auth_url = (
        f"https://{GITHUB_TOKEN}@github.com/{repo_info.owner}/{repo_info.name}.git"
    )
    result = subprocess.run(
        ["git", "clone", auth_url, str(workspace)],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise PipelineHalted(f"git clone failed:\n{result.stderr.strip()}")


def _create_branch(workspace: Path, ticket: Ticket) -> str:
    slug = _slugify(ticket.title)
    for suffix in ("", "-2", "-3"):
        branch = f"feat/{ticket.id}-{slug}{suffix}"
        result = subprocess.run(
            ["git", "-C", str(workspace), "checkout", "-b", branch],
            capture_output=True,
            text=True,
        )
        if result.returncode == 0:
            return branch
        if "already exists" in result.stderr:
            continue
        raise PipelineHalted(
            f"git checkout -b {branch!r} failed:\n{result.stderr.strip()}"
        )
    raise PipelineHalted(
        f"Could not create branch for {ticket.id} — tried 3 name variants, all exist"
    )


def _commit_and_push(workspace: Path, branch: str, commit_message: str) -> str:
    """Stage all, commit, push. Returns the short commit SHA."""
    _git_run("add", ".", workspace=workspace)
    _git_run("config", "user.email", "agent@example.com", workspace=workspace)
    _git_run("config", "user.name", "Coding Agent", workspace=workspace)
    result = _git_run("commit", "-m", commit_message, workspace=workspace)
    _git_run("push", "-u", "origin", branch, workspace=workspace)
    match = re.search(r"\[.+?\s+([a-f0-9]+)\]", result.stdout)
    return match.group(1) if match else "unknown"


# ---------------------------------------------------------------------------
# Repo file helpers
# ---------------------------------------------------------------------------

def _list_repo_files(workspace: Path) -> list[str]:
    return sorted(
        str(p.relative_to(workspace))
        for p in workspace.rglob("*")
        if p.is_file() and ".git" not in p.parts
    )


CONTEXT_EXTENSIONS = {
    ".py", ".js", ".ts", ".jsx", ".tsx", ".html", ".css",
    ".go", ".rs", ".java", ".rb", ".json", ".yml", ".yaml", ".toml",
}


def _read_context_files(workspace: Path, file_list: list[str]) -> dict[str, str]:
    # NOTE: For multi-ticket runs, consider truncating large files (e.g. head-100 + tail-100
    # lines) to avoid context bloat. For T001 (scaffolding), only README.md exists.
    to_read = {
        f for f in file_list
        if f == "README.md" or Path(f).suffix in CONTEXT_EXTENSIONS
    }
    result = {}
    for rel_path in sorted(to_read):
        full = workspace / rel_path
        if full.is_file():
            result[rel_path] = full.read_text(encoding="utf-8")
    return result


# ---------------------------------------------------------------------------
# Claude prompts
# ---------------------------------------------------------------------------

def _build_system_prompt(plan) -> str:
    ts = plan.tech_stack
    backend_line = f"- Backend: {ts.backend_framework}\n" if ts.backend_framework else ""
    return (
        "You are implementing a single software ticket.\n\n"
        "Tech stack (fixed — do not deviate):\n"
        f"- Language: {ts.language}\n"
        + backend_line +
        f"- Frontend: {ts.frontend}\n"
        f"- Storage: {ts.storage}\n\n"
        f"{ts.rationale}\n\n"
        "Implement idiomatically using this stack, following the conventions of the "
        "language and framework.\n\n"
        "Return a JSON object with exactly these fields:\n"
        "{\n"
        '  "file_modifications": [\n'
        "    {\n"
        '      "path": str,        // relative to repo root, e.g. "app.py"\n'
        '      "content": str,     // full file content — NOT a diff\n'
        '      "operation": str    // "create", "update", or "delete"\n'
        "    }\n"
        "  ],\n"
        '  "commit_message": str   // imperative mood, under 72 chars\n'
        "}\n\n"
        "Rules:\n"
        "- Full file content only — never partial updates or diffs\n"
        "- Stay strictly in scope — only the files this ticket requires\n"
        "- Return only the JSON object, no markdown fences, no explanation"
    )


def _build_user_message(ticket: Ticket, workspace: Path) -> str:
    file_list = _list_repo_files(workspace)
    context_files = _read_context_files(workspace, file_list)

    criteria_lines = "\n".join(f"- {c}" for c in ticket.acceptance_criteria)
    file_listing = "\n".join(f"  {f}" for f in file_list)

    context_block = ""
    for path, content in context_files.items():
        context_block += f"\n--- {path} ---\n{content}\n"

    return (
        f"Ticket: {ticket.id} — {ticket.title}\n\n"
        f"Description:\n{ticket.description}\n\n"
        f"Acceptance criteria:\n{criteria_lines}\n\n"
        f"Current repository files:\n{file_listing}\n\n"
        f"File contents:{context_block}"
    )


# ---------------------------------------------------------------------------
# Path safety + file application
# ---------------------------------------------------------------------------

def _validate_paths(workspace: Path, modifications: list[FileChange]) -> None:
    root = workspace.resolve()
    for fc in modifications:
        if Path(fc.path).is_absolute():
            raise PipelineHalted(
                f"Security: Claude returned absolute path {fc.path!r} — rejecting"
            )
        resolved = (workspace / fc.path).resolve()
        if not str(resolved).startswith(str(root)):
            raise PipelineHalted(
                f"Security: Claude returned path {fc.path!r} that escapes the workspace"
            )


def _apply_file_changes(workspace: Path, modifications: list[FileChange]) -> None:
    for fc in modifications:
        target = workspace / fc.path
        if fc.operation == "delete":
            if target.exists():
                target.unlink()
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(fc.content, encoding="utf-8")


# ---------------------------------------------------------------------------
# Sanity checks
# ---------------------------------------------------------------------------

def _run_sanity_checks(workspace: Path, modifications: list[FileChange]) -> list[str]:
    errors: list[str] = []
    for fc in modifications:
        if fc.operation == "delete":
            continue
        target = workspace / fc.path

        if fc.path.endswith(".py"):
            result = subprocess.run(
                [sys.executable, "-m", "py_compile", str(target)],
                capture_output=True,
                text=True,
            )
            if result.returncode != 0:
                errors.append(f"{fc.path}: {result.stderr.strip()}")

        elif fc.path.endswith(".json"):
            try:
                with open(target, encoding="utf-8") as f:
                    json.load(f)
            except json.JSONDecodeError as e:
                errors.append(f"{fc.path}: {e}")

    return errors


# ---------------------------------------------------------------------------
# GitHub API calls
# ---------------------------------------------------------------------------

def _create_pr(
    repo_info: RepoInfo,
    ticket: Ticket,
    branch: str,
    issue_number: int,
    files_changed: list[str],
) -> dict:
    criteria_block = "\n".join(f"- [ ] {c}" for c in ticket.acceptance_criteria)
    files_block = "\n".join(f"- `{f}`" for f in files_changed)
    body = (
        f"Implements **{ticket.title}** (closes #{issue_number})\n\n"
        f"## What This PR Does\n{ticket.description}\n\n"
        f"## Acceptance Criteria\n{criteria_block}\n\n"
        f"## Files Changed\n{files_block}\n\n"
        "---\n"
        "*Implemented by Coding Agent. Part of agentic pipeline demo.*"
    )
    response = requests.post(
        f"{GITHUB_API_BASE}/repos/{repo_info.owner}/{repo_info.name}/pulls",
        headers=GITHUB_HEADERS,
        json={"title": ticket.title, "head": branch, "base": "main", "body": body},
    )
    if not response.ok:
        raise PipelineHalted(
            f"PR creation failed — branch {branch!r} is on GitHub but has no PR.\n"
            f"HTTP {response.status_code}: {response.text}"
        )
    return response.json()


def _update_issue(
    repo_info: RepoInfo,
    ticket: Ticket,
    issue_number: int,
    pr_number: int,
    pr_url: str,
) -> None:
    patch = requests.patch(
        f"{GITHUB_API_BASE}/repos/{repo_info.owner}/{repo_info.name}/issues/{issue_number}",
        headers=GITHUB_HEADERS,
        json={"labels": [f"priority/{ticket.priority}", "status/in-progress"]},
    )
    if not patch.ok:
        console.print(
            f"  [yellow]Warning: could not update issue labels: HTTP {patch.status_code}[/yellow]"
        )

    comment = requests.post(
        f"{GITHUB_API_BASE}/repos/{repo_info.owner}/{repo_info.name}"
        f"/issues/{issue_number}/comments",
        headers=GITHUB_HEADERS,
        json={"body": f"PR #{pr_number} opened: {pr_url}"},
    )
    if not comment.ok:
        console.print(
            f"  [yellow]Warning: could not comment on issue: HTTP {comment.status_code}[/yellow]"
        )


# ---------------------------------------------------------------------------
# Agent entry point
# ---------------------------------------------------------------------------

def run(state: ProjectState) -> ProjectState:
    assert state.plan is not None, "plan must be set before coding agent runs"
    assert state.repo is not None, "repo must be set before coding agent runs"

    plan = state.plan
    repo_info = state.repo
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    console.print("\n[bold blue]Coding Agent[/bold blue] — implementing first ticket")

    # --- Pick ticket ---
    ticket = _pick_ticket(plan)
    log_trace(AGENT_NAME, "ticket-picked", {
        "id": ticket.id,
        "title": ticket.title,
        "priority": ticket.priority,
    })
    console.print(
        f"  Selected: [cyan]{ticket.id}[/cyan] [{ticket.priority}] — {ticket.title}"
    )

    # --- Clone ---
    workspace = WORKSPACE_ROOT / repo_info.name
    redacted_url = f"https://***@github.com/{repo_info.owner}/{repo_info.name}.git"
    console.print(f"  Cloning {redacted_url} → {workspace} ...")
    _clone_repo(repo_info, workspace)
    console.print("  [green]✓[/green] Cloned")

    # --- Branch ---
    branch = _create_branch(workspace, ticket)
    console.print(f"  [green]✓[/green] Branch: [cyan]{branch}[/cyan]")

    # --- Build prompts ---
    system_prompt = _build_system_prompt(plan)
    user_message = _build_user_message(ticket, workspace)
    log_trace(AGENT_NAME, "implementation-request", {
        "ticket_id": ticket.id,
        "branch": branch,
        "repo_files": _list_repo_files(workspace),
    })

    # --- Implementation loop (one sanity-check retry) ---
    messages: list[dict] = [{"role": "user", "content": user_message}]
    impl_result: ImplementationResult | None = None

    for attempt in range(2):
        console.print(
            f"  Calling Claude for implementation"
            + (f" (retry {attempt})" if attempt else "") + " ..."
        )
        impl_result = call_and_parse(client, system_prompt, messages, ImplementationResult)

        log_trace(AGENT_NAME, "implementation-response", {
            "attempt": attempt + 1,
            "files": [{"path": fc.path, "operation": fc.operation}
                      for fc in impl_result.file_modifications],
            "commit_message": impl_result.commit_message,
        })

        if not impl_result.file_modifications:
            raise PipelineHalted(
                "Claude returned empty file_modifications — nothing to commit"
            )

        _validate_paths(workspace, impl_result.file_modifications)
        _apply_file_changes(workspace, impl_result.file_modifications)
        errors = _run_sanity_checks(workspace, impl_result.file_modifications)

        if not errors:
            log_trace(AGENT_NAME, "sanity-check", {"status": "pass", "errors": []})
            console.print("  [green]✓[/green] Sanity checks passed")
            break

        log_trace(AGENT_NAME, "sanity-check", {
            "status": "fail",
            "attempt": attempt + 1,
            "errors": errors,
        })
        console.print(f"  [yellow]Sanity checks failed (attempt {attempt + 1}):[/yellow]")
        for e in errors:
            console.print(f"    [red]{e}[/red]")

        if attempt == 1:
            raise PipelineHalted(
                "Sanity checks failed after 2 attempts:\n" + "\n".join(errors)
            )

        error_text = "\n".join(errors)
        messages = [
            {"role": "user", "content": user_message},
            {"role": "assistant", "content": impl_result.model_dump_json()},
            {
                "role": "user",
                "content": (
                    f"The implementation had these sanity check failures:\n\n{error_text}\n\n"
                    "Fix the errors and return a corrected JSON object."
                ),
            },
        ]

    assert impl_result is not None

    # --- Commit and push ---
    console.print("  Committing and pushing...")
    sha = _commit_and_push(workspace, branch, impl_result.commit_message)
    log_trace(AGENT_NAME, "committed", {
        "sha": sha,
        "message": impl_result.commit_message,
        "branch": branch,
    })
    console.print(f"  [green]✓[/green] Committed [dim]{sha}[/dim] → pushed {branch}")

    # --- Create PR ---
    issue_number = repo_info.issue_numbers.get(ticket.id, 0)
    files_changed = [
        fc.path for fc in impl_result.file_modifications if fc.operation != "delete"
    ]
    console.print("  Creating PR...")
    pr_data = _create_pr(repo_info, ticket, branch, issue_number, files_changed)
    pr_number = pr_data["number"]
    pr_url = pr_data["html_url"]
    log_trace(AGENT_NAME, "pr-created", {
        "number": pr_number,
        "url": pr_url,
        "branch": branch,
    })
    console.print(f"  [green]✓[/green] PR #{pr_number}: [cyan]{pr_url}[/cyan]")

    # --- Update issue ---
    _update_issue(repo_info, ticket, issue_number, pr_number, pr_url)
    console.print(
        f"  [green]✓[/green] Issue #{issue_number} → status/in-progress + PR comment"
    )

    state.first_pr = PRInfo(
        number=pr_number,
        url=pr_url,
        branch=branch,
        ticket_id=ticket.id,
        files_changed=files_changed,
    )
    return state
