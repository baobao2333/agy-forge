---
name: empirical-research
description: >-
  Test a consequential, uncertain premise before recommending a change. Use
  for 值不值得做、为什么下降、怎么证伪、连续修复无效、根因未明先加兜底行不行,
  or competing explanations that imply different actions. Skip simple lookups,
  settled facts and routine execution with no material uncertainty.
---

# Empirical research

AGY investigates the decision before dispatch. A research request ends with a
recommendation unless the user also authorized implementation. Keep evidence
collection within the task's existing access and side-effect limits.

## Find the observation that separates the options

- State the proposed action and the premise it depends on. Reuse the relevant
  project goal and protected behavior. Use `project-goals` only when success
  is unclear and `design-principles` only for unresolved trade-offs. Reuse
  their conclusions without cycling between skills.
- Pick the strongest plausible rival explanation. Before probing, predict
  what each explanation would produce and which observation would change
  your action. If both predict the same thing, choose a different check.
- Start with existing evidence on the relevant version, population and time
  window. Check prior failed attempts and what has changed since. For a
  regression, follow one affected path and a comparable unaffected path to
  the first divergence. For a new idea, compare against the current behavior
  or an existing capability before proposing new work.
- Run the cheapest authorized check that can affect the decision. Use the
  existing `exp-and-patrol-ops` or `client-and-release-ops` when applicable.
  For a reported device incident, capture read-only evidence first. Obtain
  approval before quitting, restarting or overwriting the affected state.
  Record the source or command, version or cutoff, observed result and
  uncertainty. Distinguish a reachable path, a reproduction and causation.
- Two failed fixes sharing a premise warrant testing that premise directly
  before trying a third. Stop when evidence supports a choice and no cheap
  remaining check could reverse it, or when further evidence requires access,
  time or an experiment outside the current scope.

## Decide and hand back

Use the existing AGY Stage 1 review (`~/forge/bin/stage1-audit`, never raw `pi`
in AGY context) where required for a complex diagnosis, formula or plan. Pass
de-biased facts and alternatives, then verify material objections against the
evidence. Do not duplicate an unchanged review.

Treat the steps above as internal reasoning, not report headings. Recommend in
natural Chinese prose proceeding, testing first, deferring or dropping the idea;
give the decisive observation, what still competes with it, and what would
reverse the decision. If blocked, name the missing observation and the smallest
next test. Do not report a proposed or inconclusive check as a pass.

If authorized work follows, carry the verified premise, constrained scope and
a discriminating before/after check into Forge Frame and Plan. Keep raw research
out of the executor prompt. After implementation, repeat the original check
on the same surface and verify a nearby unaffected case. Neither a recommendation
nor a reviewer vote authorizes a new experiment, production write, deployment
or provider change.
