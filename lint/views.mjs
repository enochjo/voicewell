import { readFileSync } from "node:fs";
import { parseSync } from "rolldown/utils";

const SAYS =
  "views: This view joins facts from the core into an answer of its own. Add a function to core/ that gives the answer";
const FUNCTIONS = new Set(["ArrowFunctionExpression", "FunctionDeclaration", "FunctionExpression"]);
const JOINS = new Set(["&&", "||", "??"]);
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

function joinedBreaches(path) {
  const body = readFileSync(path, "utf8");
  const { program } = parseSync(path, body);
  const imported = program.body.filter(({ type }) => type === "ImportDeclaration");
  const fromCore = new Set(
    imported
      .filter(({ source }) => FROM_CORE.test(source.value))
      .flatMap(({ specifiers }) => specifiers.map(({ local }) => local.name)),
  );
  const shapes = new Map(
    program.body
      .map((each) => each.declaration ?? each)
      .filter(({ type }) => type === "TSInterfaceDeclaration")
      .map((each) => [each.id.name, each.body.body]),
  );
  const found = [];

  const isOfCore = (type) =>
    isNode(type) && ((type.type === "Identifier" && fromCore.has(type.name)) || childrenOf(type).some(isOfCore));

  function membersOf(type) {
    if (type?.type === "TSTypeLiteral") {
      return type.members;
    }
    return type?.type === "TSTypeReference" ? shapes.get(type.typeName.name) : null;
  }

  function factsGiven(param) {
    const type = param.typeAnnotation?.typeAnnotation;
    const members = membersOf(type);
    if (!members || param.type !== "ObjectPattern") {
      return isOfCore(type) ? namesIn(param) : [];
    }
    const ofCore = new Set(members.filter((each) => isOfCore(each.typeAnnotation)).map((each) => each.key.name));
    return param.properties.filter((each) => ofCore.has(each.key?.name)).flatMap((each) => namesIn(each.value));
  }

  function holdsFact(node, facts) {
    if (!isNode(node) || FUNCTIONS.has(node.type) || node.type.startsWith("JSX") || node.type === "NewExpression") {
      return false;
    }
    switch (node.type) {
      case "Identifier":
        return facts.has(node.name);
      case "CallExpression":
        return node.callee.type === "Identifier" ? fromCore.has(node.callee.name) : holdsFact(node.callee, facts);
      case "MemberExpression":
        return holdsFact(node.object, facts) || (node.computed && holdsFact(node.property, facts));
      case "Property":
        return holdsFact(node.value, facts);
      default:
        return childrenOf(node).some((each) => holdsFact(each, facts));
    }
  }

  function partsOf(node) {
    if (node.type === "LogicalExpression" && JOINS.has(node.operator)) {
      return [...partsOf(node.left), ...partsOf(node.right)];
    }
    if (node.type === "UnaryExpression" && node.operator === "!") {
      return partsOf(node.argument);
    }
    return node.type === "ParenthesizedExpression" ? partsOf(node.expression) : [node];
  }

  const isNothing = (node) => node.type === "Literal" && node.raw === "null";
  const asksCore = (node) =>
    node.type === "CallExpression" && node.callee.type === "Identifier" && fromCore.has(node.callee.name);
  const isShownOrNot = ({ consequent, alternate }) =>
    (isNothing(consequent) && asksCore(alternate)) || (asksCore(consequent) && isNothing(alternate));

  const isYesOrNo = (node) => node.type === "Literal" && typeof node.value === "boolean";

  function joined(node) {
    if (node.type === "LogicalExpression" && JOINS.has(node.operator)) {
      return partsOf(node);
    }
    if (node.type === "ConditionalExpression" && [node.consequent, node.alternate].some(isYesOrNo)) {
      return [node.test, node.consequent, node.alternate].flatMap(partsOf);
    }
    return [];
  }

  function factsInside(fn, facts) {
    const given = fn.params.flatMap(factsGiven);
    const names = fn.params.flatMap(namesIn);
    return new Set([...[...facts].filter((name) => !names.includes(name)), ...given]);
  }

  function learn({ id, init }, facts) {
    const isPage = init.type === "CallExpression" && init.callee.name === "usePage";
    const isFact = holdsFact(init, facts);
    for (const name of namesIn(id)) {
      if (isPage ? name === "signIn" : isFact) {
        facts.add(name);
      } else {
        facts.delete(name);
      }
    }
  }

  function lookInto(node, facts, within) {
    const isOnFact =
      node.type === "CallExpression" && node.callee.type === "MemberExpression" && holdsFact(node.callee.object, facts);
    for (const child of childrenOf(node)) {
      if (!FUNCTIONS.has(child.type)) {
        look(child, facts, within);
      } else if (isOnFact) {
        lookInto(child, new Set([...facts, ...child.params.flatMap(namesIn)]), false);
      } else {
        lookInto(child, factsInside(child, facts), false);
      }
    }
  }

  function look(node, facts, within) {
    if (node.type === "VariableDeclarator" && node.init !== null) {
      learn(node, facts);
    }
    const hides = node.type === "ConditionalExpression" && isShownOrNot(node);
    const breaks = !within && (hides || joined(node).filter((part) => holdsFact(part, facts)).length > 1);
    if (breaks) {
      found.push(`${path}:${body.slice(0, node.start).split("\n").length}: ${SAYS}`);
    }
    lookInto(node, facts, within || breaks);
  }

  look(program, new Set(), false);
  return found;
}

const breaches = process.argv.slice(2).flatMap(joinedBreaches);
process.stdout.write(breaches.map((line) => `${line}\n`).join(""));
process.exitCode = breaches.length > 0 ? 1 : 0;
