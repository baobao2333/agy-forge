---
name: forge
description: >-
  Dispatch planned/non-trivial coding work to the local Pi agent
  (openai/gpt-6.2-sol everyday default at xhigh + ultrafast, or per-task
  openai/gpt-6.3-astra at high/xhigh + fast for hard cross-service/visual/migration
  tasks, up to SOL_MAX_PROCS=2 shared slots) via ~/forge; when GPT slots are
  saturated, switch at the top level in AGY to execute extra tasks internally
  via native invoke_subagent. Skip for genuinely simple tasks where AGY direct
  edits + local tests are faster.
---

# forge: AGY owns intent & top-level routing, GPT Pi executes within slot capacity

Workspace: `~/forge` (git repo, `main` branch; external repos supported via `tasks/<id>/repo` and `tasks/<id>/base_ref`).
Always invoke scripts with `bash`, never `source bin/lib.sh` in `zsh`.
Default Pi model is `openai/gpt-6.2-sol` (`PI_MODEL` in `~/forge/bin/lib.sh` and `~/.pi/agent/settings.json` — strictly 100% OAuth subscription, never routing through paid `google/*` API keys), with model selection aligned to OpenAI's official GPT-6.3 Astra & Model Selection guides and headless prompt isolation (`--system-prompt`, `--no-skills --no-prompt-templates --no-themes --no-mcp`, keeping repo `AGENTS.md` active):
- **Top-level Plan, Framing, Spec & Concurrency Routing**: **owned exclusively by AGY** (never delegated to Pi). Before dispatching, AGY checks `~/forge/bin/sched status --json`:
  - **`saturated == false` (`recommended_dispatch == "forge"`)**: dispatch to `~/forge/bin/run <id>` (everyday well-scoped coding slices on `openai/gpt-6.2-sol` at `xhigh` + `ultrafast`; complex cross-service debugging, heavy refactors/migrations, or UI/visual builds routed declaratively via `tasks/<id>/model` = `openai/gpt-6.3-astra` and optional `tasks/<id>/thinking` = `high`/`xhigh` + `fast`, sharing the `SOL_MAX_PROCS=2` execution slot cap). Multi-file or `>=30`-line follow-ups discovered during live integration/device testing MUST still route through `forge` whenever slots are free — never let `<30`-line single-file direct-edit exemptions drift into hand-coding multi-file changes in the main session.
  - **`saturated == true` (`recommended_dispatch == "agy-subagent"`)**: **switch at the top level in AGY** — execute excess tasks internally via AGY's native `invoke_subagent` (`TypeName: "self"`, `Workspace: "share"` or isolated git worktree) and run `check.sh` directly on AGY's Gemini subscription, rather than swapping GPT models (`Sol -> Astra`) or calling paid external APIs.
- **Coding Execution & Shared Slot Lease Manager** (`bin/sched` + `bin/run`: default `PI_EXEC_MODEL=openai/gpt-6.2-sol`, `PI_EXEC_THINKING=xhigh`, optional `tasks/<id>/model` & `tasks/<id>/thinking`, `SOL_MAX_PROCS=2`, `FORGE_EXEC_SCHED=wait`, distinct L0/transport fallback `PI_EXEC_FALLBACK_MODEL=openai/gpt-6.3-astra` when executing on `sol` and `openai/gpt-6.2-sol` when executing on `astra`): surgical localized coding & test loop in isolated git worktrees. Kernel `flock` leases guard the `SOL_MAX_PROCS` shared GPT execution slots across both `sol` and `astra`; if concurrent Forge rounds contend, `FORGE_EXEC_SCHED=wait` queues cleanly for a free slot without GPT-to-GPT saturation swapping (set `FORGE_EXEC_SCHED=reject` for fail-fast exit `75`); switches to the distinct fallback model **only** on unrecovered upstream transport errors (`429`/`503`/`ETIMEDOUT`) or L0 `gate` failures. Both GPT-6.2/6.3 reject `none`/`minimal` thinking levels (`low|medium|high|xhigh|max` only); `gpt-6.3-astra` supports `fast` (`service_tier: "priority"`) and does NOT support `ultrafast` or `pro`.
- **L1 In-Loop Process Review** (`bin/review`, `REVIEW_MODE=multi`): parallel orthogonal reviewers — Logic/Side-Effects/Caller-Audit (`PI_REVIEW_LOGIC_MODEL=openai/gpt-6.3-astra`, `PI_REVIEW_THINKING=high`) + Security/Simplicity/Anti-Over-Engineering (`PI_REVIEW_STYLE_MODEL=openai/gpt-6.2-sol`) with deterministic `file:line` grounding, stable issue IDs (`I1`, `I2`, ...), independent-judgment evidence discipline, and production trust-boundary severity calibration (multi-fault hypothetical coincidences downgraded to non-blocking `low`).
- **Pragmatic Business Arbiter** (`bin/arbiter <id> <round>`, independent AGY agent `pragmatic-arbiter` on `AGY_ARBITER_MODEL=gemini-4-carbon-medium`): automatically intervenes (`round >= ARBITER_MIN_ROUND`, default `1`, `ARBITER_TIMEOUT=420` with outer alarm grace) whenever `gate` is green (`rc=0`) and L1 `review` fails. Holds **direct authority to assert which exceptions/edge-case findings are unnecessary to fix (`rebut`)** while emitting `praise_zh` recognizing strong work by both executor and reviewers:
  - In Round 1, requires concrete `file:line` disproof before rebutting state/transaction/reachable-caller defects while immediately pruning multi-fault speculative noise (`narrow_fix` or `accept_as_is`).
  - `accept_as_is`: all remaining `high`/`med` L1 findings are asserted unnecessary to fix -> immediately marks `READY` without burning another round or inflating diff churn.
  - `narrow_fix` / `simplify_and_fix`: keeps only real business/caller/ledger defects (`must_fix`), strikes dismissed edge cases (`drop_issues` — executor is forbidden from adding defensive code for them), and orders stripping of any defensive state bloat (`simplify_directives`).
  - `escalate`: flags genuine `spec.md` premise conflicts or product trade-offs back to AGY.
- **Standalone Pre-MR Diff Audit** (`bin/mr-review <repo> <base> <head> [--peer <repo>:<ref>] [--spec <spec.md>] [--arbiter <arbiter.json>] [--thinking <high|xhigh>]`): SHA-deduplicated `openai/gpt-6.3-astra` (`high` default, `--thinking xhigh` for high-stakes `master`/payment/cross-repo MRs, `--tools read,grep,find,ls`) audit. Skip re-running standalone `mr-review` on an identical single-repo `(repo, base_sha, head_sha)` already approved by `forge` (`gate` + `L1`/`arbiter`) with no post-forge manual/rebase commits and no unverified `--peer` contract; run once at integration/rebase/direct-edit/`--peer` boundaries with `--spec` and `--arbiter` attached.
- **L2 Top-Level Architectural & Intent Audit** (`bin/audit`): `PI_AUDIT_MODEL=openai/gpt-6.3-astra` (`PI_AUDIT_THINKING=high`; or `--light` / `PI_LIGHT_MODEL=openai/gpt-6.2-sol`), `TOP_AUDIT=0` by default (Gemini-side architectural review is handled natively by AGY on subscription without touching paid Google API keys).
- **Forge Pi Harness Extension** (`ext/forge-harness.ts` + `ext/logic.ts`, auto-loaded via `-e` unless `FORGE_HARNESS_EXT=0`): runs inside headless Pi (`exec` and `review` roles) without modifying Pi core:
  - *Prefix-cache-safe result compaction (`tool_result`)*: caps in-context `bash` (`12KB`, 2KB head + 10KB tail), `read` (`16KB`), and `grep` (`12KB`) before entering history, preserving native Pi `fullOutputPath` on >50KB bash dumps, spilling 12–50KB bash outputs to `logs/<id>/tool-outputs/`, and emitting exact recovery commands (`rg`/`read` offset).
  - *In-round scope guard (`tool_call`, `exec` role)*: blocks out-of-scope or task-criteria `edit`/`write` immediately (exempting exact `tasks/<id>/status.json`), while `bin/gate` remains authoritative post-round.
  - *In-round stagnation brake*: nudges at `3` identical consecutive errors or `35` no-edit turns, and cleanly terminates repeated doom loops at `5` repeats (still allowing a final `status.json` block write).
- **Per-Task Efficiency Ledger & Per-Round Review Streams**: `bin/review` retains `review-logic-r<round>.jsonl` and `review-style-r<round>.jsonl` without overwriting earlier rounds; `bin/run` emits structured head+tail failure feedback (with full `check.out`/`smoke.out` paths, while keeping hidden `accept` paths scrubbed) and writes atomic `logs/<id>/metrics.json` (requests, raw/uncached/cached tokens, cache hit %, compacted/big tool results, and per-reviewer arbiter keep/rebut counts).

**Division of labor**: The user never talks to GPT directly. AGY owns 100% of intent reconstruction, framing, tight specs, hidden/public checks, and final diff acceptance in plain Chinese. Pi is strictly a non-interactive code executor and L1 static code reviewer.

## 0. Frame (before any task exists)
The user names a method ("写个鼠标脚本把 20 个 Excel 拼起来"); what they want is the outcome ("每周有张总表"). Pi will faithfully build whatever the spec says—or spec-game a weak check—so this is where wrong premises and ambiguous intent must be resolved before any code is written. Spend a few minutes in the real code/data first using `run_command` (`rg`/`grep`) and targeted `read_file` calls:
- **Source**: where does the input really come from? If it is derived from something reachable (DB, API, an existing field), go to the source instead of automating the copy.
- **Already there (Occam's Razor)**: grep for what the fix would produce. Is an existing column, flag, state transition, or protocol primitive already computed, passed, or stored? Reuse existing entities before inventing new fields, tables, caches, or parallel state machines.
- **Root-source data over code shims**: if an issue stems from missing/dirty upstream metadata, catalog entries, or configuration, fix the data or ingestion pipeline at the source instead of adding a service-layer fallback branch that masks bad data.
- **End-to-end journey closure**: when changing a domain rule, trace every downstream projection (`entry -> action -> state sync/history/notifications`) so specs close the whole state loop instead of patching isolated endpoints.
- **Premise**: list each factual claim in the request and check the cheap ones in code. Mark the rest unverified.
- **Platform first**: what the CDN/proxy/framework already provides (`CF-Connecting-IP`, `ProxyFix`, DB views) beats hand-rolled logic.
- **Delete before automate**: can the step be removed rather than done faster?
- **Task suitability**: never dispatch open-ended exploration, UX/aesthetic judgment, or vague intent tasks to Pi. Resolve architecture, state transitions, and exact UI/output contracts in AGY first; give Pi only closed, deterministically verifiable coding slices.
- **Sibling decision skills (on-demand only)**: load `design-principles` for genuinely open behavioral/review trade-offs, `project-goals` when success metrics or rollout thresholds conflict, or `empirical-research` when an uncertain diagnosis or fix premise needs falsification first; skip all three on settled, well-scoped coding tasks.

If this finds a shorter path or a false premise, stop and tell the user in a few lines: what they asked, what you found (`file:line`), the alternative, the trade-off. Wait for their choice before writing tasks. If nothing turns up, say so in one line and go on.

## 1. Plan (spend effort here)
Split the goal into small, independently verifiable tasks (keep each task `<=1,500` projected diff lines; split multi-layer full-stack work such as backend/worker protocol + frontend UI into 2 focused tasks so oversized diffs do not dilute L1/arbiter precision). **Write `spec.md` and all instructions/feedback sent to Pi in English** (keep user-facing replies in Chinese). Reserve a collision-free task ID atomically via `~/forge/bin/sched next-id <slug>` (which uses an exclusive `flock` counter across `tasks/` and `logs/` and reaps stale empty reservations; `bin/run` also enforces numeric prefix uniqueness and rejects manual `<NNN>-*` collisions), then populate `~/forge/tasks/<NNN-slug>/` using `write_file`:
- `spec.md` (GPT-6.3/Sol outcome-driven prompting: **start with less** — strip broad style/formatting boilerplate, keep only exact outcomes, verified facts, hard constraints, and observable "Done when" checks):
  - Starts with `## 背景与前提` (the real goal, facts verified in step 0 with `file:line` **on the exact target `base_ref`** — never copy `develop` symbol names blindly onto `master` port specs — plus alternatives rejected and why).
  - Goal, explicit constraints, and observable acceptance criteria in plain, concrete terms (avoid micromanaging intermediate coding steps or repeating repo conventions already in `AGENTS.md`).
  - **Pre-decided defaults**: explicitly state that internal naming, helper structure, and unspecified edge defaults must follow repo conventions (Pi is forbidden from blocking on internal implementation details; only `前提:` with `file:line` or `环境:`/`权限:` may block).
  - **Online compatibility & cohort priors**:
    - Timed experiments/rollouts default to the user's actual registration timestamp (`created_at >= effective_at`, new-user cohort isolation) rather than `server_now >= effective_at` unless explicitly marked as an all-user instant switch; include the discriminating test case where an existing user returns after `effective_at`.
    - Backend policy gates touching client-reported state (locale, version, headers) must cover shipped legacy clients' cold-restore / pre-handshake default values before initialization completes.
    - New CDN/OSS URL constructions must assert against the asset manifest in `check.sh` (and be probed via `HEAD` before live rollout), not just URL string formatting.
    - Multi-currency numeric tables/configs must assert per-tier USD-equivalent lower/upper bounds in `check.sh` and expose USD reference columns in exported deliverables.
    - Async-gated client/server flows must test causal readiness ordering (`t_ready <= t_first_consume`) rather than eventual state convergence alone.
  - **Negative constraints**: explicitly forbid swallowing errors (`try/except`/`catch`), unrequested fallback branches, inventing redundant entities/state layers, weakening existing tests/fixtures, or trading off baseline invariants (latency/behavior) to game a check.
- **Checks** (at least one of `check.sh` or hidden `accept/<id>/check.sh`):
  - `tasks/<id>/check.sh`: executable public acceptance script run with `bash` from the repo root (`forge` automatically symlinks gitignored `.venv`, `node_modules`, `tools/node_modules`, and `local.properties` from `$REPO`). Cover edge cases, invalid input, multiple values. For Python repos, explicitly invoke `~/.local/bin/codex-test-python` or `~/.local/bin/pytest` (never bare `python3` missing packages like `openpyxl`), and run the full `check.sh` once on a clean `base_ref` before `forge/bin/run` so pre-existing stale assertions or missing env deps across any included test suite are caught before burning `BLOCKED` rounds.
  - For tasks at risk of spec gaming (parsers, metric thresholds, perf/size targets, UI parity): put a minimal `tasks/<id>/smoke.sh` for Pi's self-test and put the strict holdout verification in `~/forge/accept/<id>/check.sh` (run only by `bin/gate`; **never** mention `accept/<id>/` in `spec.md` or prompts, and make failure stdout concise without dumping test fixtures).
- `scope` (strongly recommended): one glob per line of files Pi may change, preventing edits to shared test harnesses or unrelated files. **Mandatory pre-scan before writing `scope`**: run a repo-wide `rg` for every modified method/predicate/config symbol (when extending shared enum/registry tuples, scan coexistence/exhaustiveness tests iterating over that registry and include them in both `scope` and `check.sh`; for cross-cutting UI/theme work, scan hardcoded color literals, layout directories, and adapter context-inflation sites across all feature packages) to include **all reachable callers, downstream report/markdown/workbook renderers, plus mock/stub doubles under `tools/` and `tests/`** up front so execution never stalls on `out of scope` or `ESCALATE` whitelist gaps.
- `repo` / `base_ref` (optional): path to an external git repo and starting ref when work targets another repo instead of `~/forge`.
- `model` / `thinking` (optional): per-task executor override (trimmed single line). Leave unset for everyday well-scoped slices (`openai/gpt-6.2-sol` @ `xhigh` + `ultrafast`); write `openai/gpt-6.3-astra` in `tasks/<id>/model` (and `high` or `xhigh` in `tasks/<id>/thinking`) for complex cross-service debugging, heavy migrations, or UI/visual builds.

Ask the user first if a task needs dependency installs, network services, system config, or touches secrets/auth/data deletion.
If work targets another repo instead of `forge` itself, wire `tasks/<id>/repo` (and `base_ref` if not `HEAD`) or put the code under `~/forge`, confirming with the user if unclear.

## 2. Dispatch (Check GPT Saturation First -> Forge or AGY Native Subagent)
Before dispatching, run `~/forge/bin/sched status --json` and verify `~/.pi/agent/gpt-fast-mode.json` has `"ultrafast"` for `"gpt-6.2-sol"` and `"fast"` for `"gpt-6.3-astra"` (never `"ultrafast"` on `gpt-6.3-astra`):
- If `"saturated": false` (`occupied_exec_slots < sol_max_procs`), dispatch up to the available free slots via `forge/bin/run`.
- If `"saturated": true` (`recommended_dispatch == "agy-subagent"`), **do NOT send excess tasks to `forge`/`pi`**; launch AGY native `invoke_subagent` (`TypeName: "self"`, `Workspace: "share"` or isolated worktree) to implement `spec.md` and run `check.sh` directly inside AGY!
Because `pi` calls external model endpoints (`api.openai.com`), set **`BypassSandbox: true`** and **`WaitMsBeforeAsync: 500`** when invoking `forge/bin/run`:

```bash
~/forge/bin/sched next-id <slug>
~/forge/bin/sched status --json
bash ~/forge/bin/run <id>
# Or for bounded sequential/parallel queue within SOL_MAX_PROCS:
bash ~/forge/bin/batch --jobs 2 <id1> <id2>
# Or manually run Carbon pragmatic business arbiter on a review round:
bash ~/forge/bin/arbiter <id> <round>
# Or manually trigger L2 architectural/intent audit:
bash ~/forge/bin/audit [--light] <id>
```

Do not poll with `manage_task` or shell `sleep`; end your turn and wait for AGY's reactive completion notification.
Env knobs (updated defaults): `MAX_ROUNDS` (default `3`), `EXEC_TIMEOUT` seconds (default `1800`), `CHECK_TIMEOUT` seconds (default `600`), `FRESH_ROUNDS` (default `1`, fresh Pi session per round to prevent context rot), `SOL_MAX_PROCS` (default `2`, shared across all Forge executor models), `FORGE_EXEC_SCHED` (`wait` default, `reject` for fail-fast exit `75`, or `off`), `PI_MODEL` (default `openai/gpt-6.2-sol`), `PI_LIGHT_MODEL` (default `openai/gpt-6.2-sol`), `PI_EXEC_MODEL` (default `openai/gpt-6.2-sol`; per-task `tasks/<id>/model`), `PI_EXEC_THINKING` (default `xhigh`; per-task `tasks/<id>/thinking`; `low|medium|high|xhigh|max` only), `PI_EXEC_FALLBACK_MODEL` (default `openai/gpt-6.3-astra` when exec is `sol`, `openai/gpt-6.2-sol` when exec is `astra`; L0 gate / transport failure fallback only), `PI_REVIEW_LOGIC_MODEL` (default `openai/gpt-6.3-astra`), `PI_REVIEW_STYLE_MODEL` (default `openai/gpt-6.2-sol`), `PI_REVIEW_THINKING` (default `high`), `AGY_ARBITER_AGENT` (default `pragmatic-arbiter`), `AGY_ARBITER_MODEL` (default `gemini-4-carbon-medium`), `ARBITER_ENABLED` (default `1`), `ARBITER_MIN_ROUND` (default `1`), `ARBITER_TIMEOUT` (default `420`), `PI_AUDIT_MODEL` (default `openai/gpt-6.3-astra`), `PI_AUDIT_THINKING` (default `high`), `PI_MR_REVIEW_MODEL` (default `openai/gpt-6.3-astra`), `PI_MR_REVIEW_THINKING` (default `high`), `STAGE1_AUDIT_MODEL` (default `openai/gpt-6.3-astra`), `STAGE1_AUDIT_THINKING` (default `high`), `REVIEW_MODE` (`multi` or `single`, default `multi`), `TOP_AUDIT` (default `0`), `TOP_AUDIT_LIGHT` (set `1` to use `openai/gpt-6.2-sol` for L2 audit).

## 3. Accept (AGY translates & guards intent)
Read `~/forge/logs/<id>/summary.txt` via `read_file`:
- **Never forward raw GPT prose/jargon to the user.** AGY inspects and translates outcomes into clear Chinese aligned with the user's original intent.
- `READY` **without** `AUDIT` (1 round, `churn <= 100`, `<= 200KB` diff, 0 gate warnings, 0 med/high review issues) and not high-risk: run `bash ~/forge/bin/merge <id>` (note: external-repo tasks keep branch `task/<id>` in that repo without auto-merging).
- `READY` + `AUDIT` (triggered deterministically by `rounds > 1`, `churn > 100`, `diff_bytes > 200000`, gate `WARN`, or review `med/high` issues), or any high-risk change: **mandatory AGY diff review** (`git -C ~/forge diff $(cat ~/forge/logs/<id>/base) task/<id>`, or in the external repo) and spot-check behavior against the user's real intent before merging.
  - **Anti-over-defensive audit**: check for redundant `try/except`/`catch` swallowing errors, duplicate checks on internal invariants, dead fallback branches, or unnecessary wrappers. Strip them or reject to Pi with exact `file:line` references before merging.
- `PREMISE` line (reviewer thinks the task itself is the wrong approach): do not merge. Check its `file:line` evidence yourself with `read_file`; if it holds, bring it to the user with your recommendation.
- `ESCALATE` (including `no-progress` / `thrashing` early aborts): read `~/forge/logs/<id>/round-*.txt` and the last `review-*.json`; fix `spec.md`/checks, finish the remaining surgical fix directly in AGY, or switch `PI_MODEL=openai/gpt-6.2-sol` rather than blindly retrying the same failing prompt.
- `BLOCKED`: `bin/gate` only permits `前提:` (with `file:line`), `环境:`, or `权限:` blocks (other excuses are rejected automatically). Verify Pi's evidence first and bring a crisp Chinese decision summary to the user.

Never read `~/forge/logs/<id>/*.jsonl` unless debugging the pipeline itself. Run `bash ~/forge/bin/status` to list all tasks.

## 4. Report
Tell the user concisely in Chinese with clickable `file://` links: tasks merged (or branched in external repo), rounds used, what actually changed (verified from diff, not Pi's claim), anything escalated or blocked, and what AGY spot-checked.
