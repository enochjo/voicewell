import { SyntaxKind } from "typescript/unstable/ast";
import {
  isArrayLiteralExpression,
  isBinaryExpression,
  isCallExpression,
  isConditionalExpression,
  isIdentifier,
  isIfStatement,
  isInterfaceDeclaration,
  isJsxAttribute,
  isJsxExpression,
  isNewExpression,
  isParameterDeclaration,
  isPrefixUnaryExpression,
  isSpreadElement,
  isTypeAliasDeclaration,
  isTypeLiteralNode,
  isUnionTypeNode,
  isVariableDeclaration,
} from "typescript/unstable/ast/is";
import { TypeFlags } from "typescript/unstable/sync";
import { around, bare, functionCalled, isEqualTo, isMember, namesOf } from "./reading.mjs";

const JOINS = new Set([SyntaxKind.AmpersandAmpersandToken, SyntaxKind.BarBarToken]);
const FEWEST_TOLD_APART = 3;
const APART = {
  "core/kept.ts Kept": {
    fields: ["signIn", "key", "lastStart"],
    why: "a phone keeps who signed in, the session it is in and how the last one began, each on its own",
  },
  "core/place.ts AtStart": {
    fields: ["speaks", "problem", "open", "row", "member", "cancelling"],
    why: "each row stays open in its panel while the panel is shut, and a last session ends whatever is open",
  },
  "core/place.ts OfSession": {
    fields: ["speaks", "invited", "copying"],
    why: "people choose a language, answer the Invite and copy its link in any order",
  },
  "core/place.ts InSession": {
    fields: ["speaks", "invited", "copying", "membership", "creditsLow"],
    why: "becoming a Member, copying the link, changing language and running low come in any order",
  },
  "core/place.ts Joining": {
    fields: ["speaks", "invited", "copying", "pace", "lost"],
    why: "a session joined again after a lost connection keeps whatever of these there was",
  },
  "core/place.ts StartingUp": {
    fields: ["speaks", "invited", "copying", "pace", "lost", "stage", "silent"],
    why: "the Front desk may be slow at any stage, first start or not, whatever the person is doing",
  },
  "core/sign_in.ts Account": {
    fields: ["group", "chosenVoice", "buyNote", "refundable", "refunded"],
    why: "choosing a Group, choosing a voice and buying have nothing to do with one another",
  },
  "core/sign_in.ts SigningIn": {
    fields: ["mark", "group", "silent"],
    why: "a phone that kept no mark can still know its last Group, and the Front desk may be slow for any",
  },
};

const isANumber = (node) => node.kind === SyntaxKind.NumericLiteral;

const isMadeYesOrNo = (value) =>
  isCallExpression(value) &&
  isIdentifier(value.expression) &&
  value.expression.text === "Boolean" &&
  value.arguments.every((each) => isYesOrNo(each) || isANumber(bare(each)));

export const isYesOrNo = (node) => {
  const value = bare(node);
  return (
    value.kind === SyntaxKind.TrueKeyword ||
    value.kind === SyntaxKind.FalseKeyword ||
    isMadeYesOrNo(value) ||
    (isPrefixUnaryExpression(value) &&
      value.operator === SyntaxKind.ExclamationToken &&
      (isYesOrNo(value.operand) || isANumber(bare(value.operand))))
  );
};

function isAlwaysTheSame(node, page) {
  const value = bare(node);
  if (!isMember(value)) {
    return false;
  }
  return (
    page.partsOf(page.typeOf(value)).every((part) => part.isBooleanLiteralType?.() === true) &&
    page.partsOf(page.typeOf(value)).length === 1
  );
}

const saysYesOrNo = (node, page) => isYesOrNo(node) || isAlwaysTheSame(node, page);

const handsYesOrNo = (node, page) =>
  saysYesOrNo(node, page) ||
  (isSpreadElement(node) &&
    isArrayLiteralExpression(bare(node.expression)) &&
    bare(node.expression).elements.some((each) => saysYesOrNo(each, page)));

function isPassed(node, page) {
  if (isCallExpression(node) || isNewExpression(node)) {
    return (node.arguments ?? []).some((each) => handsYesOrNo(each, page)) && page.isOurCall(node);
  }
  if (!isJsxAttribute(node)) {
    return false;
  }
  const tag = node.parent.parent.tagName;
  const told = node.initializer;
  const value = told !== undefined && isJsxExpression(told) ? told.expression : told;
  const isOurs = isIdentifier(tag) && /^[A-Z]/.test(tag.text) && !page.isGlobal(tag);
  return isOurs && (value === undefined || saysYesOrNo(value, page));
}

const isZeroOrOne = (node) => isANumber(node) && (node.text === "0" || node.text === "1");

function isTested(name) {
  const { parent } = name;
  if (isBinaryExpression(parent)) {
    const isCompared = isEqualTo(parent) && [parent.left, parent.right].some((each) => isZeroOrOne(bare(each)));
    return isCompared || (JOINS.has(parent.operatorToken.kind) && parent.left === name);
  }
  if (isPrefixUnaryExpression(parent)) {
    return parent.operator === SyntaxKind.ExclamationToken;
  }
  return (
    (isIfStatement(parent) && parent.expression === name) ||
    (isConditionalExpression(parent) && parent.condition === name)
  );
}

function isABit(node, page) {
  if (isUnionTypeNode(node)) {
    const numbers = node.types.filter((each) => each.literal !== undefined && isANumber(each.literal));
    return numbers.length > 1;
  }
  const fn = isCallExpression(node) ? functionCalled(node, page) : null;
  return (
    fn !== null &&
    node.arguments.some((each, at) => {
      const taken = fn.parameters[at];
      const isNamed = taken !== undefined && isParameterDeclaration(taken) && isIdentifier(taken.name);
      return isZeroOrOne(bare(each)) && isNamed && namesOf(taken.name, page).some(isTested);
    })
  );
}

const isConst = (declared) => (declared.parent.flags & 2) !== 0;

const isMaybe = (type, page) =>
  page.partsOf(type).some((part) => (part.flags & (TypeFlags.Null | TypeFlags.Undefined)) !== 0);

const isAFlag = (type, page) =>
  page.partsOf(type).every((part) => (part.flags & (TypeFlags.Boolean | TypeFlags.BooleanLiteral)) !== 0);

function maybesIn(record, page) {
  const fields = page
    .fieldsOf(page.typeOf(record))
    .filter(([, type]) => type !== undefined)
    .map(([{ name }, type]) => ({ name, type }));
  const maybes = fields.filter(({ type }) => isMaybe(type, page));
  const yesOrNo = fields.filter(({ type }) => isAFlag(type, page));
  return maybes.length > 1 ? [...maybes, ...yesOrNo].map(({ name }) => name) : [];
}

const nameOf = (record) => {
  const named = isInterfaceDeclaration(record) ? record : around(record, isTypeAliasDeclaration);
  return named?.name.text ?? "";
};

function mayContradict(record, page) {
  if (!((isInterfaceDeclaration(record) || isTypeLiteralNode(record)) && page.isIn("core/"))) {
    return false;
  }
  const name = nameOf(record);
  const known = APART[`${page.path} ${name}`]?.fields ?? [];
  const maybes = name.endsWith("Shown") ? [] : maybesIn(record, page);
  return maybes.length >= FEWEST_TOLD_APART && maybes.some((each) => !known.includes(each));
}

export const flags = [
  {
    id: "flags.passed",
    everywhere: true,
    says: "Nobody reading this can tell what the yes or no means. Write two functions or components, or hand in a word or an object whose field names it",
    finds: (node, page) => isPassed(node, page),
  },
  {
    id: "flags.named",
    everywhere: true,
    says: "A yes or no that never changes only hides a flag from its call. Write two functions, or hand in an object whose field names it",
    finds: (node) =>
      isVariableDeclaration(node) && node.initializer !== undefined && isYesOrNo(node.initializer) && isConst(node),
  },
  {
    id: "flags.bit",
    everywhere: true,
    says: "This number stands for a yes or no, or for one of a few states. Name the states there are, as words",
    finds: (node, page) => isABit(node, page),
  },
  {
    id: "records.maybes",
    says: "These fields may each be missing, or yes or no, and many ways of being so never happen together. Name the states that do, as one field whose kind says which. If any may go with any, name them in APART of lint/page/flags.mjs, with why",
    finds: (node, page) => mayContradict(node, page),
  },
];
