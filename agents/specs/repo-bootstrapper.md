# Agent: Repo Bootstrapper

## Role

Take a `ProjectPlan` and create the actual GitHub resources: a public repo, labels, and one issue per ticket.

## Input

`state.requirements` (for project name and description)
`state.plan` (for tickets and tech stack info)

## Output

```python
class RepoInfo(BaseModel):
    owner: str                       # GitHub username, "VarunKapoor0"
    name: str                        # repo name, e.g. "fancy-todo-app"
    url: str                         # https://github.com/owner/name
    issue_numbers: dict[str, int]    # ticket_id -> issue number
    clone_url: str                   # https URL for cloning with token
```

## Pattern

No Claude call. This is the executor. Pure GitHub API + simple deterministic logic.

Sequence of API calls:

1. **POST /user/repos** — create the repo:
   - `name`: `state.requirements.project_name`
   - `description`: `state.requirements.one_line_summary`
   - `private`: false
   - `auto_init`: true (creates initial commit with README)

2. **PUT /repos/{owner}/{repo}/contents/README.md** — update the README with a real description:
   - Title: project name (title-cased)
   - One-line summary
   - "Built by agentic pipeline" footer with timestamp
   - Section listing the planned features

3. **POST /repos/{owner}/{repo}/labels** — create labels (6 total):
   - priority/high (color: d73a4a)
   - priority/medium (color: fbca04)
   - priority/low (color: 0e8a16)
   - status/todo (color: c5def5)
   - status/in-progress (color: 1d76db)
   - status/done (color: 0e8a16)

4. **For each ticket**, **POST /repos/{owner}/{repo}/issues**:
   - title: ticket.title
   - body: structured markdown (description, acceptance criteria as checkboxes, effort estimate, depends_on)
   - labels: `priority/{ticket.priority}`, `status/todo`

5. Collect issue numbers into a dict.

## Authentication

GitHub PAT in `GITHUB_TOKEN` env var. Request headers:
- `Authorization: Bearer {token}`
- `Accept: application/vnd.github+json`
- `X-GitHub-Api-Version: 2022-11-28`

## Issue body template

```markdown
## Description
{ticket.description}

## Acceptance criteria
- [ ] {criterion 1}
- [ ] {criterion 2}
...

## Effort estimate
~{ticket.effort_hours} hours

## Dependencies
{if depends_on: list issue links | else: "None"}

---
*Created by Project Architect agent. Part of agentic pipeline demo.*
```

## Error handling

- Repo already exists (422): append `-2`, `-3` to project name until unique
- Rate limit hit: log and halt
- Any other 4xx/5xx: log full response body and halt

## Trace logging

One entry per API call:
- `agent="repo-bootstrapper", phase="create-repo"` — repo creation
- `agent="repo-bootstrapper", phase="create-labels"` — labels created
- `agent="repo-bootstrapper", phase="create-issues"` — payload includes all issue numbers

## What this agent does NOT do

- Does not write any project code (that's the Coding Agent)
- Does not call Claude
- Does not make any decisions about what tickets to create — uses the plan as-is
- Does not modify tickets in flight (no rewording, no re-prioritizing)
