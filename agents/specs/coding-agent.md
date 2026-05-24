# Agent: Coding Agent

## Role

Pick the first ticket (no dependencies, highest priority) and implement it. Commit to a branch, push, open a PR.

## Input

`state.plan` (to pick the ticket)
`state.repo` (to know where to push)

## Output

```python
class PRInfo(BaseModel):
    number: int                       # PR number on GitHub
    url: str                          # https://github.com/owner/repo/pull/N
    branch: str                       # branch name pushed
    ticket_id: str                    # which ticket this PR addresses
    files_changed: list[str]          # paths of files modified
```

## Pattern

This is the most complex agent. Sequence:

### Step 1: Pick the ticket

From `state.plan.tickets`, find the one(s) where `depends_on == []`. Among those, pick highest priority (high > medium > low). If tie, pick lowest ticket ID. Log the choice.

### Step 2: Clone the repo locally

Workspace: `.workspace/{repo_name}/`. Create the dir if needed. If repo is already cloned, delete it and re-clone for cleanliness.

```bash
git clone https://{token}@github.com/{owner}/{repo}.git .workspace/{repo}
```

Use the GitHub token in the URL for HTTPS auth.

### Step 3: Create branch

```bash
cd .workspace/{repo}
git checkout -b feat/{ticket_id}-{slugified_title}
```

Slugify: lowercase, replace spaces and special chars with hyphens, limit to 40 chars.

### Step 4: Implementation

Call Claude with:
- System prompt: implementer role, focused on satisfying the ticket
- Context: ticket spec, acceptance criteria, current state of the repo (file listing + README content)
- Output format: a JSON object with `file_modifications: list[FileChange]` and `commit_message: str`

```python
class FileChange(BaseModel):
    path: str                         # relative to repo root
    content: str                      # full new content (we're not doing diffs)
    operation: Literal["create", "update", "delete"]
```

Tech stack is determined by `state.plan.tech_stack`. The implementer should produce code matching that stack.

For the first ticket (which should be scaffolding), Claude produces:
- `app.py` — Flask app skeleton with one route
- `templates/index.html` — HTML shell with Tailwind CDN
- `static/app.js` — empty placeholder
- `data/todos.json` — empty list `[]`
- `requirements.txt` — Flask
- README updates

### Step 5: Apply modifications

For each FileChange:
- create: write file (mkdir -p the parent dir)
- update: overwrite file
- delete: remove file

After writing all files, run a basic sanity check:
- All Python files parse: `python -m py_compile path/to/file.py`
- All JSON files parse: `json.load(open(path))`
- HTML files have matching tags (light check, optional)

If sanity check fails, retry the Claude call once with the error included. If it fails twice, raise.

### Step 6: Commit and push

```bash
git add .
git config user.email "agent@example.com"   # so commits attribute clearly
git config user.name "Coding Agent"
git commit -m "{commit_message from Claude}"
git push -u origin feat/{ticket-id}-{slug}
```

### Step 7: Open PR

POST to `/repos/{owner}/{repo}/pulls`:
- `title`: same as ticket title
- `body`: structured markdown linking to the issue, listing acceptance criteria, noting "implemented by Coding Agent"
- `head`: `feat/{ticket-id}-{slug}`
- `base`: `main`

### Step 8: Update issue label

PATCH the issue to remove `status/todo` and add `status/in-progress`. Add a comment on the issue linking to the PR.

## Implementer system prompt key points

- "You are implementing a single ticket. Stay in scope."
- "Tech stack is fixed: {stack details}"
- "Produce minimal, working code. No over-engineering."
- "Use Tailwind CDN, no build step. Vanilla JS, no framework."
- "Storage: JSON file at `data/todos.json`."
- "Output must be a JSON object: `{file_modifications: [...], commit_message: '...'}`"
- "Each file_modification must include full file content, not a diff."

## PR body template

```markdown
Implements **{ticket.title}** (closes #{issue_number})

## What this PR does
{ticket.description}

## Acceptance criteria
- [ ] {criterion 1}
- [ ] {criterion 2}
...

## Files changed
- `app.py` — Flask app skeleton
- `templates/index.html` — HTML shell
...

---
*Implemented by Coding Agent. Part of agentic pipeline demo.*
```

## Error handling

- Clone fails: log auth error, halt
- Branch already exists: append `-2`, `-3`
- Claude returns malformed JSON: retry once
- Sanity check fails: retry once, then halt
- Push fails: log error, halt
- PR creation fails: log error, halt (don't leave a branch with no PR)

## Trace logging

- `agent="coding-agent", phase="ticket-picked"`
- `agent="coding-agent", phase="implementation-request"`
- `agent="coding-agent", phase="implementation-response"`
- `agent="coding-agent", phase="sanity-check"` (pass or fail)
- `agent="coding-agent", phase="committed"` (sha, message)
- `agent="coding-agent", phase="pr-created"` (number, url)

## What this agent does NOT do

- Does not pick a ticket other than the first viable one
- Does not implement multiple tickets in one run
- Does not modify the ticket spec
- Does not run tests (no Test Agent in this version)
- Does not deploy anything
- Does not silently fix obvious code issues — if Claude produces a typo, the PR has the typo. The Quality Analyst will flag it.
