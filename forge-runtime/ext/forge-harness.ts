import { lstatSync, mkdirSync, readFileSync, realpathSync, renameSync, rmSync, writeFileSync } from "node:fs";
import { randomUUID } from "node:crypto";
import { homedir } from "node:os";
import { dirname, isAbsolute, join, relative, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";
import { bytes, compactText, isEdit, scopePattern, stagnation } from "./logic.ts";

type Text = { type: "text"; text: string };
type Content = Text | { type: "image"; data: string; mimeType: string };
export interface ToolCall {
  toolName: string;
  toolCallId: string;
  input: Record<string, unknown>;
}
export interface ToolResult extends ToolCall {
  content: Content[];
  isError: boolean;
  details?: { fullOutputPath?: string };
}
interface Context { cwd: string }
export interface ExtensionAPI {
  on(name: "tool_call", handler: (event: ToolCall, ctx: Context) => { block: boolean; reason: string; terminate?: boolean } | undefined): void;
  on(name: "tool_result", handler: (event: ToolResult, ctx: Context) => { content: Content[] } | undefined): void;
  on(name: "turn_end", handler: () => void): void;
}

const code = (error: unknown) => error instanceof Error && "code" in error ? error.code : undefined;

function canonical(path: string): string {
  // lstat sees dangling links; realpath rejects them rather than treating
  // an unresolved link as a new path inside the worktree.
  let ancestor = path;
  while (dirname(ancestor) !== ancestor && !lstatSync(ancestor, { throwIfNoEntry: false })) {
    ancestor = dirname(ancestor);
  }
  return join(realpathSync.native(ancestor), relative(ancestor, path));
}

function toolPath(cwd: string, argument: string): string {
  // Match the path spellings Pi accepts before resolving edit/write targets.
  let path = argument.replace(/^@/, "").replace(/[\u00A0\u2000-\u200A\u202F\u205F\u3000]/g, " ");
  if (path === "~" || path.startsWith("~/")) path = join(homedir(), path.slice(1));
  if (path.startsWith("file://")) path = fileURLToPath(path);
  return resolve(cwd, path);
}

function inside(root: string, target: string): boolean {
  const path = relative(root, target);
  return path !== ".." && !path.startsWith(`..${sep}`) && !isAbsolute(path);
}

function scopeGlobs(file?: string): string[] {
  if (!file) return [];
  try {
    return readFileSync(file, "utf8").split("\n").filter(Boolean);
  } catch (error) {
    if (["ENOENT", "ENOTDIR", "EISDIR", "EACCES", "EPERM", "ELOOP"].includes(String(code(error)))) return [];
    throw error;
  }
}

function spill(state: string, id: string, text: string): string {
  const dir = resolve(state, "tool-outputs");
  mkdirSync(dir, { recursive: true, mode: 0o700 });
  const file = join(dir, `${id.replace(/[^A-Za-z0-9._-]/g, "_")}.txt`);
  const tmp = join(dir, `.${randomUUID()}.tmp`);
  try {
    writeFileSync(tmp, text, { flag: "wx", mode: 0o600 });
    renameSync(tmp, file);
  } finally {
    rmSync(tmp, { force: true });
  }
  return file;
}

export default function forgeHarness(pi: ExtensionAPI) {
  const env = process.env;
  if (env.FORGE_HARNESS_ENABLED !== "1") return;

  function setting(name: string, fallback: number, min = 1) {
    const value = Number(env[name]);
    return env[name]?.trim() && Number.isSafeInteger(value) && value >= min ? value : fallback;
  }

  const limits = {
    bash: setting("FORGE_COMPACT_BASH_BYTES", 12288),
    read: setting("FORGE_COMPACT_READ_BYTES", 16384),
    grep: setting("FORGE_COMPACT_GREP_BYTES", 12288),
  };
  const headBytes = setting("FORGE_COMPACT_BASH_HEAD_BYTES", 2048, 0);
  const state = env.FORGE_STATE_DIR;
  const worktree = env.FORGE_WORKTREE;
  const task = env.FORGE_TASK_DIR;
  const status = env.FORGE_ALLOW_STATUS_PATH;
  const loop = env.FORGE_HARNESS_ROLE === "exec" ? stagnation(
    setting("FORGE_LOOP_WARN_REPEAT", 3), setting("FORGE_LOOP_STOP_REPEAT", 5), setting("FORGE_NO_EDIT_WARN_TURNS", 35),
  ) : undefined;

  if (loop) {
    const globs = scopeGlobs(env.FORGE_SCOPE_FILE);
    const patterns = globs.map(scopePattern);
    pi.on("tool_call", (event, ctx) => {
      const input = event.input.path;
      const reason = loop.stopReason;
      const stop = reason ? { block: true, terminate: true, reason } : undefined;
      if (!isEdit(event.toolName) || typeof input !== "string") return stop;

      let target: string, root: string, taskRoot: string | undefined;
      try {
        target = canonical(toolPath(ctx.cwd, input));
        if (status && target === canonical(resolve(status))) return;
        if (stop) return stop;
        taskRoot = task ? canonical(resolve(task)) : undefined;
        root = canonical(resolve(worktree || ctx.cwd));
      } catch (error) {
        if (!["ENOENT", "ENOTDIR", "ELOOP", "EACCES", "EPERM", "ENAMETOOLONG"].includes(String(code(error)))) throw error;
        return stop ?? { block: true, reason: `forge-scope: could not resolve edit target: ${String(error)}` };
      }
      if (taskRoot && inside(taskRoot, target)) {
        return { block: true, reason: "forge-scope: task criteria are read-only; only status.json may be edited." };
      }
      if (worktree && !inside(root, target)) {
        return { block: true, reason: `forge-scope: target is outside worktree ${root}.` };
      }
      const path = relative(root, target).split(sep).join("/");
      if (patterns.length && !patterns.some(pattern => pattern.test(path))) {
        return { block: true, reason: `forge-scope: ${path} is not allowed. Allowed globs: ${globs.join(", ")}. If an out-of-scope edit is required, use a valid 前提: block with file:line evidence and a concrete alternative.` };
      }
    });
    pi.on("turn_end", () => loop.turnEnd());
  }

  pi.on("tool_result", (event, ctx) => {
    const tool = event.toolName;
    const text = event.content.filter((part): part is Text => part.type === "text").map(part => part.text).join("\n");
    let compacted: string | undefined;
    if ((tool === "bash" || tool === "read" || tool === "grep") &&
        bytes(text) > limits[tool] && !event.content.some(part => part.type === "image")) {
      // Pi's native spill is the only complete copy once Pi itself truncates.
      const recoveryPath = tool === "bash"
        ? event.details?.fullOutputPath || (state ? spill(state, event.toolCallId, text) : undefined)
        : undefined;
      const { path, offset } = event.input;
      compacted = compactText(tool, text, {
        maxBytes: limits[tool], headBytes, recoveryPath,
        path: typeof path === "string" ? path : undefined,
        offset: typeof offset === "number" && offset >= 1 ? offset : undefined,
      });
    }
    let notes: string[] = [];
    if (loop) {
      const { path, command } = event.input;
      const target = tool === "bash" && typeof command === "string" ? command.trim()
        : typeof path === "string" ? resolve(ctx?.cwd ?? process.cwd(), path) : "";
      notes = loop.result(tool, target, text, event.isError);
    }
    if (compacted === undefined && !notes.length) return;
    const content = compacted === undefined ? [...event.content] : [{ type: "text" as const, text: compacted }];
    for (const text of notes) content.push({ type: "text", text });
    return { content };
  });
}
