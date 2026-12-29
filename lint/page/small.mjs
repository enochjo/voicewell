import { SyntaxKind } from "typescript/unstable/ast";
import {
  isArrayLiteralExpression,
  isCallExpression,
  isHeritageClause,
  isIdentifier,
  isInterfaceDeclaration,
  isLiteralTypeNode,
  isParameterDeclaration,
  isPropertySignatureDeclaration,
  isRegularExpressionLiteral,
  isTypeReferenceNode,
  isUnionTypeNode,
  isVariableDeclaration,
} from "typescript/unstable/ast/is";
import { around, bare, isAtTheTop, isFunction, isMember, isWords, memberOf } from "./reading.mjs";

const remembersItsPlace = (node) =>
  isRegularExpressionLiteral(node) &&
  /[gy][a-z]*$/.test(node.text) &&
  isAtTheTop(node) &&
  !isCallExpression(node.parent);

const SAYS_A_TIME = new Set(["format", "formatToParts"]);

const saysNow = (node, page) => {
  const isSaidNothing = isCallExpression(node) && node.arguments.every((each) => page.text(each) === "undefined");
  const callee = isSaidNothing ? bare(node.expression) : null;
  const isIntls = callee !== null && isMember(callee) && SAYS_A_TIME.has(memberOf(callee));
  return (
    isIntls && page.partsOf(page.typeOf(callee.expression)).some((part) => part.getSymbol()?.name === "DateTimeFormat")
  );
};

const isPartial = (node, page) => isTypeReferenceNode(node) && page.text(node.typeName) === "Partial";

const mayBeLeftOut = (node, page) => {
  if (isHeritageClause(node)) {
    return node.types.some(({ expression }) => page.text(expression) === "Partial");
  }
  if (isPartial(node, page)) {
    return node.parent.kind === SyntaxKind.IntersectionType;
  }
  const isAnUndefined = node.kind === SyntaxKind.UndefinedKeyword && isUnionTypeNode(node.parent);
  const saysIt = isAnUndefined
    ? around(node, (each) => isPropertySignatureDeclaration(each) || isParameterDeclaration(each) || isFunction(each))
    : undefined;
  return saysIt !== undefined && !isFunction(saysIt);
};

const isAChoice = (node) =>
  isTypeReferenceNode(node.parent) ||
  node.parent.kind === SyntaxKind.ExpressionWithTypeArguments ||
  around(node, isInterfaceDeclaration)?.name.text.endsWith("LeadsTo") ||
  node.parent.kind === SyntaxKind.CallExpression;

const isAList = (node) =>
  isArrayLiteralExpression(node) && isAtTheTop(node) && node.elements.length > 2 && node.elements.every(isWords);

const isACapital = ({ name }) => isIdentifier(name) && /^[A-Z][A-Z\d_]*$/.test(name.text);

const isPlain = (node) => node !== undefined && (isWords(node) || node.kind === SyntaxKind.NumericLiteral);

const wordsWritten = (node) => {
  if (isVariableDeclaration(node) && isAtTheTop(node) && isACapital(node) && isPlain(node.initializer)) {
    return `${node.name.text} ${node.initializer.text}`;
  }
  if (isAList(node)) {
    return node.elements
      .map(({ text }) => text)
      .toSorted()
      .join(" ");
  }
  const words =
    isUnionTypeNode(node) && !isAChoice(node)
      ? node.types.filter((each) => isLiteralTypeNode(each) && isWords(each.literal)).map(({ literal }) => literal.text)
      : [];
  return words.length > 1 ? words.toSorted().join(" ") : null;
};

const written = (page) => page.noted("unions written", () => new Map());

const placeOf = (node, page) => `${page.path}:${node.pos}`;

export const small = [
  {
    id: "state.pattern",
    says: "A pattern with the flag g or y goes on from where it last found something, so it answers differently each time. Write it where it is used, or take the flag out",
    finds: (node) => remembersItsPlace(node),
  },
  {
    id: "core.now",
    says: "With no date given, this says today's, which core/ is never told. Hand the moment in",
    finds: (node, page) => saysNow(node, page),
  },
  {
    id: "inputs.may-be-left-out",
    says: "This may be left out, or undefined, and nothing says what that means. Require it, and write null where there is none",
    finds: (node, page) => !page.isIn("wire/") && mayBeLeftOut(node, page),
  },
  {
    id: "words.written-twice",
    says: "This is written elsewhere too, by the same name or in the same words, so a change there is missed here. If this is a copy of a part, draw that part. If not, export the one there is, and use it in both",
    notes: (node, page) => {
      const words = wordsWritten(node);
      if (words !== null && !written(page).has(words)) {
        written(page).set(words, placeOf(node, page));
      }
    },
    finds: (node, page) => {
      const words = page.isIn("wire/") ? null : wordsWritten(node);
      return words !== null && written(page).get(words) !== placeOf(node, page);
    },
  },
];
