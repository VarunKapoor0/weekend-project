from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel


# ---------------------------------------------------------------------------
# MoM Interviewer outputs
# ---------------------------------------------------------------------------

class Feature(BaseModel):
    name: str
    description: str
    user_value: str  # "so that ..."


class RequirementsDoc(BaseModel):
    project_name: str          # lowercase, hyphen-separated, GitHub-safe
    one_line_summary: str
    target_users: list[str]
    core_features: list[Feature]
    non_functional_requirements: list[str]
    out_of_scope: list[str]
    open_questions: list[str]


class DraftRequirementsDoc(RequirementsDoc):
    """Intermediate model: first Claude call includes clarifying questions."""
    questions_for_human: list[str]  # 0-3 items


# ---------------------------------------------------------------------------
# Project Architect outputs
# ---------------------------------------------------------------------------

class TechStack(BaseModel):
    language: str
    backend_framework: str | None
    frontend: str
    storage: str
    rationale: str


class Ticket(BaseModel):
    id: str                                        # "T001", "T002", ...
    title: str                                     # imperative voice
    description: str
    acceptance_criteria: list[str]
    effort_hours: int                              # 1-8 inclusive
    priority: Literal["high", "medium", "low"]
    depends_on: list[str]                          # other ticket IDs


class ProjectPlan(BaseModel):
    tech_stack: TechStack
    tickets: list[Ticket]
    estimated_total_hours: int
    architecture_summary: str


# ---------------------------------------------------------------------------
# Repo Bootstrapper outputs
# ---------------------------------------------------------------------------

class RepoInfo(BaseModel):
    owner: str
    name: str
    url: str
    issue_numbers: dict[str, int]   # ticket_id -> GitHub issue number
    clone_url: str                  # HTTPS URL for cloning


# ---------------------------------------------------------------------------
# Coding Agent outputs
# ---------------------------------------------------------------------------

class FileChange(BaseModel):
    path: str                                      # relative to repo root
    content: str                                   # full file content
    operation: Literal["create", "update", "delete"]


class ImplementationResult(BaseModel):
    file_modifications: list[FileChange]
    commit_message: str


class PRInfo(BaseModel):
    number: int
    url: str
    branch: str
    ticket_id: str
    files_changed: list[str]


# ---------------------------------------------------------------------------
# Quality Analyst outputs
# ---------------------------------------------------------------------------

class QualityReport(BaseModel):
    ticket_id: str
    pr_number: int
    meets_acceptance_criteria: dict[str, bool]     # criterion -> met?
    code_quality_notes: list[str]
    security_concerns: list[str]
    suggestions_for_next_pr: list[str]
    overall_assessment: Literal["ship", "ship-with-followup", "needs-revision"]
    rationale: str


# ---------------------------------------------------------------------------
# Trace
# ---------------------------------------------------------------------------

class TraceEvent(BaseModel):
    timestamp: str
    agent: str
    phase: str
    payload: dict
    duration_ms: int | None = None


# ---------------------------------------------------------------------------
# Pipeline state (flows through every agent)
# ---------------------------------------------------------------------------

class ProjectState(BaseModel):
    mom_path: Path

    requirements: RequirementsDoc | None = None
    plan: ProjectPlan | None = None
    repo: RepoInfo | None = None
    first_pr: PRInfo | None = None
    quality_report: QualityReport | None = None

    trace: list[TraceEvent] = []


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class PipelineHalted(Exception):
    """Raised when the pipeline must stop cleanly (e.g., human said no)."""
