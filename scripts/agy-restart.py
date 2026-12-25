#!/usr/bin/env python3
"""agy-restart / restart: Close the active `agy` CLI TUI and seamlessly relaunch
it in-place continuing the exact current conversation.

Supports 4 invocation surfaces:
  1. `/restart` inside `agy` TUI (via `~/.gemini/config/skills/restart/SKILL.md` -> `agy-restart --schedule`)
  2. `!restart` inside `agy` TUI `!` shell mode (0-token instant restart)
  3. `agy restart` via `~/.zshrc` `agy()` shell wrapper
  4. `restart` / `agy-restart` from an interactive shell (`--tty`, `--pid`, `--dry-run`)
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shlex
import signal
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)
NON_TUI_SUBCOMMANDS = {
    "acp",
    "agent",
    "agents",
    "changelog",
    "conversations",
    "help",
    "install",
    "login",
    "logout",
    "mcp",
    "mic-serve",
    "models",
    "plugin",
    "plugins",
    "remote-control",
    "restart",
    "server",
    "update",
    "usage",
}
STRIP_BOOL_FLAGS = {"-c", "--continue", "--new-project"}
STRIP_VALUE_FLAGS = {"-r", "--resume", "--conversation", "-i", "--prompt-interactive"}
IDLE_SHELL_NAMES = {"zsh", "-zsh", "bash", "-bash", "fish", "-fish", "sh", "-sh"}


@dataclass
class ProcInfo:
    pid: int
    ppid: int
    pgid: int
    tty: str  # short tty name like 'ttys002' or '??'
    stat: str
    comm: str


def app_data_dir() -> Path:
    env_dir = os.environ.get("ANTIGRAVITY_APP_DATA_DIR", "").strip()
    if env_dir:
        return Path(env_dir)
    return Path.home() / ".gemini" / "antigravity-cli"


def restart_state_dir() -> Path:
    d = app_data_dir() / "restart"
    d.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(d, 0o700)
    except OSError:
        pass
    return d


def resolve_agy_exe() -> str:
    env_exe = os.environ.get("ANTIGRAVITY_AGENTAPI_EXE", "").strip()
    if env_exe and os.access(env_exe, os.X_OK):
        return env_exe
    local_bin = Path.home() / ".local" / "bin" / "agy"
    if local_bin.exists() and os.access(local_bin, os.X_OK):
        return str(local_bin)
    for p in os.environ.get("PATH", "").split(os.pathsep):
        cand = Path(p) / "agy"
        if cand.exists() and os.access(cand, os.X_OK):
            return str(cand)
    return str(local_bin)


def normalize_tty(tty: str) -> str:
    t = tty.strip()
    if t.startswith("/dev/"):
        t = t[len("/dev/") :]
    return t


def run_capture(cmd: List[str], timeout: float = 4.0) -> Tuple[int, str]:
    try:
        res = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=timeout,
            check=False,
        )
        return res.returncode, res.stdout
    except Exception:
        return 1, ""


def list_processes() -> Dict[int, ProcInfo]:
    rc, out = run_capture(["ps", "-axo", "pid=,ppid=,pgid=,tty=,stat=,comm="])
    procs: Dict[int, ProcInfo] = {}
    if rc != 0:
        return procs
    for line in out.splitlines():
        parts = line.strip().split(None, 5)
        if len(parts) < 6:
            continue
        try:
            pid = int(parts[0])
            ppid = int(parts[1])
            pgid = int(parts[2])
        except ValueError:
            continue
        procs[pid] = ProcInfo(
            pid=pid,
            ppid=ppid,
            pgid=pgid,
            tty=normalize_tty(parts[3]),
            stat=parts[4],
            comm=parts[5],
        )
    return procs


def get_pid_lstart(pid: int) -> str:
    rc, out = run_capture(["ps", "-o", "lstart=", "-p", str(pid)])
    return out.strip() if rc == 0 else ""


def get_pid_args(pid: int) -> str:
    rc, out = run_capture(["ps", "-o", "args=", "-p", str(pid)])
    return out.strip() if rc == 0 else ""


def get_pid_cwd(pid: int) -> str:
    rc, out = run_capture(["lsof", "-w", "-a", "-p", str(pid), "-d", "cwd", "-Fn"])
    if rc == 0:
        for line in out.splitlines():
            if line.startswith("n/"):
                return line[1:]
    return os.getcwd()


def is_interactive_agy_candidate(proc: ProcInfo, raw_args: str) -> bool:
    if proc.tty in ("", "??", "-"):
        return False
    exe_base = os.path.basename(proc.comm)
    try:
        tokens = shlex.split(raw_args) if raw_args else []
    except ValueError:
        tokens = raw_args.split()
    if tokens:
        exe_base = os.path.basename(tokens[0])
    if exe_base != "agy":
        return False
    # Exclude headless print mode and non-TUI subcommands.
    i = 1
    while i < len(tokens):
        tok = tokens[i]
        if tok in ("-p", "--print", "--prompt", "--help", "-h", "--version", "-v"):
            return False
        if tok.startswith("--print=") or tok.startswith("--prompt="):
            return False
        if not tok.startswith("-"):
            if tok in NON_TUI_SUBCOMMANDS:
                return False
            break
        if tok in (
            "--add-dir",
            "--agent",
            "--conversation",
            "-r",
            "--resume",
            "--effort",
            "-i",
            "--prompt-interactive",
            "--input-format",
            "--json-schema",
            "--log-file",
            "--mode",
            "--model",
            "--output-format",
            "--print-timeout",
            "--project",
            "--settings",
            "--hub-port",
        ):
            i += 2
            continue
        i += 1
    return True


def inspect_open_agy_files(pid: int) -> Tuple[List[str], List[str]]:
    """Return (presence_lock_uuids, open_conversation_db_uuids) held by `pid`."""
    rc, out = run_capture(["lsof", "-w", "-a", "-p", str(pid), "-Fn"])
    locks: List[str] = []
    dbs: List[str] = []
    if rc != 0:
        return locks, dbs
    for line in out.splitlines():
        if not line.startswith("n/"):
            continue
        path = line[1:]
        if "/presence/" in path and path.endswith(".lock"):
            stem = Path(path).stem
            if UUID_RE.match(stem) and stem not in locks:
                locks.append(stem)
        elif "/conversations/" in path and path.endswith(".db"):
            stem = Path(path).stem
            if UUID_RE.match(stem) and stem not in dbs:
                dbs.append(stem)
    return locks, dbs


def pick_latest_root_conversation(
    candidates: Optional[List[str]] = None, exclude_locked: bool = False
) -> Optional[str]:
    db_path = app_data_dir() / "conversation_summaries.db"
    if not db_path.exists():
        return candidates[0] if candidates else None
    locked: set[str] = set()
    if exclude_locked:
        presence_dir = app_data_dir() / "presence"
        if presence_dir.is_dir():
            rc, out = run_capture(["lsof", "-w", "+D", str(presence_dir), "-Fn"])
            if rc == 0:
                for line in out.splitlines():
                    if line.startswith("n/") and line.endswith(".lock"):
                        locked.add(Path(line[1:]).stem)
    try:
        uri = f"file:{db_path}?mode=ro"
        conn = sqlite3.connect(uri, uri=True, timeout=1.5)
        try:
            cur = conn.cursor()
            if candidates:
                placeholders = ",".join("?" for _ in candidates)
                cur.execute(
                    f"""
                    SELECT conversation_id
                    FROM conversation_summaries
                    WHERE conversation_id IN ({placeholders})
                      AND COALESCE(nesting_depth, 0) = 0
                    ORDER BY updated_at DESC
                    LIMIT 1
                    """,
                    tuple(candidates),
                )
                row = cur.fetchone()
                if row and row[0]:
                    return str(row[0])
                return candidates[0]
            else:
                cur.execute(
                    """
                    SELECT conversation_id
                    FROM conversation_summaries
                    WHERE app_data_dir = 'antigravity-cli'
                      AND COALESCE(nesting_depth, 0) = 0
                      AND COALESCE(title, '') NOT LIKE '%forge-arbiter%'
                    ORDER BY updated_at DESC
                    LIMIT 25
                    """
                )
                for (cid,) in cur.fetchall():
                    if cid and UUID_RE.match(str(cid)) and str(cid) not in locked:
                        return str(cid)
        finally:
            conn.close()
    except Exception:
        return candidates[0] if candidates else None
    return None


def parse_startup_conversation_arg(raw_args: str) -> Optional[str]:
    try:
        tokens = shlex.split(raw_args)
    except ValueError:
        tokens = raw_args.split()
    for idx, tok in enumerate(tokens):
        for prefix in ("--conversation=", "--resume=", "-r="):
            if tok.startswith(prefix):
                val = tok[len(prefix) :].strip()
                if UUID_RE.match(val):
                    return val
        if tok in ("--conversation", "--resume", "-r") and idx + 1 < len(tokens):
            val = tokens[idx + 1].strip()
            if UUID_RE.match(val):
                return val
    return None


def build_relaunch_args(raw_args: str, conversation_id: str) -> List[str]:
    try:
        tokens = shlex.split(raw_args) if raw_args else []
    except ValueError:
        tokens = raw_args.split()
    kept: List[str] = []
    i = 1
    while i < len(tokens):
        tok = tokens[i]
        if tok in STRIP_BOOL_FLAGS:
            i += 1
            continue
        if tok in STRIP_VALUE_FLAGS:
            i += 2
            continue
        if any(tok.startswith(f + "=") for f in STRIP_VALUE_FLAGS):
            i += 1
            continue
        kept.append(tok)
        i += 1
    kept.append(f"--conversation={conversation_id}")
    return kept


def find_target_agy(
    explicit_pid: Optional[int], explicit_tty: Optional[str]
) -> Tuple[Optional[ProcInfo], str, bool]:
    """Returns (target_proc, raw_args, trusted_env_context)."""
    procs = list_processes()
    candidates: Dict[int, Tuple[ProcInfo, str]] = {}
    for pid, proc in procs.items():
        if "agy" not in proc.comm.lower():
            continue
        raw_args = get_pid_args(pid)
        if is_interactive_agy_candidate(proc, raw_args):
            candidates[pid] = (proc, raw_args)

    if explicit_pid is not None:
        if explicit_pid not in candidates:
            raise RuntimeError(f"PID {explicit_pid} 不是正在运行的交互式 agy 终端实例。")
        proc, raw_args = candidates[explicit_pid]
        return proc, raw_args, False

    if explicit_tty:
        norm = normalize_tty(explicit_tty)
        matches = [(p, a) for p, a in candidates.values() if p.tty == norm]
        if not matches:
            raise RuntimeError(f"终端 /dev/{norm} 上未找到正在运行的 agy 实例。")
        matches.sort(key=lambda item: item[0].pid, reverse=True)
        return matches[0][0], matches[0][1], False

    # 1. Walk ancestor PPID chain (handles `/restart` inside standalone `agy` and `!restart`).
    cur = os.getppid()
    visited: set[int] = set()
    while cur > 1 and cur not in visited:
        visited.add(cur)
        if cur in candidates:
            proc, raw_args = candidates[cur]
            return proc, raw_args, True
        parent = procs.get(cur)
        if not parent:
            break
        cur = parent.ppid

    # 2. Shared-server mode: tool runs under background `agy server`, match TUI by env root conversation lock.
    env_cid = (
        os.environ.get("ANTIGRAVITY_ROOT_CONVERSATION_ID", "").strip()
        or os.environ.get("ANTIGRAVITY_CONVERSATION_ID", "").strip()
    )
    if env_cid and UUID_RE.match(env_cid):
        for proc, raw_args in candidates.values():
            locks, _ = inspect_open_agy_files(proc.pid)
            if env_cid in locks:
                return proc, raw_args, True
        for proc, raw_args in candidates.values():
            if parse_startup_conversation_arg(raw_args) == env_cid:
                return proc, raw_args, True

    # 3. Same controlling TTY check (e.g., subshell on the same TTY).
    for fd in (0, 1, 2):
        try:
            if os.isatty(fd):
                my_tty = normalize_tty(os.ttyname(fd))
                matches = [(p, a) for p, a in candidates.values() if p.tty == my_tty]
                if matches:
                    matches.sort(key=lambda item: item[0].pid, reverse=True)
                    return matches[0][0], matches[0][1], False
                break
        except OSError:
            continue

    return None, "", False


def resolve_target_conversation(
    target_pid: int, raw_args: str, trusted_env: bool
) -> Tuple[str, str]:
    locks, dbs = inspect_open_agy_files(target_pid)
    env_root = (
        os.environ.get("ANTIGRAVITY_ROOT_CONVERSATION_ID", "").strip()
        or os.environ.get("ANTIGRAVITY_CONVERSATION_ID", "").strip()
    )
    if not UUID_RE.match(env_root):
        env_root = ""

    if len(locks) == 1:
        return locks[0], "presence_lock"
    if len(locks) > 1:
        if trusted_env and env_root in locks:
            return env_root, "presence_lock+env"
        picked = pick_latest_root_conversation(locks)
        if picked:
            return picked, "presence_lock_db"

    if trusted_env and env_root:
        return env_root, "env_root_conversation_id"

    if dbs:
        picked = pick_latest_root_conversation(dbs)
        if picked:
            return picked, "open_conversation_db"

    startup_cid = parse_startup_conversation_arg(raw_args)
    if startup_cid:
        return startup_cid, "startup_argv"

    raise RuntimeError(
        f"无法从目标 agy 进程 (PID {target_pid}) 确认当前绑定的会话 ID，已安全中止以防切错会话。"
    )


def is_presence_lock_held(conversation_id: str) -> bool:
    lock_file = app_data_dir() / "presence" / f"{conversation_id}.lock"
    if not lock_file.exists():
        return False
    rc, out = run_capture(["lsof", "-w", "--", str(lock_file)])
    return rc == 0 and bool(out.strip())


def wait_for_lock_release(conversation_id: str, timeout: float = 3.5) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not is_presence_lock_held(conversation_id):
            return True
        time.sleep(0.1)
    return not is_presence_lock_held(conversation_id)


def query_conversation_run_state(
    ls_address: str, csrf_token: str, conversation_id: str
) -> Tuple[str, str]:
    """Returns (status_kind, run_state). status_kind in {'ok', 'closed', 'error'}."""
    url = f"http://{ls_address}/product.v1.ConversationService/GetConversation"
    body = json.dumps({"conversationId": conversation_id}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Connect-Protocol-Version": "1",
            "x-antigravity-csrf-token": csrf_token,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=1.5) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            state = payload.get("state") or {}
            return "ok", str(state.get("runState") or "")
    except urllib.error.URLError as exc:
        reason = str(getattr(exc, "reason", exc))
        if "Connection refused" in reason or "reset" in reason.lower():
            return "closed", ""
        return "error", reason
    except Exception as exc:
        return "error", str(exc)


def pid_matches_lstart(pid: int, expected_lstart: str) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass
    actual = get_pid_lstart(pid)
    return bool(actual) and actual == expected_lstart


def wait_for_idle_shell_on_tty(
    tty_short: str, expected_shell_pid: int, target_pid: int, timeout: float = 3.5
) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        rc, out = run_capture(["ps", "-t", tty_short, "-o", "pid=,stat=,comm="])
        if rc == 0:
            fg_procs: List[Tuple[int, str]] = []
            target_alive = False
            for line in out.splitlines():
                parts = line.strip().split(None, 2)
                if len(parts) < 3:
                    continue
                try:
                    p = int(parts[0])
                except ValueError:
                    continue
                st, cm = parts[1], os.path.basename(parts[2])
                if p == target_pid:
                    target_alive = True
                if "+" in st:
                    fg_procs.append((p, cm))
            if not target_alive and fg_procs:
                if all(
                    p == expected_shell_pid or cm in IDLE_SHELL_NAMES
                    for p, cm in fg_procs
                ):
                    return True
        time.sleep(0.12)
    return False


def write_tty_notice(tty_short: str, message: str) -> None:
    dev_path = f"/dev/{tty_short}"
    try:
        fd = os.open(dev_path, os.O_WRONLY | os.O_NOCTTY | os.O_NONBLOCK)
        try:
            os.write(fd, message.encode("utf-8", errors="replace"))
        finally:
            os.close(fd)
    except OSError:
        pass


def inject_into_terminal(tty_short: str, launch_cmd: str) -> str:
    dev_tty = f"/dev/{tty_short}"

    # 1. tmux pane owning dev_tty
    rc, out = run_capture(
        [
            "tmux",
            "list-panes",
            "-a",
            "-F",
            "#{pane_tty}\t#{pane_id}\t#{pane_current_command}",
        ],
        timeout=2.0,
    )
    if rc == 0 and out.strip():
        for line in out.splitlines():
            cols = line.split("\t")
            if len(cols) >= 3 and cols[0].strip() == dev_tty:
                pane_id, pane_cmd = cols[1].strip(), cols[2].strip()
                if pane_cmd in IDLE_SHELL_NAMES:
                    r1, _ = run_capture(["tmux", "send-keys", "-t", pane_id, "-l", launch_cmd])
                    r2, _ = run_capture(["tmux", "send-keys", "-t", pane_id, "Enter"])
                    if r1 == 0 and r2 == 0:
                        return f"tmux:{pane_id}"

    # 2. macOS Terminal.app
    rc_term, _ = run_capture(["pgrep", "-x", "Terminal"])
    if rc_term == 0:
        osa_terminal = r'''
on run argv
    set targetTty to item 1 of argv
    set launchCmd to item 2 of argv
    tell application "Terminal"
        repeat with w in windows
            repeat with t in tabs of w
                if (tty of t as text) is targetTty then
                    repeat 20 times
                        if (busy of t) is false then exit repeat
                        delay 0.1
                    end repeat
                    if (busy of t) is true then
                        return "BUSY"
                    end if
                    do script launchCmd in t
                    return "OK"
                end if
            end repeat
        end repeat
    end tell
    return "NOT_FOUND"
end run
'''
        rc_osa, out_osa = run_capture(
            ["osascript", "-e", osa_terminal, dev_tty, launch_cmd], timeout=5.0
        )
        verdict = out_osa.strip()
        if rc_osa == 0 and verdict == "OK":
            return "Terminal.app"

    # 3. iTerm2 (OS foreground-PGID check has already verified an idle shell on dev_tty)
    rc_iterm, _ = run_capture(["pgrep", "-x", "iTerm2"])
    if rc_iterm == 0:
        osa_iterm = r'''
on run argv
    set targetTty to item 1 of argv
    set launchCmd to item 2 of argv
    tell application "iTerm2"
        repeat with w in windows
            repeat with t in tabs of w
                repeat with s in sessions of t
                    if (tty of s as text) is targetTty then
                        tell s to write text launchCmd
                        return "OK"
                    end if
                end repeat
            end repeat
        end repeat
    end tell
    return "NOT_FOUND"
end run
'''
        rc_osa, out_osa = run_capture(
            ["osascript", "-e", osa_iterm, dev_tty, launch_cmd], timeout=5.0
        )
        if rc_osa == 0 and out_osa.strip() == "OK":
            return "iTerm2"

    return ""


def run_detached_supervisor(plan: dict, wait_for_turn_idle: bool, force: bool) -> None:
    log_path = restart_state_dir() / "restart.log"

    def log(msg: str) -> None:
        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        try:
            with open(log_path, "a", encoding="utf-8") as fp:
                fp.write(f"[{ts}] {msg}\n")
        except OSError:
            pass

    target_pid = int(plan["target_pid"])
    target_lstart = str(plan["target_lstart"])
    shell_pid = int(plan["shell_pid"])
    tty_short = str(plan["tty"])
    cwd = str(plan["cwd"])
    exe = str(plan["exe"])
    relaunch_args = list(plan["relaunch_args"])
    conv_id = str(plan["conversation_id"])
    ls_addr = str(plan.get("ls_address") or "")
    csrf_tok = str(plan.get("csrf_token") or "")

    log(
        f"Supervisor started: pid={target_pid} tty={tty_short} conv={conv_id} "
        f"wait_idle={wait_for_turn_idle} force={force}"
    )

    # Step 1: Wait for active agent turn to become RUN_STATE_IDLE so final message commits to SQLite.
    if wait_for_turn_idle and ls_addr and csrf_tok:
        time.sleep(0.75)
        idle_confirmed = False
        deadline = time.monotonic() + 25.0
        last_state = ""
        while time.monotonic() < deadline:
            if not pid_matches_lstart(target_pid, target_lstart):
                log("Target process exited while waiting for idle; aborting duplicate signal.")
                return
            kind, rstate = query_conversation_run_state(ls_addr, csrf_tok, conv_id)
            last_state = f"{kind}:{rstate}"
            if kind == "ok" and rstate == "RUN_STATE_IDLE":
                idle_confirmed = True
                break
            if kind == "closed":
                log("Language server closed before idle confirmation; aborting supervisor.")
                return
            time.sleep(0.25)

        if not idle_confirmed and not force:
            log(f"Turn did not reach RUN_STATE_IDLE within 25s (last={last_state}); aborting safe restart.")
            write_tty_notice(
                tty_short,
                f"\r\n[agy-restart] 当前回合在 25 秒内未进入空闲态 ({last_state})，为防丢消息已取消自动重启；空闲后可执行 !restart。\r\n",
            )
            return
    else:
        # `!restart` or external shell call: brief pause so the caller subprocess exits cleanly.
        time.sleep(0.3)

    if not pid_matches_lstart(target_pid, target_lstart):
        log("Target process no longer matches lstart; aborting.")
        return

    # Step 2: Write atomic respawn ticket for `~/.zshrc` `agy()` wrapper.
    ticket_path = restart_state_dir() / f"tty-{tty_short}.json"
    tmp_ticket = restart_state_dir() / f".tty-{tty_short}.json.tmp.{os.getpid()}"
    ticket_payload = {
        "target_pid": target_pid,
        "shell_pid": shell_pid,
        "tty": tty_short,
        "cwd": cwd,
        "exe": exe,
        "args": relaunch_args,
        "conversation_id": conv_id,
        "created_at": time.time(),
        "expires_at": time.time() + 35.0,
    }
    try:
        fd = os.open(str(tmp_ticket), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fp:
            json.dump(ticket_payload, fp, ensure_ascii=False)
        os.replace(str(tmp_ticket), str(ticket_path))
    except Exception as exc:
        log(f"Failed writing ticket: {exc}")

    # Step 3: Gracefully stop `target_pid` (SIGTERM -> restores terminal termios & flushes SQLite WAL).
    log(f"Sending SIGTERM to PID {target_pid}")
    try:
        os.kill(target_pid, signal.SIGTERM)
    except ProcessLookupError:
        pass

    term_deadline = time.monotonic() + 4.5
    while time.monotonic() < term_deadline:
        if not pid_matches_lstart(target_pid, target_lstart):
            break
        time.sleep(0.1)

    if pid_matches_lstart(target_pid, target_lstart):
        log(f"Escalating to SIGHUP on PID {target_pid}")
        try:
            os.kill(target_pid, signal.SIGHUP)
        except ProcessLookupError:
            pass
        hup_deadline = time.monotonic() + 1.5
        while time.monotonic() < hup_deadline:
            if not pid_matches_lstart(target_pid, target_lstart):
                break
            time.sleep(0.1)

    if pid_matches_lstart(target_pid, target_lstart) and force:
        log(f"Force-escalating to SIGKILL on PID {target_pid}")
        try:
            os.kill(target_pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        time.sleep(0.2)

    if pid_matches_lstart(target_pid, target_lstart):
        log(f"Target PID {target_pid} did not exit; cleaning up ticket and aborting relaunch.")
        try:
            ticket_path.unlink(missing_ok=True)
        except OSError:
            pass
        return

    # Step 4: Wait briefly for `~/.zshrc` `agy()` wrapper to consume ticket natively.
    time.sleep(0.55)
    claimed_by_sup = restart_state_dir() / f".tty-{tty_short}.sup.{os.getpid()}"
    try:
        os.replace(str(ticket_path), str(claimed_by_sup))
    except FileNotFoundError:
        log("Ticket was consumed by ~/.zshrc agy() wrapper; native loop handled relaunch.")
        return
    except OSError as exc:
        log(f"Ticket claim error ({exc}); aborting fallback injection.")
        return
    finally:
        try:
            claimed_by_sup.unlink(missing_ok=True)
        except OSError:
            pass

    # Step 5: Legacy unwrapped shell tab fallback — gate on confirmed lock release AND idle shell.
    manual_cmd = f"cd {shlex.quote(cwd)} && agy " + " ".join(
        shlex.quote(a) for a in relaunch_args
    )
    if not wait_for_lock_release(conv_id, timeout=4.0):
        log(f"Presence lock for {conv_id} still held after 4s; printing manual command.")
        write_tty_notice(
            tty_short,
            f"\r\n[agy-restart] 会话锁尚未释放，请手动执行以继续当前会话:\r\n  {manual_cmd}\r\n",
        )
        return

    if not wait_for_idle_shell_on_tty(
        tty_short, expected_shell_pid=shell_pid, target_pid=target_pid, timeout=3.5
    ):
        log(f"TTY {tty_short} did not return to an idle shell; printing manual command.")
        write_tty_notice(
            tty_short,
            f"\r\n[agy-restart] 检测到终端未处于空闲 Shell，请手动执行:\r\n  {manual_cmd}\r\n",
        )
        return

    # Source ~/.zshrc first so this existing tab upgrades into the native `agy()` wrapper for future restarts!
    zshrc = shlex.quote(str(Path.home() / ".zshrc"))
    inject_cmd = f"source {zshrc} >/dev/null 2>&1; {manual_cmd}"
    via = inject_into_terminal(tty_short, inject_cmd)
    if via:
        log(f"Relaunched conversation {conv_id} on /dev/{tty_short} via {via}")
    else:
        log(f"No terminal automation matched /dev/{tty_short}; printed manual command.")
        write_tty_notice(
            tty_short,
            f"\r\n[agy-restart] 已关闭旧进程，请执行以下命令继续当前会话:\r\n  {manual_cmd}\r\n",
        )


def spawn_detached_supervisor(
    plan: dict, wait_for_turn_idle: bool, force: bool
) -> int:
    pid = os.fork()
    if pid > 0:
        # Reap intermediate child immediately so no zombie is left.
        _, _ = os.waitpid(pid, 0)
        return 0
    try:
        os.setsid()
        pid2 = os.fork()
        if pid2 > 0:
            os._exit(0)
        os.chdir("/")
        os.umask(0o077)
        # Close all inherited fds >= 3 so `run_command` pipes close immediately without blocking!
        try:
            max_fd = os.sysconf("SC_OPEN_MAX")
            if max_fd < 0 or max_fd > 4096:
                max_fd = 4096
        except Exception:
            max_fd = 1024
        os.closerange(3, max_fd)
        devnull = os.open(os.devnull, os.O_RDWR)
        for target_fd in (0, 1, 2):
            if devnull != target_fd:
                os.dup2(devnull, target_fd)
        if devnull > 2:
            os.close(devnull)
        run_detached_supervisor(plan, wait_for_turn_idle=wait_for_turn_idle, force=force)
    except Exception:
        pass
    finally:
        os._exit(0)


def consume_ticket_cli(tty_arg: str, caller_shell_pid: Optional[int]) -> int:
    """Atomically claim `tty-<tty>.json` for `~/.zshrc` `agy()` wrapper, wait for
    presence lock release, and print NUL-delimited `cwd\\0exe\\0arg1\\0...`."""
    tty_short = normalize_tty(tty_arg)
    if not tty_short or tty_short in ("??", "not a tty"):
        return 1
    ticket_path = restart_state_dir() / f"tty-{tty_short}.json"
    claim_path = restart_state_dir() / f".tty-{tty_short}.wrap.{os.getpid()}"
    try:
        os.replace(str(ticket_path), str(claim_path))
    except OSError:
        return 1

    try:
        data = json.loads(claim_path.read_text(encoding="utf-8"))
    except Exception:
        return 1
    finally:
        try:
            claim_path.unlink(missing_ok=True)
        except OSError:
            pass

    if float(data.get("expires_at") or 0) < time.time():
        return 1
    rec_shell = int(data.get("shell_pid") or 0)
    if caller_shell_pid and rec_shell and caller_shell_pid != rec_shell:
        return 1

    conv_id = str(data.get("conversation_id") or "")
    if conv_id and UUID_RE.match(conv_id):
        if not wait_for_lock_release(conv_id, timeout=4.0):
            sys.stderr.write(
                f"[agy-restart] 会话 {conv_id} 的锁超时未释放，已中止自动拉起。\n"
            )
            return 2

    cwd = str(data.get("cwd") or os.getcwd())
    exe = str(data.get("exe") or resolve_agy_exe())
    args = [str(x) for x in (data.get("args") or [])]
    out_items = [cwd, exe] + args
    sys.stdout.buffer.write(b"\0".join(s.encode("utf-8") for s in out_items) + b"\0")
    sys.stdout.buffer.flush()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="restart",
        description="关闭当前 agy 终端实例并在原地继续当前会话重启新版 agy。",
    )
    parser.add_argument("--dry-run", action="store_true", help="仅打印解析出的重启计划，不终止进程")
    parser.add_argument(
        "--schedule",
        action="store_true",
        help="供 /restart 技能在模型回合中调用：等待回合进入 IDLE 后再平滑关闭并重启",
    )
    parser.add_argument("--now", action="store_true", help="立即平滑关闭并重启（不等待模型回合）")
    parser.add_argument("--force", action="store_true", help="超时时允许强制结束旧进程")
    parser.add_argument("--pid", type=int, default=None, help="指定要重启的 agy 进程 PID")
    parser.add_argument("--tty", type=str, default=None, help="指定要重启的终端（如 ttys002）")
    parser.add_argument(
        "--consume-ticket",
        nargs="+",
        metavar=("TTY", "SHELL_PID"),
        help=argparse.SUPPRESS,
    )
    args = parser.parse_args()

    if args.consume_ticket:
        tty_val = args.consume_ticket[0]
        sh_pid = int(args.consume_ticket[1]) if len(args.consume_ticket) > 1 and args.consume_ticket[1].isdigit() else None
        return consume_ticket_cli(tty_val, sh_pid)

    exe = resolve_agy_exe()
    try:
        target_proc, raw_args, trusted_env = find_target_agy(args.pid, args.tty)
    except RuntimeError as exc:
        sys.stderr.write(f"[agy-restart] {exc}\n")
        return 2

    # Direct interactive terminal mode when no `agy` is running on this TTY:
    if target_proc is None:
        latest_cid = pick_latest_root_conversation(exclude_locked=True)
        cmd_args = [f"--conversation={latest_cid}"] if latest_cid else ["--continue"]
        if args.dry_run:
            print(
                json.dumps(
                    {
                        "mode": "direct_launch",
                        "exe": exe,
                        "relaunch_args": cmd_args,
                        "conversation_id": latest_cid,
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 0
        if not (sys.stdin.isatty() and sys.stdout.isatty()):
            sys.stderr.write("[agy-restart] 当前不在交互式终端且未检测到运行中的 agy 实例。\n")
            return 2
        sys.stderr.write(
            f"[agy-restart] 当前终端无运行中的 agy，正在启动并恢复最近会话 ({latest_cid or '--continue'})...\n"
        )
        os.execv(exe, [exe] + cmd_args)
        return 0

    try:
        conv_id, conv_source = resolve_target_conversation(
            target_proc.pid, raw_args, trusted_env
        )
    except RuntimeError as exc:
        sys.stderr.write(f"[agy-restart] {exc}\n")
        return 2

    target_lstart = get_pid_lstart(target_proc.pid)
    cwd = get_pid_cwd(target_proc.pid)
    relaunch_args = build_relaunch_args(raw_args, conv_id)

    in_agent_turn = os.environ.get("ANTIGRAVITY_AGENT") == "1"
    wait_idle = bool((args.schedule or (in_agent_turn and not args.now)) and trusted_env)
    ls_addr = os.environ.get("ANTIGRAVITY_LS_ADDRESS", "").strip() if trusted_env else ""
    csrf_tok = os.environ.get("ANTIGRAVITY_CSRF_TOKEN", "").strip() if trusted_env else ""

    plan = {
        "mode": "in_place_restart",
        "target_pid": target_proc.pid,
        "target_lstart": target_lstart,
        "shell_pid": target_proc.ppid,
        "tty": target_proc.tty,
        "cwd": cwd,
        "exe": exe,
        "conversation_id": conv_id,
        "conversation_source": conv_source,
        "relaunch_args": relaunch_args,
        "wait_for_turn_idle": wait_idle,
        "ls_address": ls_addr,
        "csrf_token": csrf_tok,
    }

    if args.dry_run:
        safe_plan = {k: v for k, v in plan.items() if k != "csrf_token"}
        safe_plan["has_csrf_token"] = bool(csrf_tok)
        print(json.dumps(safe_plan, ensure_ascii=False, indent=2))
        return 0

    spawn_detached_supervisor(plan, wait_for_turn_idle=wait_idle, force=args.force)
    print(
        f"[agy-restart] 已安排平滑重启: TTY=/dev/{target_proc.tty}, PID={target_proc.pid}, 会话={conv_id}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
