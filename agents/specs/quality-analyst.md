# Agent: Quality Analyst

## Role

Read the PR diff and the original ticket. Produce a structured report on whether the PR satisfies the ticket and what's worth noting.

## Input

`state.first_pr: PRInfo`
`state.plan.tickets` (to find the original ticket by ID)
`state.repo` (to fetch the PR diff)

## Output

```python
class QualityReport(BaseModel):
    ticket_id: str
    pr_number: int
    
    meets_acceptance_criteria: dict[str, bool]   # criterion -> met?
    
    code_quality_notes: list[str]                # general observations
    security_concerns: list[str]                 # specific risks
    suggestions_for_next_pr: list[str]           # actionable improvements for follow-up work
    
    overall_assessment: Literal["ship", "ship-with-followup", "needs-revision"]
    rationale: str                               # 2-3 sentences explaining the assessment
```

## Pattern

1. Fetch the PR diff via GitHub API: `GET /repos/{owner}/{repo}/pulls/{pr}/files`
   - This returns a list of file objects with `patch` field (the actual diff)
2. Concatenate the diffs into one reviewable text block
3. Single Claude call with:
   - System prompt: code reviewer role
   - The full diff
   - The original ticket spec (description + acceptance criteria)
   - Output schema for QualityReport
4. Parse and return

No iteration, no human-in-the-loop. The Analyst reports once.

## System prompt key points

- "You are a senior code reviewer. You're reviewing a PR that claims to implement a specific ticket."
- "For each acceptance criterion, decide if the PR meets it. Be strict — vague implementations don't count."
- "Note code quality issues that matter (not style nitpicks)."
- "Flag specific security concerns (e.g., XSS, injection, secrets in code)."
- "Suggest 2-5 improvements for the next PR. Be specific."
- "Overall: ship if all criteria are clearly met and quality is good. ship-with-followup if criteria are met but there are real concerns to address. needs-revision if any acceptance criterion is unmet."
- "Output must match the JSON schema exactly."

## What "meets acceptance criteria" means

- "User can add a new todo" — meets if there's a form, a POST handler, and persistence. Doesn't meet if there's a form but no handler.
- "Todos persist across page reloads" — meets if there's a JSON file written + read. Doesn't meet if it's only in JavaScript state.
- Be strict but reasonable. The Analyst represents a senior engineer who can tell the difference between "good enough" and "actually missing."

## Error handling

- PR not found: log and halt
- Diff is unusually large (>50K chars): truncate and note in the report that truncation happened
- Claude returns invalid JSON: retry once

## Trace logging

- `agent="quality-analyst", phase="diff-fetched"` (number of files, total chars)
- `agent="quality-analyst", phase="report"` (full QualityReport)

## What this agent does NOT do

- Does not modify the PR (no auto-fix)
- Does not approve or reject the PR on GitHub
- Does not run the code
- Does not write tests
- Does not have decision authority — it reports, the human/orchestrator decides
- Does not give vague feedback ("could be better") — every note is specific
