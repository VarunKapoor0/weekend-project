# Agent: MoM Interviewer

## Role

Read a meeting transcript or minutes-of-meeting document. Produce a structured `RequirementsDoc`. Ask the human up to 3 clarifying questions before finalizing.

## Why human-in-the-loop matters here

The whole demo's argument is that agentic AI augments human decision-making, not replaces it. The MoM is fuzzy by nature — meetings are messy. An autonomous agent that guesses is the failure mode. An agent that extracts what's clear and asks about what isn't is the success mode.

## Input

- `mom_path: Path` — path to a markdown file containing the meeting transcript or notes

## Output

A `RequirementsDoc` populated with all fields:

```python
class RequirementsDoc(BaseModel):
    project_name: str         # short, lowercase, hyphen-separated, repo-name-safe
    one_line_summary: str
    target_users: list[str]
    core_features: list[Feature]
    non_functional_requirements: list[str]  # e.g. "must work offline", "data is local-only"
    out_of_scope: list[str]                  # explicit non-goals
    open_questions: list[str]                # things the agent couldn't determine even after asking

class Feature(BaseModel):
    name: str
    description: str
    user_value: str            # "so that ..."
```

## Pattern

1. Read MoM file
2. First Claude call: extract structured info, but the agent is told to populate a `questions_for_human` field for any ambiguity
3. If questions_for_human is non-empty (and there are 1-3 of them):
   - Present each question to the human via Rich's `Prompt.ask()`
   - Collect answers
4. Second Claude call: take the first draft + the human's answers, produce final RequirementsDoc
5. Print the final RequirementsDoc to terminal for human confirmation
6. Human types 'y' to proceed or anything else to halt

## Constraints

- Maximum 3 clarifying questions. If the agent wants more, it must pick the 3 most important.
- Questions should be specific and answerable in one short sentence. "What kind of authentication?" is bad. "Should users log in, or is this a single-user local app?" is good.
- The agent does NOT ask about effort, timeline, or budget. Those are the Project Architect's concerns.

## System prompt key points

- "You are extracting requirements from a meeting transcript."
- "Your output must be a strict JSON object matching this schema: ..."
- "If you are uncertain about anything important, populate questions_for_human with 1-3 high-leverage questions."
- "Do not invent features that aren't supported by the text."
- "Project name must be lowercase, hyphen-separated, and a valid GitHub repo name (no spaces, no special chars except hyphen)."

## Error handling

- Claude returns invalid JSON: retry once with the error included
- Claude returns valid JSON but it fails pydantic validation: retry once with the validation error included
- Human says no at confirmation: raise `PipelineHalted("User did not confirm requirements")`

## Trace logging

Two entries per run:
- `agent="mom-interviewer", phase="draft"` — first Claude call output
- `agent="mom-interviewer", phase="final"` — final RequirementsDoc after human confirmation

## What this agent does NOT do

- Does not invent features the MoM doesn't support
- Does not estimate effort or cost
- Does not make architectural choices (no "I think this should use React")
- Does not ask the human more than 3 questions
- Does not proceed if the human doesn't confirm
