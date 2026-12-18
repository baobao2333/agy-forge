#!/usr/bin/env python3
"""Generate a read-only daily coding & Forge stats brief and send a macOS evening retro notification."""

from __future__ import annotations

import datetime
import json
import sqlite3
import subprocess
from pathlib import Path


def _escape_osascript(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"').replace("\r", " ").replace("\n", " ")


def _notify(title: str, subtitle: str, message: str, sound: str = "Glass") -> None:
    script = (
        f'display notification "{_escape_osascript(message)}" '
        f'with title "{_escape_osascript(title)}" '
        f'subtitle "{_escape_osascript(subtitle)}" '
        f'sound name "{_escape_osascript(sound)}"'
    )
    subprocess.run(["/usr/bin/osascript", "-e", script], capture_output=True, check=False)


def _query_db_root_sessions(db_path: Path, start_utc: str) -> tuple[set[str], set[str], bool]:
    """Return (active_root_ids, non_root_or_arbiter_ids, db_ok)."""
    active: set[str] = set()
    excluded: set[str] = set()
    for uri in (f"file:{db_path}?mode=ro", f"file:{db_path}?mode=ro&immutable=1"):
        try:
            conn = sqlite3.connect(uri, uri=True, timeout=3.0)
            cur = conn.cursor()
            cur.execute(
                """
                SELECT conversation_id, title, preview, nesting_depth, last_modified_time
                FROM conversation_summaries
                """
            )
            for cid, title, preview, depth, last_mod in cur.fetchall():
                blob = f"{title or ''} {preview or ''}"
                if (depth or 0) != 0 or "forge-arbiter" in blob:
                    excluded.add(cid)
                    continue
                if (last_mod or "") >= start_utc:
                    active.add(cid)
            conn.close()
            return active, excluded, True
        except Exception:
            continue
    return active, excluded, False


def _count_sessions_today(today_local: datetime.date) -> int | None:
    local_tz = datetime.datetime.now().astimezone().tzinfo
    start_local = datetime.datetime.combine(today_local, datetime.time.min, tzinfo=local_tz)
    end_local = start_local + datetime.timedelta(days=1)
    start_utc_space = start_local.astimezone(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    start_utc_iso = start_local.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    end_utc_iso = end_local.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    start_epoch = start_local.timestamp()

    seen: set[str] = set()
    excluded: set[str] = set()
    any_source_ok = False

    for app_dir in ("antigravity", "antigravity-cli"):
        db_path = Path.home() / ".gemini" / app_dir / "conversation_summaries.db"
        if db_path.exists():
            db_active, db_excl, ok = _query_db_root_sessions(db_path, start_utc_space)
            excluded |= db_excl
            seen |= db_active
            any_source_ok = any_source_ok or ok

    # Transcript fallback/verification (immune to SQLite WAL locks during active coding sessions).
    for app_dir in ("antigravity", "antigravity-cli"):
        brain_dir = Path.home() / ".gemini" / app_dir / "brain"
        if not brain_dir.is_dir():
            continue
        any_source_ok = True
        for cdir in brain_dir.iterdir():
            if not cdir.is_dir():
                continue
            cid = cdir.name
            if cid in seen or cid in excluded:
                continue
            tpath = cdir / ".system_generated" / "logs" / "transcript.jsonl"
            try:
                if not tpath.exists() or tpath.stat().st_mtime < start_epoch:
                    continue
                head_checked = False
                has_user_turn_today = False
                with tpath.open("r", encoding="utf-8", errors="replace") as fp:
                    for line in fp:
                        if not head_checked:
                            head_checked = True
                            if "forge-arbiter" in line[:800]:
                                excluded.add(cid)
                                break
                        if '"USER_EXPLICIT"' not in line or '"USER_INPUT"' not in line:
                            continue
                        obj = json.loads(line)
                        ts = obj.get("created_at") or ""
                        if start_utc_iso <= ts < end_utc_iso:
                            has_user_turn_today = True
                            break
                if has_user_turn_today and cid not in excluded:
                    seen.add(cid)
            except Exception:
                continue

    seen -= excluded
    return len(seen) if any_source_ok else None


def _forge_stats_today(today_str: str) -> tuple[int, float, int, list[str], dict[str, float | int]]:
    logs_dir = Path.home() / "forge" / "logs"
    empty_ledger: dict[str, float | int] = {
        "with_metrics": 0,
        "ready": 0,
        "exec_requests": 0,
        "exec_raw_tokens": 0,
        "exec_uncached": 0,
        "exec_cache_read": 0,
        "exec_cache_write": 0,
        "review_raw_tokens": 0,
        "big_results": 0,
        "compacted_results": 0,
    }
    if not logs_dir.is_dir():
        return 0, 0.0, 0, [], empty_ledger
    count = 0
    total_min = 0.0
    multi_round = 0
    highlights: list[str] = []
    ledger = dict(empty_ledger)
    for entry in sorted(logs_dir.iterdir(), key=lambda p: p.stat().st_mtime):
        if not entry.is_dir() or entry.name.startswith("."):
            continue
        files = [f for f in entry.iterdir() if f.is_file()]
        if not files:
            continue
        end_ts = max(f.stat().st_mtime for f in files)
        if datetime.datetime.fromtimestamp(end_ts).strftime("%Y-%m-%d") != today_str:
            continue
        run_files = [f for f in files if f.name != "base" and not f.name.startswith(".")] or files
        start_ts = min(f.stat().st_mtime for f in run_files)
        dur = max(0.1, (end_ts - start_ts) / 60.0)
        count += 1
        total_min += dur
        if (entry / "round-2.txt").exists():
            multi_round += 1
        metric_note = ""
        mpath = entry / "metrics.json"
        if mpath.is_file():
            try:
                m = json.loads(mpath.read_text(encoding="utf-8", errors="replace"))
                if isinstance(m, dict):
                    ex = m.get("exec") if isinstance(m.get("exec"), dict) else {}
                    rv = m.get("review") if isinstance(m.get("review"), dict) else {}
                    ledger["with_metrics"] += 1
                    if m.get("outcome") == "READY":
                        ledger["ready"] += 1
                    reqs = int(ex.get("requests", 0) or 0)
                    raw_tok = int(ex.get("raw_tokens", 0) or 0)
                    rev_tok = int(rv.get("raw_tokens", 0) or 0)
                    compacted = int(ex.get("compacted_tool_results", 0) or 0)
                    ledger["exec_requests"] += reqs
                    ledger["exec_raw_tokens"] += raw_tok
                    ledger["exec_uncached"] += int(ex.get("uncached_input", 0) or 0)
                    ledger["exec_cache_read"] += int(ex.get("cache_read", 0) or 0)
                    ledger["exec_cache_write"] += int(ex.get("cache_write", 0) or 0)
                    ledger["review_raw_tokens"] += rev_tok
                    ledger["big_results"] += int(ex.get("big_tool_results_gt15k", 0) or 0)
                    ledger["compacted_results"] += compacted
                    metric_note = f" | {m.get('outcome', '?')} · {reqs} req · {(raw_tok + rev_tok) / 1e6:.2f}M tok · compact={compacted}"
            except Exception:
                pass
        highlights.append(f"- `{entry.name}`：{dur:.1f} 分钟{metric_note}")
    return count, total_min, multi_round, highlights, ledger


def main() -> int:
    now = datetime.datetime.now().astimezone()
    today_str = now.strftime("%Y-%m-%d")
    sessions_cnt = _count_sessions_today(now.date())
    forge_cnt, forge_min, multi_cnt, highlights, ledger = _forge_stats_today(today_str)

    if sessions_cnt == 0 and forge_cnt == 0:
        # Quiet day with zero activity: skip noisy notification.
        return 0

    sessions_label = str(sessions_cnt) if sessions_cnt is not None else "unknown"
    avg_min = (forge_min / forge_cnt) if forge_cnt else 0.0
    out_dir = Path.home() / ".gemini" / "antigravity-cli" / "daily-retro"
    out_dir.mkdir(parents=True, exist_ok=True)
    brief_path = out_dir / f"retro-{today_str}.md"

    ledger_lines: list[str] = []
    if ledger["with_metrics"]:
        tot_in = int(ledger["exec_uncached"]) + int(ledger["exec_cache_read"]) + int(ledger["exec_cache_write"])
        hit_pct = (100.0 * int(ledger["exec_cache_read"]) / tot_in) if tot_in else 0.0
        tot_tok_m = (int(ledger["exec_raw_tokens"]) + int(ledger["review_raw_tokens"])) / 1e6
        avg_req = int(ledger["exec_requests"]) / int(ledger["with_metrics"])
        ledger_lines.append(
            f"- 今日 Forge 效率账本（{ledger['with_metrics']} 单含指标，READY {ledger['ready']}）："
            f"总 Token {tot_tok_m:.2f}M（执行 {int(ledger['exec_raw_tokens'])/1e6:.2f}M / 审查 {int(ledger['review_raw_tokens'])/1e6:.2f}M），"
            f"单均请求 {avg_req:.1f} 次，执行缓存命中 {hit_pct:.1f}%，工具瘦身 {ledger['compacted_results']} 次 / >15KB {ledger['big_results']} 次"
        )

    lines = [
        f"# 每日工作复盘速览（{today_str}）",
        "",
        f"- 生成时间：{now.strftime('%Y-%m-%d %H:%M:%S %Z')}",
        f"- 今日活跃主会话：**{sessions_label}** 个",
        f"- 今日 Forge 任务：**{forge_cnt}** 单（累计 {forge_min:.1f} 分钟，单均 {avg_min:.1f} 分钟，多轮 {multi_cnt}/{forge_cnt}）",
        *ledger_lines,
        "",
        "## 建议复盘三问",
        "1. 今天哪些隐性工程先验（线上存量兼容、奥卡姆剃刀、源头数据治理）还没写进全局规则或 <10s 契约单测？",
        "2. 今天是否存在拖慢节奏的重复审查或无效返工？",
        "3. 监控脚本与自动化工具链今天是否有误报/漏报需要微调？",
    ]
    if highlights:
        lines.extend(["", "## 今日 Forge 任务明细", *highlights[-15:]])
    if now.weekday() == 4:
        lines.extend(
            [
                "",
                "## 周五公开版 Forge 汇总提醒",
                "- 今日为周五：复盘确认后可运行 `~/.local/bin/publish-public-forge --dry-run` 预览本周纯通用架构演进，确认无赛道细节后执行 `--push` 从私有库脱敏分支汇总发布至公开库 `baobao2333/agy-forge`。",
            ]
        )
    brief_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    friday_tag = " · 周五可发公开汇总" if now.weekday() == 4 else ""
    subtitle = f"今日 {sessions_label} 个会话 · Forge {forge_cnt} 单 (均值 {avg_min:.1f}m){friday_tag}"
    msg = "花 5 分钟在 AGY 发一句「复盘一下今日工作」，把新发现的先验沉淀进规则 ✨"
    _notify("AGY 每日研发复盘提醒", subtitle, msg, sound="Glass")
    print(
        json.dumps(
            {"date": today_str, "sessions": sessions_cnt if sessions_cnt is not None else "unknown", "forge_tasks": forge_cnt, "brief": str(brief_path)},
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
