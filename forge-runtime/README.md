# forge

User + AGY own top-level planning, framing, spec/check authoring, concurrency routing, and final acceptance. Before dispatching, AGY probes `bin/sched status --json`: when GPT slots (`SOL_MAX_PROCS=2`) are free (`saturated == false`), tasks run on `openai/gpt-6.2-sol` (`xhigh` + `ultrafast`); when GPT slots are saturated (`recommended_dispatch == "agy-subagent"`), AGY switches at the top level to execute excess tasks internally via its native `invoke_subagent` (Gemini subscription) rather than swapping GPT models or calling paid external APIs. GPT-6.2 (`astra`/`sol`) handles L1 in-loop review, and AGY native Gemini 4 Carbon (`pragmatic-arbiter`) adjudicates edge cases.

- `bin/run <id>`           Execute on `openai/gpt-6.2-sol` (`xhigh` via `bin/sched` slot lease; `FORGE_EXEC_SCHED=wait` queues contending rounds without GPT-to-GPT saturation swapping; fallback `openai/gpt-6.2-astra` only after L0/transport failures) -> `bin/gate` -> L1 `bin/review` -> Carbon (`ARBITER_MIN_ROUND=1`) -> optional L2 `bin/audit`
- `bin/sched status [--json]` Inspect live `openai/gpt-6.2-sol` slot leases (`occupied_exec_slots`, `saturated`, `recommended_dispatch: "forge"|"agy-subagent"`) without lock contention; `bin/sched next-id <slug>` atomically reserves the next collision-free `NNN-slug` task directory
- `bin/batch [--jobs N]`   Run multiple independent tasks with bounded concurrency
- `bin/review <id>`        L1 orthogonal in-loop review (`PI_REVIEW_LOGIC_MODEL=openai/gpt-6.2-astra` + `PI_REVIEW_STYLE_MODEL=openai/gpt-6.2-sol`, `PI_REVIEW_THINKING=high`) with deterministic `file:line` grounding
- `bin/arbiter <id> <round>` Independent `pragmatic-arbiter` (`AGY_ARBITER_MODEL=gemini-4-carbon-medium`) on a read-only detached snapshot and public task context (inlining `±45`-line source windows and ordering blocking-issue file diffs ahead of bulk config/data diffs). From Round 1 onward (`ARBITER_MIN_ROUND=1`), when `bin/gate` passes and L1 fails, Carbon directly asserts which hypothetical edge cases need no fix (`accept_as_is` -> `READY`), narrows the next retry to real business defects (`narrow_fix`/`simplify_and_fix`), praises strong work (`praise_zh`), or escalates. Set `ARBITER_ENABLED=0` to disable.
- `bin/mr-review <repo> <base> <head> [--peer <repo>:<ref>]` Standalone pre-MR/pre-push diff audit by `openai/gpt-6.2-astra` (`high` thinking, read-only repo tools)
- `bin/audit [--light] [--review <path>] [--arbiter <path>] <id>` L2 top-level architectural & intent audit (`PI_AUDIT_MODEL=openai/gpt-6.2-astra`, `--light` uses `PI_LIGHT_MODEL=openai/gpt-6.2-sol`)
- `tasks/<id>/spec.md`     AGY: goal, verified premise, negative constraints, acceptance criteria
- `tasks/<id>/check.sh`    AGY: public acceptance check (or `smoke.sh` paired with hidden `accept/<id>/check.sh`)
- `accept/<id>/check.sh`   AGY (optional): hidden holdout acceptance check run only by `bin/gate`
- `tasks/<id>/status.json` Executor: `{"state": "done|blocked", "note": "..."}` (valid block: `前提:` / `环境:` / `权限:` only)
- `logs/<id>/`             round logs, gate/review/arbiter/audit outputs, summary (`summary.txt`)
- `worktrees/<id>`         isolated git worktree on branch `task/<id>`

Run: `bin/run <id>`   Batch: `bin/batch <id1> <id2>`   Top Audit: `bin/audit <id>`   Check: `bin/status [id]`   Merge: `bin/merge <id>`
