const FROM_CORE = /(^|\/)core\//;

export const isNode = (value) => typeof value?.type === "string";
export const childrenOf = (node) =>
  Object.values(node)
    .flat()
    .filter((value) => isNode(value));
export const isNothing = (node) => node.type === "Literal" && node.raw === "null";

export const importedFromCore = ({ body }) =>
  new Set(
    body
      .filter(({ type, source }) => type === "ImportDeclaration" && FROM_CORE.test(source.value))
      .flatMap(({ specifiers }) => specifiers.map(({ local }) => local.name)),
  );

export function namesIn(pattern) {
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

export const asksCore = (node, names) =>
  node?.type === "CallExpression" && node.callee.type === "Identifier" && names.has(node.callee.name);
