import { SyntaxKind } from "typescript/unstable/ast";
import {
  isArrayLiteralExpression,
  isBinaryExpression,
  isBindingElement,
  isCallExpression,
  isCaseClause,
  isDefaultClause,
  isElementAccessExpression,
  isIdentifier,
  isPropertyAccessExpression,
  isRegularExpressionLiteral,
  isSwitchStatement,
  isTemplateExpression,
} from "typescript/unstable/ast/is";
import { TypeFlags } from "typescript/unstable/sync";
import { excepted } from "./excepted.mjs";
import { isYesOrNo } from "./flags.mjs";
import { bare, isEqualTo, isMember, isWords, memberOf } from "./reading.mjs";
import { jobsOf } from "./token_jobs.mjs";

const LOOKS_FOR = new Set(["endsWith", "includes", "indexOf", "is", "match", "search", "startsWith", "test"]);
const HANDS_ON = new Set(["apply", "bind", "call"]);
const HOLDS_A_GAP = /\p{L} | \p{L}/u;

const isTemplatePart = ({ kind }) =>
  kind === SyntaxKind.TemplateHead || kind === SyntaxKind.TemplateMiddle || kind === SyntaxKind.TemplateTail;

const isAWordOfASet = (node, page) => {
  const parts = page
    .partsOf(page.typeOf(node))
    .filter(({ flags }) => (flags & (TypeFlags.Undefined | TypeFlags.Null)) === 0);
  return parts.length > 1 && parts.every((part) => part.isStringLiteralType());
};

const isLookedUpInSome = (node, page) =>
  isElementAccessExpression(node) &&
  isAWordOfASet(node.argumentExpression, page) &&
  page.partsOf(page.typeOf(node)).some(({ flags }) => (flags & TypeFlags.Undefined) !== 0);

const isSwitchOnTruth = (node) => isSwitchStatement(node) && isYesOrNo(node.expression);

const wordOf = (type) => (type.isLiteralType() ? String(type.value) : `${type.flags}`);

function leavesOut(node, page) {
  const asked = page.partsOf(page.typeOf(node.expression));
  const isAFixedSet = asked.every(
    (part) => (part.flags & (TypeFlags.Literal | TypeFlags.Undefined | TypeFlags.Null)) !== 0,
  );
  const named = new Set(
    node.caseBlock.clauses
      .filter(isCaseClause)
      .flatMap((each) => page.partsOf(page.typeOf(each.expression)))
      .map(wordOf),
  );
  return isAFixedSet && asked.some((part) => !named.has(wordOf(part)));
}

const isPartOfASentence = (node) => {
  if (isTemplateExpression(node)) {
    return HOLDS_A_GAP.test(node.head.text) || node.templateSpans.some(({ literal }) => HOLDS_A_GAP.test(literal.text));
  }
  return isBinaryExpression(node) && node.operatorToken.kind === SyntaxKind.PlusToken
    ? [bare(node.left), bare(node.right)].some(isPartOfASentence)
    : isWords(node) && HOLDS_A_GAP.test(node.text);
};

const isASentence = (node, page) => {
  if (isTemplateExpression(node) || isBinaryExpression(node)) {
    return isPartOfASentence(node);
  }
  if (isRegularExpressionLiteral(node)) {
    return /\p{L} \p{L}/u.test(node.text);
  }
  const type = page.typeOf(node);
  return (
    (type?.isStringLiteralType() === true && /\S\s+\S/.test(type.value)) || (isWords(node) && /\S\s+\S/.test(node.text))
  );
};

function looksFor(node) {
  if (isBinaryExpression(node) && isEqualTo(node)) {
    return [bare(node.left), bare(node.right)];
  }
  if (isCaseClause(node)) {
    return [bare(node.expression)];
  }
  const callee = isCallExpression(node) ? bare(node.expression) : null;
  if (callee === null || !isMember(callee) || !LOOKS_FOR.has(memberOf(callee))) {
    return [];
  }
  const holder = bare(callee.expression);
  return [holder, ...node.arguments.map(bare), ...(isArrayLiteralExpression(holder) ? holder.elements.map(bare) : [])];
}

const BLANK_FROM_THE_SESSION = excepted("BLANK_FROM_THE_SESSION of lint/page/answers.mjs", {
  "core/conversation.ts caption": "a session started before a deploy still sends no caption as an empty one",
});

const fieldRead = (node, page) => {
  if (isPropertyAccessExpression(node)) {
    return { of: page.typeOf(node.expression), name: node.name.text };
  }
  const declared = isIdentifier(node) ? page.declarationOf(node) : undefined;
  return declared !== undefined && isBindingElement(declared) && isIdentifier(declared.name)
    ? { of: page.typeOf(declared.parent), name: (declared.propertyName ?? declared.name).text }
    : { of: undefined, name: "" };
};

const isOurText = (node, page) => {
  const { of, name } = fieldRead(bare(node), page);
  return (
    of !== undefined &&
    page.isOurField(of, name) &&
    page.partsOf(page.typeOf(bare(node))).every((part) => (part.flags & TypeFlags.StringLike) !== 0) &&
    !BLANK_FROM_THE_SESSION.lets(`${page.path} ${name}`)
  );
};

const isNoText = (node) => isWords(bare(node)) && bare(node).text === "";

const isUnread = (node, page) =>
  page
    .partsOf(page.typeOf(node))
    .some(({ flags }) => (flags & (TypeFlags.NonPrimitive | TypeFlags.Unknown | TypeFlags.Any)) !== 0);

const isAMarkOfOurs = (node, page) => (page.typeOf(node).flags & TypeFlags.UniqueESSymbol) !== 0;

export const answers = [
  {
    id: "records.blank",
    says: "This field says there is none by being empty, and no type reminds a reader. Give it null",
    finds: (node, page) => {
      if (!isBinaryExpression(node)) {
        return false;
      }
      const { left, right, operatorToken } = node;
      return (
        (operatorToken.kind === SyntaxKind.BarBarToken && isOurText(left, page)) ||
        (isEqualTo(node) && ((isNoText(right) && isOurText(left, page)) || (isNoText(left) && isOurText(right, page))))
      );
    },
  },
  {
    id: "kinds.default",
    everywhere: true,
    says: "This treats every kind it doesn't name alike, so one added later is taken in without a word. Name each, and lint asks about the next",
    finds: (node) => isDefaultClause(node),
  },
  {
    id: "kinds.left-out",
    everywhere: true,
    says: "This switch leaves a kind out, and nothing says what becomes of it. Name every one",
    finds: (node, page) =>
      isSwitchStatement(node) && !node.caseBlock.clauses.some(isDefaultClause) && leavesOut(node, page),
  },
  {
    id: "kinds.compared",
    says: "This asks after some of a known few words, and treats the rest alike. Write a switch that names every one",
    finds: (node, page) => isSwitchOnTruth(node) || isLookedUpInSome(node, page),
  },
  {
    id: "kinds.shape",
    says: "This tells kinds apart by a field they happen to have, so one added later may slip in. Switch on the kind",
    finds: (node, page) =>
      isBinaryExpression(node) &&
      node.operatorToken.kind === SyntaxKind.InKeyword &&
      isWords(bare(node.left)) &&
      !(page.isIn("wire/") || isUnread(node.right, page)),
  },
  {
    id: "outside.shape",
    says: "This works out by hand what came from outside, and checks only the part it looks at. Read it with oneOf in wire/read.ts, which checks every field",
    finds: (node, page) =>
      isBinaryExpression(node) &&
      node.operatorToken.kind === SyntaxKind.InKeyword &&
      !(page.isIn("wire/") || isAMarkOfOurs(node.left, page)) &&
      isUnread(node.right, page),
  },
  {
    id: "flags.handed-on",
    everywhere: true,
    says: "This calls a function round the back, where lint can't see what it is given. Call it",
    finds: (node, page) =>
      isMember(node) && HANDS_ON.has(memberOf(node)) && page.givenTo(page.typeOf(node.expression)).length > 0,
  },
  {
    id: "words.compared",
    says: "These words are for a person, and change with the next wording. Compare a kind, or a word of the code's own",
    finds: (node, page) => looksFor(node).some((each) => isASentence(each, page)),
  },
  {
    id: "looks.token",
    says: "This token is for one property of a style sheet, so code that borrows it moves with the wrong thing. Give this job a token of its own in look/tokens.css",
    finds: (node) =>
      (isWords(node) || isTemplatePart(node)) &&
      [...node.text.matchAll(/--[\w-]+/g)].some(([token]) => jobsOf(token).length > 0),
  },
];
