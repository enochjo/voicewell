import { childrenOf, importedFromCore, isNothing, namesIn, refuses } from "./core_asked.mjs";

const GUARDED =
  "asked-around: This asks the core one thing only if another answer allows it, so every caller must know when to ask. " +
  "Let the core's function say null, or carry its answer in the other's";
const PASSED_ON = "passed-on: This only passes its call on to the core. Have its callers ask there";
const SHOWN = /Shown$/;
const FUNCTIONS = new Set(["ArrowFunctionExpression", "FunctionExpression"]);

function* allIn(node) {
  yield node;
  for (const child of childrenOf(node)) {
    yield* allIn(child);
  }
}

const asksCore = (node, names) => node?.type === "CallExpression" && names.has(node.callee.name);
const isNone = (node) => isNothing(node) || (node.type === "Identifier" && node.name === "undefined");

function answersOf(program, names) {
  const answers = new Set();
  for (const node of allIn(program)) {
    if (node.type === "VariableDeclarator" && node.init !== null && isToldBy(node.init, { names, answers })) {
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
      return names.has(node.callee.name);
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

function isGuarded(node, told) {
  switch (node.type) {
    case "ConditionalExpression": {
      const given = [node.consequent, node.alternate];
      return given.some(isNone) && given.some((each) => asked(each, told.names)) && isToldBy(node.test, told);
    }
    case "LogicalExpression":
      return node.operator === "&&" && asked(node.right, told.names) && isToldBy(node.left, told);
    case "IfStatement":
      return node.alternate === null && asksInside(node.consequent, told.names) && isToldBy(node.test, told);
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

refuses((program) => {
  const names = new Set([...importedFromCore(program)].filter((name) => SHOWN.test(name)));
  const told = { names, answers: answersOf(program, names) };
  const guarded = [...allIn(program)].filter((node) => isGuarded(node, told));
  const passedOn = program.body.flatMap(functionsOf).filter((fn) => isPassedOn(fn, names));
  return [...guarded.map(({ start }) => [start, GUARDED]), ...passedOn.map(({ start }) => [start, PASSED_ON])];
});
