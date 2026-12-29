import { SyntaxKind } from "typescript/unstable/ast";
import {
  isArrayLiteralExpression,
  isBlock,
  isCallExpression,
  isCatchClause,
  isExpressionStatement,
  isFunctionDeclaration,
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
import { around, bare, isAtTheTop, isFunction, isMember, isWords, memberOf, within } from "./reading.mjs";

const ONLY_LOGGED = {
  "world/phone_connections.ts openRecorder": "sound that won't close is let go of all the same, and nobody hears it",
  "world/world.ts keep": "a phone that keeps nothing still works, and only opens afresh",
};
const NOTHING_READ = {
  "wire/read.ts read": "that text can't be read is the answer, and whoever asks must meet it",
  "world/world.ts kept": "a phone that lets nothing be kept has kept nothing",
};
const FAILS = new Set(["catch", "then"]);

function isAllowed(table, node, page) {
  const named = around(node, (each) => isFunctionDeclaration(each));
  return named !== undefined && Object.hasOwn(table, `${page.path} ${named.name?.text}`);
}

const isALog = (node) => {
  const callee = isCallExpression(node) ? bare(node.expression) : null;
  return callee !== null && isMember(callee) && isIdentifier(callee.expression) && callee.expression.text === "console";
};

const stepsOf = ({ body }) =>
  isBlock(body)
    ? body.statements.map((each) => (isExpressionStatement(each) ? bare(each.expression) : each))
    : [bare(body)];

const onlyLogs = (body) => {
  const steps = stepsOf({ body });
  return steps.length > 0 && steps.every(isALog);
};

function meetsAFailure(fn) {
  const call = fn.parent;
  if (!(isCallExpression(call) && isMember(bare(call.expression)))) {
    return false;
  }
  const name = memberOf(bare(call.expression));
  return FAILS.has(name) && (name === "catch" || call.arguments.indexOf(fn) === 1);
}

const isLoggedByName = (node, page) => {
  const [, failed] = isCallExpression(node) ? node.arguments : [];
  const callee = isCallExpression(node) ? bare(node.expression) : null;
  const met = callee !== null && isMember(callee) && memberOf(callee) === "catch" ? node.arguments[0] : failed;
  const named = met !== undefined && isIdentifier(met) && callee !== null && FAILS.has(memberOf(callee));
  const fn = named ? page.declarationOf(met) : undefined;
  const does = fn !== undefined && isVariableDeclaration(fn) ? fn.initializer : fn;
  return does !== undefined && isFunction(does) && onlyLogs(does.body);
};

const isOnlyLogged = (node, page) =>
  isLoggedByName(node, page) ||
  (isCatchClause(node) ? onlyLogs(node.block) : isFunction(node) && meetsAFailure(node) && onlyLogs(node.body));

const meetsIt = ({ kind }) => kind === SyntaxKind.CallExpression || kind === SyntaxKind.ThrowStatement;

const isSwallowed = (node) => isCatchClause(node) && ![...within(node.block)].some(meetsIt);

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

const wordsWritten = (node) => {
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
    id: "failures.only-logged",
    says: "Nobody reads this phone's log, so whoever waits is never told. Report a happening, and let core/ say so",
    finds: (node, page) => isOnlyLogged(node, page) && !isAllowed(ONLY_LOGGED, node, page),
  },
  {
    id: "failures.swallowed",
    says: "This gives the same answer for every failure, bugs too. Catch the one that is expected, and throw the rest again",
    finds: (node, page) => isSwallowed(node) && !isAllowed(NOTHING_READ, node, page),
  },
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
    says: "These same words are listed elsewhere, so one added there is missed here. Give them one name, and use it in both",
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
