import assert from "node:assert/strict";
import { existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import test from "node:test";
import type { TestContext } from "node:test";
import forgeHarness from "../ext/forge-harness.ts";
import type { ExtensionAPI, ToolCall, ToolResult } from "../ext/forge-harness.ts";
import { bytes, compactText, scopePattern } from "../ext/logic.ts";

function paths(t: TestContext) {
  const root = mkdtempSync(join(tmpdir(), "forge harness "));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  const wt = join(root, "work tree"), task = join(root, "task criteria");
  const state = join(root, "task state"), scope = join(task, "scope");
  const status = join(task, "status.json");
  for (const path of [wt, task, state]) mkdirSync(path);
  for (const file of ["spec.md", "check.sh"]) writeFileSync(join(task, file), "immutable\n");
  writeFileSync(scope, "lib/*.ts\nsrc/**/*.ts\nexact file.txt\ndata/?.txt\n");
  return { root, wt, task, state, scope, status };
}

function harness(p: ReturnType<typeof paths>, overrides: Record<string, string | undefined> = {}) {
  type Hooks = {
    tool_call?: (event: ToolCall, ctx: { cwd: string }) => { block: boolean; reason: string; terminate?: boolean } | undefined;
    tool_result?: (event: ToolResult, ctx: { cwd: string }) => { content: ToolResult["content"] } | undefined;
    turn_end?: () => void;
  };
  const hooks: Hooks = {};
  const api = { on: (event: string, handler: unknown) => Object.assign(hooks, { [event]: handler }) } as ExtensionAPI;
  const original = process.env;
  process.env = {
    FORGE_HARNESS_ENABLED: "1", FORGE_HARNESS_ROLE: "exec", FORGE_WORKTREE: p.wt,
    FORGE_TASK_DIR: p.task, FORGE_STATE_DIR: p.state, FORGE_SCOPE_FILE: p.scope,
    FORGE_ALLOW_STATUS_PATH: p.status, ...overrides,
  };
  try {
    forgeHarness(api);
  } finally {
    process.env = original;
  }
  const cwd = { cwd: p.wt };
  return {
    hooks,
    call: (toolName: string, path?: string) => hooks.tool_call?.({ toolName, toolCallId: "call", input: { path } }, cwd),
    result: (toolName: string, text: string, defaults: Partial<ToolResult> = {}) => hooks.tool_result?.({
      toolName, toolCallId: "result", input: {}, isError: false, content: [{ type: "text", text }], ...defaults,
    }, cwd),
    turn: () => hooks.turn_end?.(),
  };
}

function text(result: ReturnType<ReturnType<typeof harness>["result"]>): string {
  assert.ok(result, "expected modified result");
  return result.content.map(part => part.type === "text" ? part.text : "").join("\n");
}

const labeledLines = (count: number, filler = "x".repeat(100), eol = "\n") =>
  Array.from({ length: count }, (_, i) => `L${String(i + 1).padStart(4, "0")} ${filler}${eol}`).join("");
const excerpt = (value: string) => value.split("\n[forge-compact:")[0];

test("scope patterns match Bash case semantics and paths literally apart from wildcards", () => {
  assert.ok(scopePattern("src/*").test("src/a/b.ts"));
  assert.ok(scopePattern("src/**/?.ts").test("src/a/deep/𐐀.ts"));
  assert.ok(!scopePattern("src/**/?.ts").test("src/ab.ts"));
  assert.ok(scopePattern("a +(1).ts").test("a +(1).ts"));
  assert.ok(!scopePattern("a.ts").test("a.ts\n"));
});

test("exec edit/write scope protects criteria, worktree and glob boundary; exempts exact status", t => {
  const p = paths(t);
  const h = harness(p);
  for (const tool of ["edit", "write"]) {
    assert.equal(h.call(tool, p.status), undefined); // Does not exist yet.
    for (const name of ["spec.md", "check.sh", "scope", "status.json.bak", "fixture/new.txt"]) {
      assert.match(h.call(tool, join(p.task, name))?.reason ?? "", /task criteria are read-only/);
    }
    for (const target of [join(p.root, "work tree sibling", "file"), "../elsewhere", `@${p.task}/check.sh`, pathToFileURL(join(p.task, "check.sh")).href]) {
      assert.equal(h.call(tool, target)?.block, true);
    }
    for (const target of ["lib/nested/open.ts", "src/a/b/source.ts", "exact file.txt", "data/1.txt"]) {
      assert.equal(h.call(tool, target), undefined);
    }
    const denied = h.call(tool, "data/12.txt");
    assert.equal(denied?.block, true);
    assert.match(denied?.reason ?? "", /Allowed globs: .*data\/\?\.txt.*前提:/);
  }
  assert.equal(h.call("read", join(p.task, "spec.md")), undefined);
});

test("canonicalizes new files below symlinks and fails closed on dangling links", t => {
  const p = paths(t);
  mkdirSync(join(p.wt, "lib"));
  symlinkSync(p.root, join(p.wt, "lib", "escape"));
  symlinkSync(join(p.root, "missing.ts"), join(p.wt, "lib", "dangling.ts"));
  symlinkSync(join(p.wt, "lib"), join(p.wt, "link back"));
  writeFileSync(p.status, "{}");
  symlinkSync(p.status, join(p.wt, "status alias"));
  const h = harness(p);
  assert.match(h.call("write", "lib/escape/uncreated/file.ts")?.reason ?? "", /outside worktree/);
  assert.equal(h.call("write", "lib/dangling.ts")?.block, true);
  assert.match(h.call("write", "lib/dangling.ts/new.ts")?.reason ?? "", /could not resolve edit target/);
  assert.equal(h.call("write", "link back/new path/file.ts"), undefined);
  assert.equal(h.call("edit", "status alias"), undefined);
});

test("missing or empty scope file does not disable worktree checks", t => {
  const p = paths(t);
  writeFileSync(p.scope, "\n\n");
  for (const scope of [p.scope, join(p.task, "missing")]) {
    const h = harness(p, { FORGE_SCOPE_FILE: scope });
    assert.equal(h.call("write", "not-in-a-glob"), undefined);
    assert.equal(h.call("write", "../out-of-tree")?.block, true);
  }
});

test("compaction is a no-op for short bash, non-target tools and images", t => {
  const p = paths(t), h = harness(p);
  assert.equal(h.result("bash", "x".repeat(12288)), undefined);
  assert.equal(h.result("find", labeledLines(200)), undefined);
  assert.equal(h.result("read", "", { content: [{ type: "image", data: "x".repeat(20000), mimeType: "image/png" }] }), undefined);
  assert.ok(!existsSync(join(p.state, "tool-outputs")));
});

test("bash compacts with bounded head and tail and atomically spills full captured output", t => {
  const p = paths(t), h = harness(p);
  const dir = join(p.state, "tool-outputs"), full = join(dir, "_.._nested_call.txt");
  const original = labeledLines(350);
  const value = text(h.result("bash", original, { toolCallId: "/../nested/call" }));
  const [head, tail] = excerpt(value).split("\n…\n");
  assert.ok(bytes(head) > 0 && bytes(head) <= 2048);
  assert.ok(bytes(tail) > 0 && bytes(tail) <= 10240);
  assert.ok(head.startsWith("L0001 ") && tail.includes("L0350 "));
  assert.ok(!value.includes("L0200 "));
  assert.ok(value.includes(full) && value.includes("rg -n") && value.includes("read(path="));
  assert.match(value, /omitted lines/);
  assert.equal(readFileSync(full, "utf8"), original);
  assert.deepEqual(readdirSync(dir), ["_.._nested_call.txt"]);
});

test("native Pi bash spill remains authoritative and is not overwritten or copied", t => {
  const p = paths(t), h = harness(p);
  const full = join(p.root, "Pi's full output.txt");
  const original = labeledLines(750);
  writeFileSync(full, original);
  const captured = labeledLines(450);
  assert.ok(bytes(original) > 51200 && bytes(captured) < 51200);
  const value = text(h.result("bash", captured, { details: { fullOutputPath: full } }));
  assert.ok(value.includes(`Full output: ${JSON.stringify(full)}`));
  assert.ok(value.includes("Pi'\\''s full output.txt"));
  assert.equal(readFileSync(full, "utf8"), original);
  assert.ok(!existsSync(join(p.state, "tool-outputs")));
});

test("bash still compacts without a state dir and allows configured budgets", t => {
  const h = harness(paths(t), { FORGE_STATE_DIR: undefined, FORGE_COMPACT_BASH_BYTES: "20", FORGE_COMPACT_BASH_HEAD_BYTES: "8" });
  const output = "alpha\nsecond\nthird\nomega\n";
  assert.match(text(h.result("bash", output)), /^alpha\n…\nthird\nomega\n\[forge-compact: .*No recovery file/);
});

test("bash retains fragments of an oversized single line without splitting UTF-8 code points", () => {
  const body = "発" + "🧪".repeat(30) + "終";
  const output = compactText("bash", body, { maxBytes: 16, headBytes: 8 });
  assert.ok(output?.isWellFormed());
  assert.match(output, /^発🧪\n…\n🧪終\n\[forge-compact: .*14 kept bytes, 1 omitted lines/);
});

test("read preserves native notices and advances exactly by retained UTF-8 source lines, without spill", t => {
  const p = paths(t), h = harness(p);
  const path = join(p.wt, 'data "日".txt');
  const original = labeledLines(360, "🧪é界".repeat(13), "\r\n").slice(0, -2);
  const notices = ["[Showing lines 17-376 of 3200 (50KB limit). Use offset=377 to continue.]", "[191 more lines in file. Use offset=377 to continue.]"];
  for (const notice of notices) {
    const value = text(h.result("read", `${original}\n\n${notice}`, { input: { path, offset: 17, limit: 360 } }));
    const prefix = value.split("\n\n" + notice)[0];
    const retained = prefix.split("\n").length;
    assert.ok(bytes(prefix) <= 16384 && retained > 0 && retained < 360);
    assert.ok(original.startsWith(prefix + "\n"));
    assert.ok(value.includes(notice) && value.isWellFormed() && !value.includes("\uFFFD"));
    assert.ok(value.includes(`Continue with read(path=${JSON.stringify(path)}, offset=${17 + retained}, limit=200) or grep.`));
  }
  assert.ok(!existsSync(join(p.state, "tool-outputs")));
});

test("read defaults to offset 1 and never splits an oversized source line", () => {
  const output = compactText("read", "😀😀😀\na\n", { maxBytes: 7, headBytes: 0, path: "text" });
  assert.match(output ?? "", /offset=1, limit=200\).*First line exceeds budget/);
  assert.ok(!output?.includes("😀"));
});

test("grep compacts cleanly at UTF-8 boundaries and suggests narrowing the search", t => {
  const p = paths(t), h = harness(p);
  const original = labeledLines(200, "𐐀".repeat(30));
  const value = text(h.result("grep", original));
  const prefix = excerpt(value);
  assert.ok(value.isWellFormed() && bytes(prefix) <= 12288);
  assert.ok(original.startsWith(prefix + "\n"));
  assert.match(value, /omitted lines, \d+ omitted bytes\. Narrow path\/glob\/pattern/);
  assert.ok(!existsSync(join(p.state, "tool-outputs")));
});

const error = (h: ReturnType<typeof harness>, command = "fail", line = "failure") =>
  h.result("bash", `\n${line}\nmore detail`, { isError: true, input: { command } });

test("exec warning starts at three identical errors; five trips next calls but not final status", t => {
  const p = paths(t), h = harness(p);
  assert.equal(error(h), undefined);
  assert.equal(error(h, " fail "), undefined);
  assert.match(text(error(h)), /forge-stagnation: bash failed identically 3 times/);
  assert.equal(h.call("bash"), undefined);
  assert.match(text(error(h)), /4 times/);
  assert.match(text(error(h)), /5 times.*final status\.json/);
  for (const tool of ["read", "bash", "edit", "write"]) {
    const stopped = h.call(tool, "exact file.txt");
    assert.equal(stopped?.block, true);
    assert.equal(stopped?.terminate, true);
    assert.match(stopped.reason, /^forge-stagnation:/);
  }
  assert.equal(h.call("edit", p.status), undefined);
  assert.equal(h.call("write", p.status), undefined);
  assert.equal(h.call("read", p.status)?.terminate, true);
});

test("new error signatures or successful edit/write/bash reset repeat streak", t => {
  const h = harness(paths(t), { FORGE_LOOP_WARN_REPEAT: "2", FORGE_LOOP_STOP_REPEAT: "3" });
  assert.equal(error(h), undefined);
  assert.equal(error(h, "other"), undefined);
  assert.equal(error(h, "other", "new line"), undefined);
  assert.match(text(error(h, "other", "new line")), /2 times/);
  for (const tool of ["edit", "write", "bash"]) {
    assert.equal(h.result(tool, "success"), undefined);
    assert.equal(error(h, "other", "new line"), undefined);
    assert.match(text(error(h, "other", "new line")), /2 times/);
    assert.equal(h.call("bash"), undefined);
  }
});

test("no-edit streak warns once on the next result, and edits reset the turn count", t => {
  const h = harness(paths(t), { FORGE_NO_EDIT_WARN_TURNS: "2" });
  h.turn();
  h.result("write", "success");
  h.turn();
  h.turn();
  assert.equal(h.result("read", "small"), undefined);
  h.turn();
  assert.match(text(h.result("read", "small")), /2 turns without a successful edit\/write/);
  h.turn();
  assert.equal(h.result("read", "small"), undefined);
});

test("review only registers result compaction; disabled harness registers nothing", t => {
  const p = paths(t), review = harness(p, { FORGE_HARNESS_ROLE: "review" });
  assert.deepEqual(Object.keys(review.hooks), ["tool_result"]);
  for (let i = 0; i < 5; i++) assert.equal(error(review), undefined);
  assert.match(text(review.result("grep", labeledLines(200))), /forge-compact/);
  for (const enabled of [undefined, "0", "true"]) {
    assert.deepEqual(harness(p, { FORGE_HARNESS_ENABLED: enabled }).hooks, {});
  }
});
