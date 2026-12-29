import { readFileSync } from "node:fs";
import { parseSync } from "rolldown/utils";

const SAYS =
  "views: This view joins facts from the core into an answer of its own. Add a function to core/ that gives the answer";
const FUNCTIONS = new Set(["ArrowFunctionExpression", "FunctionDeclaration", "FunctionExpression"]);
const JOINS = new Set(["&&", "||", "??"]);
const KEEPS_A_FACT = /^use(?!\w*UntilGone$)[A-Z]/;
const FROM_CORE = /(^|\/)core\//;

const isNode = (value) => typeof value?.type === "string";
const childrenOf = (node) =>
  Object.values(node)
    .flat()
    .filter((value) => isNode(value));

function namesIn(pattern) {
  switch (pattern?.type) {
    case "Identifier":
      return [pattern.name];
    case "ObjectPattern":
      return pattern.properties.flatMap((each) => namesIn(each.value ?? each.argument));
    case "ArrayPattern":
      return pattern.elements.flatMap(namesIn);
    case "AssignmentPattern":
      return namesIn(pattern.left);
    default:
      return [];
  }
}

const isNothing = (node) => node.type === "Literal" && node.raw === "null";
const isYesOrNo = (node) => node.type === "Literal" && typeof node.value === "boolean";
const isJoined = (node) => node.type === "LogicalExpression" && JOINS.has(node.operator);

function partsOf(node) {
  if (isJoined(node)) {
    return [...partsOf(node.left), ...partsOf(node.right)];
  }
  if (node.type === "UnaryExpression" && node.operator === "!") {
    return partsOf(node.argument);
  }
  return node.type === "ParenthesizedExpression" ? partsOf(node.expression) : [node];
}

function joined(node) {
  if (isJoined(node)) {
    return partsOf(node);
  }
  if (node.type === "ConditionalExpression" && [node.consequent, node.alternate].some(isYesOrNo)) {
    return [node.test, node.consequent, node.alternate].flatMap(partsOf);
  }
  return [];
}

class Core {
  #names;
  #shapes;

  constructor({ body }) {
    this.#names = new Set(
      body
        .filter(({ type, source }) => type === "ImportDeclaration" && FROM_CORE.test(source.value))
        .flatMap(({ specifiers }) => specifiers.map(({ local }) => local.name)),
    );
    this.#shapes = new Map(
      body
        .map((each) => each.declaration ?? each)
        .filter(({ type }) => type === "TSInterfaceDeclaration")
        .map((each) => [each.id.name, each.body.body]),
    );
  }

  isAskedBy(node) {
    return node.type === "CallExpression" && node.callee.type === "Identifier" && this.#names.has(node.callee.name);
  }

  isShownOrNot({ type, consequent, alternate }) {
    return (
      type === "ConditionalExpression" &&
      ((isNothing(consequent) && this.isAskedBy(alternate)) || (this.isAskedBy(consequent) && isNothing(alternate)))
    );
  }

  factsInside(fn, facts) {
    const names = new Set(fn.params.flatMap(namesIn));
    const given = fn.params.flatMap((param) => this.#factsGiven(param));
    return new Set([...[...facts].filter((name) => !names.has(name)), ...given]);
  }

  holdsFact(node, facts) {
    if (!isNode(node) || FUNCTIONS.has(node.type) || node.type.startsWith("JSX") || node.type === "NewExpression") {
      return false;
    }
    switch (node.type) {
      case "Identifier":
        return facts.has(node.name);
      case "CallExpression":
        return node.callee.type === "Identifier"
          ? this.isAskedBy(node) || (KEEPS_A_FACT.test(node.callee.name) && this.#isGivenAFact(node, facts))
          : this.holdsFact(node.callee, facts);
      case "MemberExpression":
        return this.holdsFact(node.object, facts) || (node.computed && this.holdsFact(node.property, facts));
      case "Property":
        return this.holdsFact(node.value, facts);
      default:
        return childrenOf(node).some((each) => this.holdsFact(each, facts));
    }
  }

  #isGivenAFact({ arguments: given }, facts) {
    return given.some((each) => this.holdsFact(each, facts));
  }

  #isOfCore(type) {
    return (
      isNode(type) &&
      ((type.type === "Identifier" && this.#names.has(type.name)) ||
        childrenOf(type).some((each) => this.#isOfCore(each)))
    );
  }

  #membersOf(type) {
    if (type?.type === "TSTypeLiteral") {
      return type.members;
    }
    return type?.type === "TSTypeReference" ? this.#shapes.get(type.typeName.name) : null;
  }

  #factsGiven(param) {
    const type = param.typeAnnotation?.typeAnnotation;
    const members = this.#membersOf(type);
    if (!members || param.type !== "ObjectPattern") {
      return this.#isOfCore(type) ? namesIn(param) : [];
    }
    const ofCore = members.filter((each) => this.#isOfCore(each.typeAnnotation)).map((each) => each.key.name);
    return param.properties.filter((each) => ofCore.includes(each.key?.name)).flatMap((each) => namesIn(each.value));
  }
}

function learn({ id, init }, { core, facts }) {
  const isFact = core.holdsFact(init, facts);
  for (const name of namesIn(id)) {
    if (isFact) {
      facts.add(name);
    } else {
      facts.delete(name);
    }
  }
}

function* breachesInside(node, { core, facts, within }) {
  const isOnFact =
    node.type === "CallExpression" &&
    node.callee.type === "MemberExpression" &&
    core.holdsFact(node.callee.object, facts);
  for (const child of childrenOf(node)) {
    if (FUNCTIONS.has(child.type)) {
      const known = isOnFact ? new Set([...facts, ...child.params.flatMap(namesIn)]) : core.factsInside(child, facts);
      yield* breachesInside(child, { core, facts: known, within: false });
    } else {
      yield* breachesIn(child, { core, facts, within });
    }
  }
}

function* breachesIn(node, { core, facts, within }) {
  if (node.type === "VariableDeclarator" && node.init !== null) {
    learn(node, { core, facts });
  }
  const joins = joined(node).filter((part) => core.holdsFact(part, facts)).length > 1;
  const breaks = !within && (core.isShownOrNot(node) || joins);
  if (breaks) {
    yield node.start;
  }
  yield* breachesInside(node, { core, facts, within: within || breaks });
}

function joinedBreaches(path) {
  const body = readFileSync(path, "utf8");
  const { program } = parseSync(path, body);
  const found = [...breachesIn(program, { core: new Core(program), facts: new Set(), within: false })];
  return found.map((start) => `${path}:${body.slice(0, start).split("\n").length}: ${SAYS}`);
}

const breaches = process.argv.slice(2).flatMap(joinedBreaches);
process.stdout.write(breaches.map((line) => `${line}\n`).join(""));
process.exitCode = breaches.length > 0 ? 1 : 0;
