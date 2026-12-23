import { readFileSync } from "node:fs";
import { argv, stdout } from "node:process";
import { parseSync } from "rolldown/utils";

// The comments of each TypeScript file named, for scripts/checks/comments.py, as JSON: per file, each run of
// comment lines in a row, its first line, its lines of words, its text, and what it is on: a function, class, setting or the
// module.

// Marks for a tool, not comments for a reader.
const TOOL_MARK = /^\/?\s*(biome-ignore|@ts-|<reference|stylelint-)/;
const FUNCTIONS = new Set([
  "FunctionDeclaration",
  "TSDeclareFunction",
  "MethodDefinition",
  "TSMethodSignature",
  "TSAbstractMethodDefinition",
]);
// A record type in a union is one kind of record, as a class is.
const CLASSES = new Set([
  "ClassDeclaration",
  "TSInterfaceDeclaration",
  "TSTypeAliasDeclaration",
  "TSEnumDeclaration",
  "TSModuleDeclaration",
  "TSTypeLiteral",
]);
const FUNCTION_VALUES = new Set(["ArrowFunctionExpression", "FunctionExpression"]);
const DECLARATIONS = new Set(["VariableDeclaration", "PropertyDefinition", "TSPropertySignature", "Property"]);

// Each node by where it starts, outermost first.
function byStart(program) {
  const starts = new Map();
  const visit = (node) => {
    if (Array.isArray(node)) {
      node.forEach(visit);
      return;
    }
    if (node === null || typeof node !== "object") return;
    if (typeof node.type === "string" && typeof node.start === "number") {
      if (!starts.has(node.start)) starts.set(node.start, []);
      starts.get(node.start).push(node);
    }
    for (const [key, value] of Object.entries(node)) if (key !== "parent") visit(value);
  };
  visit(program);
  return starts;
}

// What comment lines just before `nodes` are on, and its name; nothing, for an inside comment.
function onWhat(nodes) {
  for (const outer of nodes) {
    const node = outer.type.startsWith("Export") ? (outer.declaration ?? outer) : outer;
    const name = node.id?.name ?? node.key?.name ?? node.declarations?.[0]?.id?.name;
    if (FUNCTIONS.has(node.type)) return { of: "function", name };
    if (CLASSES.has(node.type)) return { of: "class", name: name ?? "the record type" };
    if (!DECLARATIONS.has(node.type)) continue;
    const value = node.declarations?.[0]?.init ?? node.value;
    return { of: FUNCTION_VALUES.has(value?.type) ? "function" : "setting", name };
  }
  return { of: "inside", name: undefined };
}

// Lines that hold words, not only a comment's marks, nor @public, which marks a program's interface for Biome.
const worded = (text) =>
  text.split("\n").filter((line) => /[^\s*/]/.test(line.replace(/@public\b/, ""))).length;

function comments(path) {
  const source = readFileSync(path, "utf8");
  const { program, comments: all } = parseSync(path, source);
  const starts = byStart(program);
  const lineOf = (offset) => source.slice(0, offset).split("\n").length;
  const runs = [];
  for (const comment of all) {
    if (TOOL_MARK.test(comment.value)) continue;
    const last = runs.at(-1);
    const first = lineOf(comment.start);
    if (last !== undefined && first <= lineOf(last.end) + 1) {
      last.end = comment.end;
      last.lines += worded(comment.value);
      last.text += `\n${comment.value}`;
    } else {
      const { start, end, value } = comment;
      runs.push({ start, end, line: first, lines: worded(value), text: value });
    }
  }
  return runs.map(({ start, end, line, lines, text }) => {
    const after = source.slice(end).match(/^[\s|&]*/)[0];
    const onModule = source.slice(0, start).trim() === "" && /\n\s*\n/.test(after);
    const on = onModule ? { of: "module", name: undefined } : onWhat(starts.get(end + after.length) ?? []);
    if (on.of === "inside" && source.slice(0, start).trim() === "") return { line, lines, text, of: "module" };
    return { line, lines, text, ...on };
  });
}

stdout.write(JSON.stringify(Object.fromEntries(argv.slice(2).map((path) => [path, comments(path)]))));
