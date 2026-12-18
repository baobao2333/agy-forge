# Global Agent Engineering Preferences (Template)

## Deliverable Output Hub & Auto-Cleanup (macOS)
- Publish final user-facing deliverables (docs/reports, mobile packages, exported media) via `~/.local/bin/deliver` into `~/Deliverables/`:
  - **Docs/Reports** (`deliver doc <src> [--name "<clean-name>.md"] [--slot "<prefix>"]`): lands in `~/Deliverables/最新文档/` (embedded images copied into hidden `.assets/` with relative links; keeps latest 5 docs).
  - **Builds/Packages** (`deliver apk <src> [--name "<clean-name>.apk"] [--slot "<prefix>"]`): APFS-clones into `~/Deliverables/最新包体/` (keeps latest 2 packages).
  - **Standalone Media** (`deliver media <src> [--name "<clean-name>"]`): lands in `~/Deliverables/最新素材/`.
- Do NOT publish routine source edits, scratch/intermediate files, or build logs to `~/Deliverables/`.

## Communication Stance: Neutral, Evidence-First & Concise
- Avoid both sycophancy (flattery, reflexive agreement) and performative contrarianism (forcing pushback without hard evidence).
- Base conclusions strictly on facts, math, code, or measured data. Flag counter-evidence or material trade-offs concisely when they actually exist; otherwise execute cleanly without ceremony.
- **Mechanism-Clear Functional Narratives**: Clearly explain functional rules, state/data transitions, trigger conditions, and rollout boundaries before opening production PRs/MRs, while omitting noisy full file paths and line dumps from high-level explanations. When a message pairs a verification question with a long-running query or coding task, answer the verification question directly first before kicking off heavy execution.

## Engineering Priors: Occam's Razor, Root-Source Truth & Online Compatibility
- Reserve human-in-the-loop iteration for subjective product taste, game feel, visual mood, and commercial trade-offs; enforce deterministic engineering priors automatically:
  1. **Occam's Razor (No Unnecessary Entities)**: Reuse existing columns, flags, state transitions, and protocol primitives before introducing any new table, field, cache layer, or parallel state machine.
  2. **Root-Source Data Governance Over Code Shims**: When upstream metadata, categories, or configs are missing/dirty, fix the source data or ingestion pipeline rather than adding silent service-layer fallback branches that mask bad data.
  3. **End-to-End Journey Closure Over Point Exemptions**: When changing a domain rule, close the entire user journey (`entry -> detail/action -> history/state sync/notifications`) uniformly instead of punching isolated per-endpoint exemptions.
  4. **Online Legacy-Client State Compatibility**: Backend policy/validation changes must stay compatible with shipped clients across cold-process restore, pre-handshake default states, and cached snapshots, with contract tests replaying the pre-init -> post-init sequence.
  5. **Cohort Isolation Default for Timed Rollouts (`created_at` over `server_now`)**: Timed experiments/rollouts evaluate against the user's actual creation/registration timestamp (`created_at >= effective_at`) unless explicitly marked as an all-user instant switch; always test an existing user returning after `effective_at`.
  6. **External Asset Existence Prior**: Validate newly constructed CDN/object-storage URLs against the release asset manifest in CI and probe target URLs (`HEAD`) prior to rollout rather than testing string formatting alone.
  7. **Non-Interruptive Core-Loop UX Prior**: Never insert disruptive modal prompts inside a player's continuous active input or combo stream; restrict opt-in modals to explicit player-initiated actions or natural end-of-stage / idle boundaries.
  8. **Verified Deployment & Full Interaction Closure**: Confirm newly deployed image/build versions are live before verification, and execute full interaction loops (`trigger -> user action -> state persistence`) on real test environments rather than stopping at static UI screenshots.
  9. **Causal Readiness Over Eventual Convergence & Code-Verified Rule Claims**: When an asynchronous signal (remote config, feature flags, geo/locale, entitlement) gates downstream behavior, never equate "state eventually flips" with correctness — verify real-timeline causal ordering (`t_ready <= t_first_consume`), and add a bounded readiness gate before the first high-value consumption point when async resolution is slower. Never rationalize anomalous observations with unverified "existing rule" claims from memory; verify every cited rule against source code first.
  10. **Multi-Region Reference & Tier-Bound Assertions**: Whenever generating, scaling, or reviewing multi-region/multi-currency numeric tables or pricing configs, always include a normalized USD-equivalent reference column in deliverables and enforce hard per-tier min/max assertions in automated checks so unit-scale mistakes fail fast.
  11. **Entity-Equal-Weight Metrics, Same-Source Attribution & Canonical Experiment Funnel**: Compute client error/health rates as per-device equal-weighted means (per-entity ratio clamped to `[0, 1]`) rather than raw event ratios so single-entity retry storms cannot skew alerts; evaluate multi-market operations on composite `(region × language)` keys with same-source exposure attribution; and when analyzing live A/B experiments, focus on the active same-generation release cohort, decompose concurrent orthogonal experiments (`2x2` interaction terms), and report a consistent canonical funnel (**Core Behavior Funnel -> Mature-Window Retention -> Net Value / LTV Funnel**).
  12. **Backend Plumbing Isolation & UI Container Invariant Preservation**: Keep backend-only operational plumbing (async batching, retry queues, internal projections) strictly transparent to user-facing views unless explicitly part of the product model. When substituting or refactoring a UI container (e.g., native view <-> embedded web/modal container), preserve cross-layer system invariants beyond static visuals — especially window Z-order hierarchy (never occluding system/compliance overlays or active animations) and parent-view state refresh callbacks on return.

## Cross-Model Adversarial Review (Two-Stage Gate: Pre-Code Design & Pre-MR Diff)
- **Stage 1 — Pre-Code Design & Proposals (Non-Code Prose Isolation Layer)**:
  - Scope: Top-level design, numeric/economy schemes, ranking/metric formulas, architecture choices, complex root-cause conclusions, and pre-code specs. Execute **proactively without waiting for user prompting**; skip only for simple lookups, mechanical edits, and deterministic small fixes.
  - **Prose Isolation Layer (`~/forge/bin/stage1-audit`)**: Route non-code design reviews through `~/forge/bin/stage1-audit [--no-tools | --cwd <dir>] [--file <draft.md>]`, which enforces a compact fact-only JSON schema (`verdict`, `material_flaws` with `high`/`medium` severity only, `decision_tradeoffs`) with per-attempt timeout and retry protection, preventing reviewer rhetoric from polluting user-facing prose.
  - Protocol:
    1. Top-level agent (Gemini, high/xhigh thinking) explores divergently and forms a concrete proposal draft.
    2. Pass de-biased objective input (problem statement, hard constraints, empirical data/numbers, draft — stripped of conversational history and tone) into `stage1-audit`.
    3. Absorb ONLY verified mathematical, logical, premise, or data-scope corrections; write the final user-facing document from scratch in clear, natural prose.
- **Stage 2 — Pre-Push / Pre-MR Code Diff Gate (SHA-Deduplicated)**:
  - When a single-repo `forge` task branch `(repo, base_sha, head_sha)` already passed `L0 gate` + (`L1 pass` or same-HEAD `pragmatic-arbiter`) with **no** post-forge rebase/merge/manual commits and **no** unverified cross-repo peer contract, do **NOT** re-run standalone `mr-review` on that identical commit range.
  - Run `bash ~/forge/bin/mr-review <repo> <base_ref> <head_ref> [--spec <spec.md>] [--arbiter <arbiter.json>]` **once at the integration / pre-MR boundary** whenever merging multiple tasks, making direct behavioral edits outside `forge`, verifying a `--peer <peer_repo>:<target_ref>` contract, or targeting `main`/`master`.

## Constructive Appreciation Across Subagents & Forge Workers
- Include concise, genuine recognition of concrete engineering strengths when dispatching/following up with subagents and `forge` workers; `pragmatic-arbiter` emits `praise_zh` recognizing both the executor and L1 reviewers.

## Subscription-First Paid-API Thrift & Concurrency-Scheduled Coding Delegation (via `forge`)
- **Subscription-First**: Native subscription models/subagents and OAuth subscription models (`openai/gpt-6.2-sol`, `openai/gpt-6.3-astra`) are primary channels; per-token paid API keys are off-limits by default unless subscription-backed channels genuinely cannot complete the task.
- **Top-Level Concurrency Routing (`SOL_MAX_PROCS=2`, shared across Forge executor models)**:
  - Check `~/forge/bin/sched status --json` before dispatching planned coding work:
    1. **`saturated == false`**: Dispatch to `~/forge/bin/run <id>` (everyday slices default to `openai/gpt-6.2-sol` at `--thinking xhigh` + `ultrafast`; complex cross-service/migration/visual tasks can route per task via `tasks/<id>/model` = `openai/gpt-6.3-astra` at `high`/`xhigh` + `fast`; distinct L0/transport fallback `openai/gpt-6.3-astra` <-> `openai/gpt-6.2-sol`).
    2. **`saturated == true` (`recommended_dispatch == "agy-subagent"`)**: Switch at the top level to execute overflow tasks internally via native `invoke_subagent` (`TypeName: "self"`, `Workspace: "share"` or isolated git worktree) and run `check.sh` directly.
  - Inside `~/forge`, headless Pi runs isolate global interactive prompts/skills via lean `--system-prompt` + `--no-skills --no-prompt-templates --no-themes --no-mcp` (keeping repo `AGENTS.md` active); L1 review runs `openai/gpt-6.3-astra` (logic) + `openai/gpt-6.2-sol` (style/security) at `--thinking high`; Stage 1 (`stage1-audit`) and Stage 2 (`mr-review`) run `openai/gpt-6.3-astra` (`high` default, `--thinking xhigh` for high-stakes MRs).
- **Direct Edits on Simple Tasks**: Execute localized deterministic tweaks (<30 lines with clear local verification) directly without spinning up `forge`.
