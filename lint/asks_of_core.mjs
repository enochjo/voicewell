import { readFileSync } from "node:fs";
import { parseSync } from "rolldown/utils";
import { asksCore, childrenOf, importedFromCore, isNothing, namesIn } from "./core_asked.mjs";
import { joinsIn } from "./views.mjs";

const GUARDED =
  "asked-around: This asks the core one thing only if another answer allows it, so every caller must know when to ask. " +
  "Let the core's function say null, or carry its answer in the other's";
const PASSED_ON = "passed-on: This only passes its call on to the core. Have its callers ask there";
const JOINED =
  "views: This view joins facts from the core into an answer of its own. Add a function to core/ that gives the answer";
const IN_A_VIEW = /(^|\/)page\/src\//;
const FUNCTIONS = new Set(["ArrowFunctionExpression", "FunctionExpression"]);

function* allIn(node) {
  yield node;
  for (const child of childrenOf(node)) {
    yield* allIn(child);
  }
}

const isNone = (node) => isNothing(node) || (node.type === "Identifier" && node.name === "undefined");

function answersOf(program, names) {
  const answers = new Set();
  for (const node of allIn(program)) {
    const isKept = node.type === "VariableDeclarator" && node.init !== null && !FUNCTIONS.has(node.init.type);
    if (isKept && isToldBy(node.init, { names, answers })) {
      for (const name of namesIn(node.id)) {
        answers.add(name);
      }
    }
  }
  return answers;
}

const isToldBy = (node, { names, answers }) =>
  [...allIn(node)].some((each) => asksCore(each, names) || (each.type === "Identifier" && answers.has(each.name)));

function asked(node, names) {
  switch (node?.type) {
    case "CallExpression":
      return asksCore(node, names);
    case "MemberExpression":
      return asked(node.object, names);
    case "ChainExpression":
    case "ParenthesizedExpression":
    case "TSNonNullExpression":
      return asked(node.expression, names);
    case "LogicalExpression":
      return asked(node.left, names);
    default:
      return false;
  }
}

function asksInside(node, names) {
  return [...allIn(node)].some((each) => asked(each, names));
}

const lastOf = (way) => (way?.type === "BlockStatement" ? way.body.at(-1) : way);
const leaves = (way) => lastOf(way)?.type === "ReturnStatement";

function saysNone(way) {
  const last = lastOf(way);
  return !last || (last.type === "ReturnStatement" && (last.argument === null || isNone(last.argument)));
}

const isAskedOneWay = (test, ways, told) =>
  isToldBy(test, told) && ways.some(saysNone) && ways.some((way) => way && asksInside(way, told.names));

const guardedInside = ({ body }, told) =>
  body.filter((each, at) => {
    if (each.type !== "IfStatement") {
      return false;
    }
    const after = leaves(each.consequent) ? { type: "BlockStatement", body: body.slice(at + 1) } : null;
    return each.alternate === null
      ? [null, after].some((otherwise) => isAskedOneWay(each.test, [each.consequent, otherwise], told))
      : isAskedOneWay(each.test, [each.consequent, each.alternate], told);
  });

function isGuarded(node, told) {
  switch (node.type) {
    case "ConditionalExpression": {
      const given = [node.consequent, node.alternate];
      return (
        given.some(isNone) &&
        given.some((each) => asked(each, told.names)) &&
        (told.inAView || isToldBy(node.test, told))
      );
    }
    case "LogicalExpression":
      return node.operator === "&&" && asked(node.right, told.names) && isToldBy(node.left, told);
    default:
      return false;
  }
}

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
  const inAView = IN_A_VIEW.test(path);
  const told = { names, answers: answersOf(program, names), inAView };
  const nodes = [...allIn(program)];
  const guarded = [
    ...nodes.filter((node) => isGuarded(node, told)),
    ...nodes
      .filter(({ type }) => type === "BlockStatement" || type === "Program")
      .flatMap((block) => guardedInside(block, told)),
  ];
  const joined = inAView ? [...joinsIn(program)].filter((node) => !guarded.includes(node)) : [];
  const passedOn = program.body.flatMap(functionsOf).filter((fn) => isPassedOn(fn, names));
  const lineOf = ({ start }) => body.slice(0, start).split("\n").length;
  return [
    ...guarded.map((node) => [node, GUARDED]),
    ...joined.map((node) => [node, JOINED]),
    ...passedOn.map((node) => [node, PASSED_ON]),
  ].map(([node, says]) => `${path}:${lineOf(node)}: ${says}`);
}

const breaches = process.argv.slice(2).flatMap(breachesOf);
process.stdout.write(breaches.map((line) => `${line}\n`).join(""));
process.exitCode = breaches.length > 0 ? 1 : 0;
