# Forge 多智能体任务看板与执行系统

这是一套面向高并发真实业务研发的 **“顶层意图收敛 + 共享槽位异构调度（`gpt-6.2-sol` / 按任务 `gpt-6.3-astra` / AGY 原生子 Agent） + 正交跨模型审查 + 务实业务仲裁（含双向正向激励）”** 闭环研发架构。

## 从工单开始

在装有 Codex 桌面端、Pi、AGY、Git、jq 和 Python 3.11+ 的 Mac 上运行 `forge-runtime/bin/board open`，打开 [本机看板](http://127.0.0.1:43821/)。`status` 查看服务，`restart` 更新本机服务，`stop` 停止看板。启动前确认本机工具已登录。看板只监听本机，运行时沿用已有模型配置和账户额度。

```text
一句话工单 → Codex 整理目标与验收项 → 只读核对代码和范围
          → Forge 隔离开发 → 检查、审查、必要时仲裁
          → 独立 PROVE → 待我确认 → 已完成
                 └ 可复现失败 → 在已有成果上返修一次 → 复验
```

- 干净的 Git 项目默认使用隔离分支。仓库有未提交改动时先保留现场，明确要求原地修改或不提交时沿用本地执行。查进度、分析和单独验收不派开发。
- 跨仓工单按仓库分别建立子任务，同单顺序执行，不同工单共用原有调度器。旧 AGY 会话的 Forge 子任务仍挂在原工单下。
- 一个请求只启动一次开发。检查点包括派工前的基线、Forge 产出的提交、独立验收结果和用户签收。服务重启后读取已有执行结果，不自动重发写入任务。
- 通过验收后仍需明确确认。确认只关闭工单。合并、推送和部署需另行授权。
- 从开发机同步发行文件可运行 `python3 scripts/sync-board.py`，用 `--check` 比对。仅同步源码和测试。禁止打包本机工单、会话、凭据和业务仓库。

下文描述保留的 AGY 原生入口及其调度方式。看板工单在 Forge 返回后独立验收，不执行下图的合并操作。

## 核心解决的痛点

1. **纯单模型高并发瓶颈与能力错配**：所有编码子任务全推给单一主力模型（如 `openai/gpt-6.2-sol`）在多终端/批量并发时易触发上游限流、连接重置或排队阻塞；而跨服务排错、大型重构迁移或前端视觉构建等高难度任务又需要按任务直派更强的 `openai/gpt-6.3-astra`。
2. **审查过度防御与多轮空转**：静态代码审查模型倾向于提出“多重极端故障叠加假设”（如操作中途切实验组 + 滚动发布未排空），若缺乏业务裁判，执行器会不断堆砌冗余状态层与宽泛 `try/catch`，拖慢研发速度并污染代码。
3. **机械催办缺乏正向反馈**：长链路多 Agent 协作中若只有冷冰冰的报错打回，缺乏对具体工程亮点与审查贡献的认可。

---

## 整体架构图

```mermaid
flowchart TD
    U["开发者需求 / 线上问题"] --> AGY["AGY 顶层架构师 (Gemini)<br/>0. 代码取证与意图重构<br/>1. 编写确定性 spec.md + 公开/隐藏验收门禁"]
    AGY -->|"复杂方案 / 数值 / 架构"| S1["Stage 1 跨模型方案对抗评审<br/>GPT-6.3-Astra (high, 去偏输入 + 文本隔离)"]
    S1 --> AGY
    AGY -->|"派发前探测共享槽位 (sched status --json)"| PROBE{"GPT 槽位是否空闲?<br/>(occupied < SOL_MAX_PROCS=2)"}

    PROBE -->|"空闲 (saturated=false)"| SOL["Forge 执行器 (共享 flock 租约 + headless 隔离)<br/>日常默认: openai/gpt-6.2-sol (xhigh, ultrafast)<br/>高难按任务直派: openai/gpt-6.3-astra (high/xhigh, fast)"]
    PROBE -->|"已满载 (saturated=true)"| SUB["顶层切换 AGY 原生 Subagent<br/>(invoke_subagent self, 独立工作区执行 + 本地 check.sh)"]

    SOL --> GATE["L0 确定性脚本门禁 (bin/gate)<br/>scope 边界 + smoke.sh / check.sh + 隐藏 holdout 验收"]
    SUB --> MERGE

    GATE -->|"L0 失败 / 停滞"| FB["L0 兜底修复重试<br/>(传输故障快切 / 末轮异构互备 gpt-6.3-astra ↔ gpt-6.2-sol)"]
    FB --> SOL

    GATE -->|"L0 全绿 (rc=0)"| REV["L1 正交过程审查 (bin/review)<br/>审查者 A: gpt-6.3-astra (逻辑 / 下游调用方 / 规格合规)<br/>审查者 B: gpt-6.2-sol (安全 / 反过度防御)"]

    REV -->|"pass (无 high/med)"| READY["READY 可合入分支<br/>记录 approved_head"]
    REV -->|"fail (含 high/med 争议项)"| ARB["务实业务仲裁官 pragmatic-arbiter<br/>(gemini-4-carbon-medium, 只读快照隔离)"]

    ARB -->|"全部属低概率假设 -> accept_as_is"| READY
    ARB -->|"剥离过度防御 + 仅修真实缺陷 + 双向夸奖 praise_zh"| SOL
    ARB -->|"spec 前提冲突 / 越界 -> escalate"| AGY

    READY -->|"单任务无额外提交"| MERGE["直接验收合入 (SHA 去重免重审)"]
    READY -->|"多分支集成 / 跨仓契约 / 直改"| MR["Stage 2 预合并独立审计 (bin/mr-review)<br/>gpt-6.3-astra (high / xhigh), 携带 --spec 与 --arbiter"]
    MR --> MERGE
```

---

## 关键机制设计

### 1. 顶层双订阅异构分流与按任务选模（`bin/sched` + `bin/run`）
- **为什么不在底层做饱和切模或切付费 API**：当 GPT 并发槽位已满时，继续往同一套 GPT 账号塞任务仍会挤占并发窗口且损失异构性；而切付费按量 API 又会产生额外成本。最优解是在 **AGY 顶层编排器直接切换**，用 AGY 自带的原生 `subagent`（Gemini 订阅）内部并行消化溢出任务。
- **日常 `gpt-6.2-sol` + 按任务直派 `gpt-6.3-astra`（共享 `SOL_MAX_PROCS=2` 槽位）**：
  - `bin/sched` 维护编号锁文件 `sol-slot-1.lock .. sol-slot-N.lock`（默认 `SOL_MAX_PROCS=2`，跨 `sol` 与 `astra` 共享，以 `O_CREAT | O_RDWR` **不带 `O_TRUNC`** 打开，`FD_CLOEXEC` 防止孙进程泄漏文件描述符），同时提供 `bin/sched next-id <slug>` 跨并发会话原子分配无冲突任务序号（`NNN-slug`）。
  - 派单前 AGY 调用 `bin/sched status --json` 毫秒级读取 `saturated` 与 `recommended_dispatch`：未满载派给 Forge —— 边界清晰的日常切片默认跑 `openai/gpt-6.2-sol`（`xhigh` + `ultrafast`），跨服务排错、重型迁移或前端视觉任务可在 `tasks/<id>/model` 声明 `openai/gpt-6.3-astra`（配 `tasks/<id>/thinking` 为 `high`/`xhigh` + `fast`）；已满载（`recommended_dispatch == "agy-subagent"`）则由 AGY 在顶层拉起原生 `invoke_subagent(TypeName="self", Workspace="share")` 独立完成编码与 `check.sh` 验收。
  - **Headless 提示词隔离**：所有非交互 Pi 调用统一使用面向 GPT-6.3 对齐的精简 `--system-prompt` 并开启 `--no-skills --no-prompt-templates --no-themes --no-mcp`（保留目标仓库 `AGENTS.md` 生效），避免交互式全局配置污染自动化任务。
  - Forge 内部若出现并发轮次争用（如多轮重试或 `bin/batch`），默认按 `FORGE_EXEC_SCHED=wait` 在 `flock` 租约上干净排队（或设 `reject` 快速返回 `75`），不做底层 GPT 饱和互切。
  - **上游故障与 L0 异构兜底**：仅在出现未恢复的上游传输故障（`429` / `503` / `ETIMEDOUT` / `ECONNRESET`）或 L0 门禁失败时，才自动切换至异构备用模型（`gpt-6.2-sol` <-> `gpt-6.3-astra`）并用完整 `spec.md` 开新会话重试。

### 2. 首轮即介入的务实业务仲裁（`pragmatic-arbiter` / `gemini-4-carbon-medium`）
- 在只读分离快照（隐藏 `.git` 与私有 holdout 验收脚本）上独立运行；上下文打包时自动内联阻塞问题目标行 `±45` 行带行号源码切片，并将关联文件的 diff 置顶排在海量配置/数据表之前，避免大体积 diff 截断引发多轮翻页超时。
- **首轮证据纪律与多轮记忆**：第 1 轮起即介入（`ARBITER_MIN_ROUND=1`）；对核心事务、状态变更与可达 UI 调用链问题要求具体 `file:line` 反证才可驳回，同时当场剪除多重低概率巧合假设（若全部为过度防御项直接判 `accept_as_is` 结束循环）。上一轮已驳回的 `drop_issues` 会自动注入后续 L1 审查上下文防止反复翻旧账；若裁定的 `must_fix` 超出任务 `scope`，第 1 轮后直接升级交回 AGY，不白烧下一轮。
- **反膨胀与最小改动面指令（`simplify_directives` + `drop_issues`）**：明令禁止执行器为已驳回的边缘假设编写防御分支或冗余状态层，并约束修复严格收敛在目标路由/分支内。
- **双向具体正向激励（`praise_zh`）**：每轮仲裁结合真实代码亮点同时肯定执行者（如状态拆分干净、矩阵测试扎实）与审查者（如精准追踪游标或调用链边界），并传递至下一轮反馈与 `summary.txt`。

### 3. Stage 1 / Stage 2 双门禁与 SHA 去重
- **Stage 1（编码前方案对抗，`bin/stage1-audit`）**：顶层设计、数值经济模型与复杂根因结论在落代码前，将去偏后的客观约束与草案交由 `openai/gpt-6.3-astra`（默认 `high`，内置单次超时与断流自动重试）独立挑刺，并以结构化 JSON 隔离审稿口吻。
- **Stage 2（合并前 SHA 去重审计，`bin/mr-review`）**：由 `openai/gpt-6.3-astra` 执行（默认 `high`，高风险合入可用 `--thinking xhigh`，内置超时自动重试）。已通过单仓 `forge`（`L0 gate` + `L1/arbiter`）且无后续手工/变基提交的同一 `(repo, base_sha, head_sha)` **不再重复跑 `mr-review`**；仅在多任务合并、跨仓 `--peer` 契约核验或直改分支时执行一次，并透传 `--spec` 与 `--arbiter` 防止重翻已裁决项。
- **参数化契约矩阵优先于多轮 LLM 猜想**：对多地区 × 多实验组等组合逻辑，优先编写秒级参数化矩阵单测放入 `check.sh`，替代慢速人工回归与多轮审查。

### 4. Forge 专用 Pi 扩展层与单任务效率账本（`ext/forge-harness.ts` + `logs/<id>/metrics.json`）
- **前缀缓存友好的工具输出瘦身（`tool_result` 钩子）**：在工具结果进入对话历史 `H_j` **之前**按 UTF-8 行边界收口（100% 保留前缀缓存命中率）：`bash` 默认上限 12KB（保留前 2KB + 后 10KB，12–50KB 全量落盘至 `logs/<id>/tool-outputs/` 并给 `rg`/`read` 恢复命令；超 50KB 时保留 Pi 原生 `fullOutputPath` 全量指针不覆盖）；`read`（16KB）直接给出精确 `offset`/`limit` 续读指引不冗余落盘；`grep`（12KB）提示收窄检索范围。
- **轮内实时护栏（`tool_call` + `turn_end` 钩子）**：执行期 `edit`/`write` 落盘前实时校验 `tasks/<id>/scope` 与工作树边界（精确豁免规范路径 `tasks/<id>/status.json`，锁死规格/验收文件与越界源码，事后仍由 `bin/gate` 作最终权威）；同时监测连续同类报错（3 次纠偏提醒、5 次早停且仍允许写最终阻塞状态）与长轮次无编辑空转，防止单轮长时间空耗并发槽位。
- **单任务效率账本与分轮审查留存**：`bin/review` 按轮次保存 `review-logic-r*.jsonl` / `review-style-r*.jsonl` 不再覆盖前轮；`bin/run` 失败回注升级为“首 12 行 + 尾 20 行 + 完整日志路径”（隐藏验收严格脱敏），并在任务结束时原子输出 `logs/<id>/metrics.json`（总请求数、未缓存/缓存命中率、原始 Token、大输出与压缩次数、各审查者仲裁保留率与耗时），接入每晚复盘汇总脚本。

---

## 目录结构

- [`agy-config/GEMINI.example.md`](agy-config/GEMINI.example.md)：AGY 顶层全局协作规范模板（含两阶段对抗门禁、情绪价值规范、Forge 调度规则与工具链自检原则）。
- [`agents/pragmatic-arbiter.md`](agents/pragmatic-arbiter.md)：`pragmatic-arbiter`（Gemini 4 Carbon Medium）务实业务仲裁 Agent 定义。
- [`skills/forge/SKILL.md`](skills/forge/SKILL.md)：`forge` 技能定义（Frame -> Plan -> Scheduled Dispatch -> Accept）。
- [`skills/design-principles/SKILL.md`](skills/design-principles/SKILL.md)、[`skills/project-goals/SKILL.md`](skills/project-goals/SKILL.md)、[`skills/empirical-research/SKILL.md`](skills/empirical-research/SKILL.md)：派单前按需加载的三项顶层决策技能（行为与审查取舍、指标冲突与放量门槛、竞争假设证伪）。
- [`skills/restart/SKILL.md`](skills/restart/SKILL.md) 与 [`scripts/agy-restart.py`](scripts/agy-restart.py)：`/restart` 原地无缝会话重启技能与独立守护脚本（轮询当前轮次进入 `RUN_STATE_IDLE` 后安全退出并在原终端恢复同一会话）。
- [`forge-runtime/`](forge-runtime/README.md)：完整可运行的 `forge` 核心引擎、零外部依赖 Pi 扩展与离线全链路测试套件（`bin/sched`、`bin/run`、`bin/gate`、`bin/review`、`bin/arbiter`、`bin/mr-review`、`bin/stage1-audit`、`bin/audit`、`bin/batch`、`ext/forge-harness.ts`、`ext/logic.ts`、`tests/test_forge_harness.ts`、`tests/test_arbiter_pipeline.sh`）。
- [`scripts/agy-daily-retro-remind.py`](scripts/agy-daily-retro-remind.py)：每晚 19:30 自动汇总当日活跃会话、Forge 轮次/耗时与 `metrics.json` 效率账本指标的只读复盘提醒脚本。

## 快速自检

无需配置任何外部 API Key，即可在本地用内置离线 Mock 运行完整单元测试（16 项）与全链路回归测试（13 大场景，含共享 `sol`/`astra` 并发槽位租约、`gpt-6.3-astra` 按任务路由与 thinking 校验、Pi 扩展接线与工具压缩/越界拦截/停滞刹车、headless 隔离、分轮审查日志与 `metrics.json` 效率账本、上游故障快切、Carbon 剪枝与多轮 `drop_issues` 回注、超时重试、防篡改快照与信号回收）：

```bash
node --test forge-runtime/tests/test_forge_harness.ts
bash forge-runtime/tests/test_arbiter_pipeline.sh
```
