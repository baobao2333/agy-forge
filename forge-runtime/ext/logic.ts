import { Buffer } from "node:buffer";

export type CompactTool = "bash" | "read" | "grep";
export const bytes = (text: string) => Buffer.byteLength(text, "utf8");

function lines(text: string): string[] {
  return text.match(/[^\n]*\n|[^\n]+$/g) ?? [];
}

// Keep only whole source lines, including their original LF/CRLF endings.
function takeLines(source: string[], budget: number, fromEnd = false) {
  let kept = 0, size = 0;
  for (; kept < source.length; kept++) {
    const lineBytes = bytes(source[fromEnd ? source.length - 1 - kept : kept]);
    if (size + lineBytes > budget) break;
    size += lineBytes;
  }
  return {
    text: (fromEnd ? source.slice(source.length - kept) : source.slice(0, kept)).join(""),
    kept, size,
  };
}

// Bash can emit a single huge line (e.g. minified JSON). When an edge
// has no complete line in budget, keep a fragment at a code-point boundary.
function edgeFragment(line: string, budget: number, fromEnd = false): string {
  if (budget <= 0) return "";
  const chars = Array.from(line);
  if (fromEnd) chars.reverse();
  let size = 0, kept = 0;
  for (const char of chars) {
    size += bytes(char);
    if (size > budget) break;
    kept++;
  }
  const fragment = chars.slice(0, kept);
  return (fromEnd ? fragment.reverse() : fragment).join("");
}

function shellQuote(text: string): string {
  return "'" + text.replaceAll("'", "'\\''") + "'";
}

interface CompactOptions {
  maxBytes: number;
  headBytes: number;
  path?: string;
  offset?: number;
  recoveryPath?: string;
}

export function compactText(tool: CompactTool, text: string, opts: CompactOptions): string | undefined {
  const original = bytes(text);
  if (original <= opts.maxBytes) return;

  // Pi appends either notice when a read has more lines. It is not a source line.
  const notice = tool === "read"
    ? text.match(/\n\n\[(?:Showing lines [^\n]+|\d+ more lines in file\.) Use offset=\d+ to continue\.\]\n?$/)?.[0]
    : undefined;
  const source = lines(notice ? text.slice(0, -notice.length) : text);
  const headBudget = tool === "bash" ? Math.min(opts.headBytes, opts.maxBytes) : opts.maxBytes;
  const head = takeLines(source, headBudget);

  if (tool === "bash") {
    const tailBudget = opts.maxBytes - headBudget;
    const tail = takeLines(source.slice(head.kept), tailBudget, true);
    const headText = head.text || edgeFragment(source[0], headBudget);
    const tailText = tail.text || edgeFragment(source[source.length - 1], tailBudget, true);
    const count = source.length - head.kept - tail.kept;
    const partial = (headText !== head.text || tailText !== tail.text) ? " (including partial lines)" : "";
    const recovery = opts.recoveryPath
      ? `Full output: ${JSON.stringify(opts.recoveryPath)}. Use rg -n -- 'pattern' ${shellQuote(opts.recoveryPath)} or read(path=${JSON.stringify(opts.recoveryPath)}, offset=1, limit=200).`
      : "No recovery file; rerun with narrower output.";
    const body = [headText, "…", tailText].filter(Boolean).map(part => part.replace(/\n$/, "")).join("\n");
    return `${body}\n[forge-compact: ${original} original captured bytes, ${bytes(headText) + bytes(tailText)} kept bytes, ${count} omitted lines${partial}. ${recovery}]`;
  }

  const omitted = source.length - head.kept;
  const prefix = head.text.replace(/\n$/, "");
  if (tool === "read") {
    const offset = (opts.offset ?? 1) + head.kept;
    const longLine = head.kept === 0 ? " First line exceeds budget; use grep to avoid retrying the same read." : "";
    return `${prefix}${notice ?? ""}\n[forge-compact: ${original} original bytes, ${head.size} source bytes kept, ${omitted} omitted lines. Continue with read(path=${JSON.stringify(opts.path)}, offset=${offset}, limit=200) or grep.${longLine}]`;
  }
  return `${prefix}\n[forge-compact: ${omitted} omitted lines, ${original - head.size} omitted bytes. Narrow path/glob/pattern.]`;
}

// `bin/gate` uses Bash case, not filesystem expansion: * and ? can match '/'.
export function scopePattern(glob: string): RegExp {
  const pattern = glob.replace(/\*+|\?|[\\^$.[\]{}()+|]/g, part =>
    part[0] === "*" ? ".*" : part === "?" ? "." : `\\${part}`);
  return new RegExp(`^${pattern}(?![\\s\\S])`, "su");
}

export const isEdit = (tool: string) => tool === "edit" || tool === "write";

export function stagnation(warnRepeat: number, stopRepeat: number, noEditWarnTurns: number) {
  let signature = "", repeats = 0, tripped = false;
  let noEditTurns = 0, editedThisTurn = false, queued = false, nudged = false;
  const pivot = "Pivot to a different approach now. If genuinely blocked, write status.json with the valid 前提:, 环境:, or 权限: reason.";

  return {
    get stopReason() {
      return tripped ? `forge-stagnation: repeated identical tool errors. ${pivot}` : undefined;
    },
    turnEnd() {
      noEditTurns = editedThisTurn ? 0 : noEditTurns + 1;
      editedThisTurn = false;
      if (!nudged && noEditTurns >= noEditWarnTurns) queued = true;
    },
    result(tool: string, target: string, text: string, isError: boolean): string[] {
      const notes: string[] = [];
      if (isError) {
        const firstLine = text.split("\n").map(line => line.trim()).find(Boolean) ?? "";
        const next = JSON.stringify([tool, target, firstLine]);
        repeats = next === signature ? repeats + 1 : 1;
        signature = next;
        if (repeats >= stopRepeat) tripped = true;
        if (repeats >= warnRepeat || tripped) {
          const stop = tripped ? " Only the final status.json edit/write is exempt from termination." : "";
          notes.push(`[forge-stagnation: ${tool} failed identically ${repeats} times. ${pivot}${stop}]`);
        }
      } else {
        if (isEdit(tool) || tool === "bash") {
          repeats = 0;
          signature = "";
        }
        if (isEdit(tool)) editedThisTurn = true;
      }
      if (queued) {
        queued = false;
        nudged = true;
        notes.push(`[forge-stagnation: ${noEditWarnTurns} turns without a successful edit/write. Converge on the smallest spec-compliant change and verify it, or use the valid block contract.]`);
      }
      return notes;
    },
  };
}
