# Reflections

*This file is populated after the build is complete. It captures what worked, what didn't, and what I'd do differently.*

## What worked

(to fill in)

## What didn't work

(to fill in)

## What I'd change about the architecture

(to fill in)

## What the next phase would add

The natural extensions, in order of likely impact:

1. **Test Agent + sandboxed execution.** The Coding Agent writes code; a Test Agent should generate tests and run them in a sandbox. The Quality Analyst's "meets acceptance criteria" should be backed by real test execution, not just diff review.

2. **Multi-ticket execution loop.** The current Coding Agent ships one ticket. Looping the Coding Agent → Quality Analyst cycle until the backlog is drained (or budget runs out) is the next natural step.

3. **Progress Strategist agent.** Looks at completed work, remaining tickets, time/budget consumed. Recommends "ship now / continue / cut scope." Necessary for any pipeline running longer than one ticket.

4. **Memory across runs.** Currently the pipeline is stateless. A future version would let you re-run on the same project, picking up where it left off, with context from previous runs.

5. **Self-correction loops.** When the Quality Analyst returns "needs-revision," loop back to the Coding Agent with the specific concerns. Currently the pipeline reports and stops.

6. **Cost/token awareness.** The pipeline currently has no concept of its own resource use. A budget-aware version would track tokens spent and stop when a ceiling is hit.

## What I learned about Claude Code

(to fill in)

## What I learned about multi-agent design

(to fill in)
