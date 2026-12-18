# Shared helpers for forge scripts. Source from bash after setting id.
[ -n "${BASH_SOURCE[0]:-}" ] || { echo "lib.sh must be sourced from bash" >&2; return 1; }
FORGE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
task="$FORGE/tasks/$id"
wt="$FORGE/worktrees/$id"
state="$FORGE/logs/$id"
accept_dir="$FORGE/accept/$id"
mkdir -p "$state"

PI_MODEL="${PI_MODEL:-openai/gpt-6.2-sol}"
PI_LIGHT_MODEL="${PI_LIGHT_MODEL:-openai/gpt-6.2-sol}"

_exec_model_env_set="${PI_EXEC_MODEL+1}"
_exec_thinking_env_set="${PI_EXEC_THINKING+1}"
if [ -z "$_exec_model_env_set" ] && [ -f "$task/model" ]; then
  _task_model="$(head -1 "$task/model" | tr -d '[:space:]')"
  [ -n "$_task_model" ] && PI_EXEC_MODEL="$_task_model"
fi
if [ -z "$_exec_thinking_env_set" ] && [ -f "$task/thinking" ]; then
  _task_thinking="$(head -1 "$task/thinking" | tr -d '[:space:]')"
  [ -n "$_task_thinking" ] && PI_EXEC_THINKING="$_task_thinking"
fi

PI_EXEC_MODEL="${PI_EXEC_MODEL:-openai/gpt-6.2-sol}"
PI_EXEC_THINKING="${PI_EXEC_THINKING:-xhigh}"
SOL_MAX_PROCS="${SOL_MAX_PROCS:-2}"
FORGE_EXEC_SCHED="${FORGE_EXEC_SCHED:-wait}"
FORGE_SCHED_DIR="${FORGE_SCHED_DIR:-$FORGE/logs/.sched}"

if [ -z "${PI_EXEC_FALLBACK_MODEL:-}" ]; then
  if [ "$PI_EXEC_MODEL" = "openai/gpt-6.2-sol" ]; then
    PI_EXEC_FALLBACK_MODEL="openai/gpt-6.3-astra"
  else
    PI_EXEC_FALLBACK_MODEL="openai/gpt-6.2-sol"
  fi
fi
PI_REVIEW_LOGIC_MODEL="${PI_REVIEW_LOGIC_MODEL:-openai/gpt-6.3-astra}"
PI_REVIEW_STYLE_MODEL="${PI_REVIEW_STYLE_MODEL:-openai/gpt-6.2-sol}"
PI_REVIEW_THINKING="${PI_REVIEW_THINKING:-high}"
PI_REVIEW_MODEL="${PI_REVIEW_MODEL:-$PI_REVIEW_LOGIC_MODEL}"
PI_AUDIT_MODEL="${PI_AUDIT_MODEL:-openai/gpt-6.3-astra}"
PI_AUDIT_THINKING="${PI_AUDIT_THINKING:-high}"

FORGE_EXEC_SYSTEM_PROMPT="${FORGE_EXEC_SYSTEM_PROMPT:-You are an autonomous non-interactive software engineering agent running inside Forge.
Follow repository conventions and project instructions (AGENTS.md) in the workspace.
Bias toward action within scope: verify changes by running checks, and if your chosen approach hits an obstacle within task scope, pivot to another approach and continue unless the spec, an applicable policy, or a genuine technical dependency independently requires that condition. Never silently substitute a different deliverable.
Keep output concise and factual; omit greetings, emojis, and conversational filler.}"

FORGE_REVIEW_SYSTEM_PROMPT="${FORGE_REVIEW_SYSTEM_PROMPT:-You are an independent, read-only technical auditor running inside Forge. Never modify files.
Evaluate every claim, diff, and assumption on verified evidence from code, data, or arithmetic. When reasoning holds, pass or defend it; when evidence contradicts an assumption, challenge it directly with exact proof.
Distinguish investigation context from your final output: omit search traces, internal deliberations, greetings, emojis, and boilerplate, and strictly follow the requested output format.}"

AGY_BIN="${AGY_BIN:-$(command -v agy 2>/dev/null || echo "$HOME/.local/bin/agy")}"
AGY_ARBITER_AGENT="${AGY_ARBITER_AGENT:-pragmatic-arbiter}"
AGY_ARBITER_MODEL="${AGY_ARBITER_MODEL:-gemini-4-carbon-medium}"
ARBITER_ENABLED="${ARBITER_ENABLED:-1}"
ARBITER_MIN_ROUND="${ARBITER_MIN_ROUND:-1}"
ARBITER_TIMEOUT="${ARBITER_TIMEOUT:-420}"
TOP_AUDIT="${TOP_AUDIT:-0}"

# pi_run <timeout_s> <log> <pi args...>: run pi non-interactively with headless prompt/tool isolation and hard timeout
pi_run() {
  local to="$1" log="$2"; shift 2
  local margs=() sargs=() eargs=()
  local enabled=0
  local has_model=0 has_sys=0 arg
  for arg in "$@"; do
    [ "$arg" = "--model" ] && has_model=1
    [ "$arg" = "--system-prompt" ] && has_sys=1
  done
  if [ "$has_model" = 0 ] && [ -n "${PI_MODEL:-}" ]; then
    margs=(--model "$PI_MODEL")
  fi
  if [ "$has_sys" = 0 ]; then
    sargs=(--system-prompt "${FORGE_PI_SYSTEM_PROMPT:-$FORGE_REVIEW_SYSTEM_PROMPT}")
  fi
  if [ -f "$FORGE/ext/forge-harness.ts" ] && [ "${FORGE_HARNESS_EXT:-1}" != 0 ]; then
    eargs=(-e "$FORGE/ext/forge-harness.ts")
    enabled=1
  fi
  FORGE_HARNESS_ENABLED="$enabled" FORGE_HARNESS_ROLE=review FORGE_STATE_DIR="$state" \
    perl -e 'alarm shift; exec @ARGV' "$to" pi -p --mode json \
    --no-skills --no-prompt-templates --no-themes --no-mcp \
    ${sargs[@]+"${sargs[@]}"} ${margs[@]+"${margs[@]}"} ${eargs[@]+"${eargs[@]}"} "$@" > "$log" 2>&1
}

# lasttext <log>: final assistant text from a pi json event stream (ignores non-JSON warning lines)
lasttext() {
  jq -R 'fromjson? | select(type=="object")' "$1" 2>/dev/null \
    | jq -rs '[.[] | select(.type=="message_end" and .message.role=="assistant")]
              | last | .message.content // [] | map(select(.type=="text").text) | join("\n")' 2>/dev/null
}

# exec_transport_error <log>: true iff the final assistant message ended in an upstream load/rate/transport error
exec_transport_error() {
  jq -R 'fromjson? | select(type=="object")' "$1" 2>/dev/null \
    | jq -ers '[.[] | select(.type=="message_end" and .message.role=="assistant")] | last
               | select(. != null and ((.message.stopReason // .stopReason // "") == "error"))
               | (.message.errorMessage // .errorMessage // "")
               | select(test("429|502|503|504|rate[_ -]?limit|overloaded|capacity|ECONNRESET|ETIMEDOUT|UND_ERR|other side closed|socket disconnected|fetch failed|terminated|location is not supported|server_error"; "i"))' >/dev/null 2>&1
}

# criteria_sha: fingerprint of the acceptance criteria and fixtures Pi must not change
criteria_sha() {
  {
    if [ -d "$task" ]; then
      (
        cd "$task"
        find . -type f ! -name 'status.json' ! -name 'report.md' ! -name 'pid' ! -name '.DS_Store' \
          | LC_ALL=C sort \
          | while IFS= read -r f; do
              [ -n "$f" ] && shasum -a 256 "$f"
            done
      )
    fi
    if [ -d "$accept_dir" ]; then
      (
        cd "$accept_dir"
        find . -type f ! -name '.DS_Store' \
          | LC_ALL=C sort \
          | while IFS= read -r f; do
              [ -n "$f" ] && printf 'accept/' && shasum -a 256 "$f"
            done
      )
    fi
  } | shasum -a 256 | cut -c1-16
}

# diff_churn <base> <branch>: total added + deleted lines across diff
diff_churn() {
  local base_ref="$1" target_ref="$2"
  git -C "$REPO" diff --numstat "$base_ref" "$target_ref" 2>/dev/null \
    | awk '{ if ($1 ~ /^[0-9]+$/) a+=$1; if ($2 ~ /^[0-9]+$/) d+=$2 } END { print a+d+0 }'
}

# diff_bytes <base> <branch>: byte size of full git diff
diff_bytes() {
  local base_ref="$1" target_ref="$2"
  git -C "$REPO" diff "$base_ref" "$target_ref" 2>/dev/null | wc -c | tr -d ' '
}

# Target repo: tasks/<id>/repo may name an external git repo (one path line); default is forge itself.
# For external repos, tasks/<id>/base_ref names the start point (default HEAD of that repo).
REPO="$FORGE"
if [ -f "$task/repo" ]; then
  REPO="$(head -1 "$task/repo")"
fi

# link_repo_env <checkout_dir>: symlink gitignored local dev toolchains (.venv, node_modules, etc.)
# from $REPO so natural commands (.venv/bin/python, node tools/...) work without check.sh boilerplate.
link_repo_env() {
  local dst="$1" rel
  [ -d "$dst" ] && [ -d "$REPO" ] || return 0
  for rel in .venv venv node_modules tools/node_modules local.properties; do
    if [ -e "$REPO/$rel" ] && [ ! -e "$dst/$rel" ] && git -C "$REPO" check-ignore -q "$rel" 2>/dev/null; then
      mkdir -p "$(dirname "$dst/$rel")"
      ln -s "$REPO/$rel" "$dst/$rel" 2>/dev/null || true
    fi
  done
}
