---
name: project-goals
description: >-
  Define success for a project or subsystem, choose between conflicting metrics,
  or set a measurable decision rule for an experiment or optimization.
  Use for 怎么算成功、验收标准怎么定、哪个指标优先、收益与留存冲突、目标怎么定、值得扩大或放量吗.
  Skip routine reporting and tasks with an already sufficient acceptance test.
---

# Project goals

AGY defines the decision the measurement will inform. Keep an already approved
objective unless its assumptions changed. Do not reopen a settled rollout just
because its implementation touches an experiment.

## Connect a local result to the project

1. Find the owning project's stated outcome, current definition and constraints.
   Use its authoritative config, tests and reporting logic. Consult
   `docs/agent/decisions.md` if present. A dashboard default or last week's
   best result does not establish a business target.
2. Link the proposed change to a user-visible behavior and then to the project
   outcome. Ask how the local number could improve while the project loses.
   Choose the primary measure for this decision, the smallest set of protected
   outcomes, and any diagnostic signals needed to explain a change.
3. Define a reproducible comparison before inspecting candidate results.
   For each decisive number name the unit, calculation, eligible population,
   denominator, baseline or control, time origin, horizon, data source and
   freshness as applicable. For a behavioral goal give the initial state,
   action, visible result and a contrasting case instead of forcing a metric.
4. Specify what would justify proceeding, stopping or waiting. Use approved
   thresholds and uncertainty rules. Where none exist, report the break-even
   point or a sensitivity range if derivable. Leave the target unknown and
   distinguish any proposed threshold from an approved one.

When defining goals from scratch, start from a real decision the owner faced.
Map only subsystems with a credible link to the outcome. For each, name its
contribution and one way it could harm a neighboring subsystem. Mark untested
links as hypotheses. If priorities are genuinely tied, show a concrete trade-off
for the owner to settle. Leave unconfirmed weights unspecified.

## Apply the result

For experiments, retain the existing `exp-and-patrol-ops` checks. Check allocation and
actual exposure separately. Preserve the randomized denominator and verify
cohort maturity and cost completeness.
Keep missing values distinct from zero. A short-window proxy cannot establish
lifetime value. A broken comparison calls for diagnosis before a rollout verdict.

Treat the steps above as internal reasoning, not report headings. Report in
natural Chinese prose the deciding result, the protected outcome most at risk
and what could change the call. For an authorized build, give Forge the part
it can prove in `check.sh`. Keep later business outcomes with AGY and state
when they become observable. A passing build or READY status cannot certify
those outcomes.

When asked to maintain goals, record only the project outcome, subsystem link,
decision rule, source, scope and review trigger in the owner's existing record.
Prefer links over copying live numbers. Do not set new commercial priorities,
change allocations or write project policy merely to finish a comparison.
