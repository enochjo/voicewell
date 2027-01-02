import { readFileSync } from "node:fs";
import { parseSync } from "rolldown/utils";

const GUARDED =
  "asked-around: This asks the core one thing only if another answer allows it, so every caller must know when to ask. " +
  "Let the core's function say null, or carry its answer in the other's";
const PASSED_ON = "passed-on: This only passes its call on to the core. Have its callers ask there";
const FROM_CORE = /(^|\/)core\//;
const SHOWN = /Shown$/;
const FUNCTIONS = new Set(["ArrowFunctionExpression", "FunctionExpression"]);

const childrenOf = (node) =>
  Object.values(node)
    .flat()
    .filter((value) => typeof value?.type === "string");

function* allIn(node) {
  yield node;
  for (const child of childrenOf(node)) {
    yield* allIn(child);
  }
}

const importedFromCore = ({ body }) =>
  new Set(
    body
      .filter(({ type, source }) => type === "ImportDeclaration" && FROM_CORE.test(source.value))
      .flatMap(({ specifiers }) => specifiers.map(({ local }) => local.name))
      .filter((name) => SHOWN.test(name)),
  );

const asksCore = (node, names) => node?.type === "CallExpression" && names.has(node.callee.name);
const asksCoreWithin = (node, names) => [...allIn(node)].some((each) => asksCore(each, names));
const isNothing = (node) => node.type === "Literal" && node.raw === "null";

const isGuarded = (node, names) =>
  node.type === "ConditionalExpression" &&
  [node.consequent, node.alternate].some(isNothing) &&
  [node.consequent, node.alternate].some((each) => asksCore(each, names)) &&
  asksCoreWithin(node.test, names);

function functionsOf(statement) {
  const declared = statement.declaration ?? statement;
  switch (declared.type) {
    case "FunctionDeclaration":
      return [declared];
    case "VariableDeclaration":
      return declared.declarations.map(({ init }) => init).filter((init) => FUNCTIONS.has(init?.type));
    default:
      return [];
  }
}

function answerOf({ body }) {
  if (body.type !== "BlockStatement") {
    return body;
  }
  const [only, ...more] = body.body;
  return only?.type === "ReturnStatement" && more.length === 0 ? only.argument : null;
}

function isPassedOn(fn, names) {
  const answer = answerOf(fn);
  if (!asksCore(answer, names)) {
    return false;
  }
  const given = answer.arguments.map((each) => (each.type === "Identifier" ? each.name : null));
  return given.length === fn.params.length && fn.params.every(({ name }) => name !== undefined && given.includes(name));
}

function breachesOf(path) {
  const body = readFileSync(path, "utf8");
  const { program } = parseSync(path, body);
  const names = importedFromCore(program);
  const found = [
    ...[...allIn(program)].filter((node) => isGuarded(node, names)).map((node) => [node, GUARDED]),
    ...program.body
      .flatMap(functionsOf)
      .filter((fn) => isPassedOn(fn, names))
      .map((fn) => [fn, PASSED_ON]),
  ];
  return found.map(([{ start }, says]) => `${path}:${body.slice(0, start).split("\n").length}: ${says}`);
}

const breaches = process.argv.slice(2).flatMap(breachesOf);
process.stdout.write(breaches.map((line) => `${line}\n`).join(""));
process.exitCode = breaches.length > 0 ? 1 : 0;
