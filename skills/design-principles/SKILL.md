---
name: design-principles
description: >-
  Resolve a product, behavioral or architectural trade-off using a project's
  durable priorities, or derive those priorities from past choices. Use for
  方案怎么选、改动范围怎么定、哪些行为必须保留、这条审查意见值得改吗. Skip metric
  threshold definitions (use project-goals), settled choices, ordinary
  implementation details and style-only edits.
---

# Design principles

AGY owns the choice. Use this in Frame or when new evidence reopens a decision.
A request for advice grants no permission to implement. Keep existing approval
boundaries, Forge routing and the independent Carbon review intact.

## Make the call

- Name the decision in the user's terms. Identify who benefits, who bears the
  cost, and what each credible option would give up. Include keeping today's
  behavior when it is a viable option.
- Look up only what could change the choice. Start with the current request,
  the owning project's rules and, if present, `docs/agent/decisions.md`.
  Check the actual caller, configuration or user journey on the relevant version;
  batch targeted searches and stop once the choice and scope are bounded.
  If the target source, configuration or data is unavailable, state what material
  is missing up front and keep codebase assumptions marked unverified.
  Separate a required contract from a preference and from accidental behavior.
  An old workaround or a single arbiter ruling is weak evidence of intent.
  For a review finding, require a reachable caller, state or data path before
  adding code; reject defensive shims for compound hypothetical faults.
- Say which outcome takes priority under these conditions and why. Apply
  the same criterion to every option. Try a nearby case where the priority
  might change. Keep absolute requirements intact. If every option satisfies
  the rule, look for the trade-off that actually separates them.
- If a disputed fact could reverse the choice, run the cheapest distinguishing
  check. Reuse existing findings. If only an unexpressed product preference
  remains and it materially changes the outcome, present the trade-off and
  your recommendation. Settle reversible implementation details locally.

Treat the steps above as internal reasoning, not report headings. Lead in
natural Chinese prose with the choice, its cost, and the evidence or exception
that would change it.
For an authorized Forge task, put the protected behavior and one counterexample
in the opening of `spec.md` under `## 背景与前提`. Carbon receives at most
the first 5,500 UTF-8 bytes of that file. Trace reachable callers before
setting `scope`. Turn the distinction into a test that fails on the wrong
behavior without prescribing a particular implementation.

## When asked to establish or revise principles

Compare a real accepted choice with a rejected alternative or later correction.
Extract the recurring trade-off, its scope, an exception and a source. Test it
on a different decision. Mark unsupported preferences as proposals. If history
is thin, use one concrete fork to elicit the missing preference.

Keep project-specific decisions with their owner. Persist rules only on request.
Prefer an executable check for settled invariants. Revisit the principle when
its cited contract or product priority changes. Do not generalize one choice across
projects. Update personal memory only on explicit request.
