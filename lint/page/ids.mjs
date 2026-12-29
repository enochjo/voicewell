import { SyntaxKind } from "typescript/unstable/ast";
import {
  isArrowFunction,
  isBinaryExpression,
  isCallExpression,
  isElementAccessExpression,
  isIdentifier,
  isImportSpecifier,
  isJsxAttribute,
  isJsxExpression,
  isObjectLiteralExpression,
  isPropertyAssignment,
  isReturnStatement,
  isShorthandPropertyAssignment,
  isVariableDeclaration,
} from "typescript/unstable/ast/is";
import { TypeFlags } from "typescript/unstable/sync";
import { bare, isFunction, isInAType, isMember, memberOf, within } from "./reading.mjs";

const READERS = new Set(["fieldsOf", "is", "oneOf", "read"]);
const GENERATED = new Set(["wire/front_desk_asks.ts", "wire/read.ts", "wire/session_messages.ts"]);
const READS_FROM_OUTSIDE = {
  "core/kept.ts": "what the phone keeps is text from an older page",
  "core/front_desk.ts": "the Front desk's answers, and a key the phone was given",
  "core/whole_page.ts": "what a session says",
};
const TAKEN_FROM_TEXT = {
  hostKeyIn: {
    "core/ending.ts": "it ends only a session this phone hosts, whose key is the Host's",
    "core/joining.ts": "it starts or cancels only a session this phone hosts, whose key is the Host's",
  },
  pageKeyIn: {
    "core/invitation.ts": "the Invite link the page was opened with holds the key",
    "core/kept.ts": "the phone kept the key of the session it was in",
  },
  signInMarkIn: { "core/kept.ts": "the phone kept the mark of who signed in" },
};
const PICKS_BY_PLACE = new Set(["at", "charAt", "slice", "splice", "toSpliced", "with"]);

const isTakenElsewhere = (node, page) =>
  isIdentifier(node) &&
  Object.hasOwn(TAKEN_FROM_TEXT, node.text) &&
  page.sourceOf(node) === "core/front_desk.ts" &&
  page.path !== "core/front_desk.ts" &&
  !Object.hasOwn(TAKEN_FROM_TEXT[node.text], page.path);

const isReadElsewhere = (node, page) =>
  isIdentifier(node) &&
  !isInAType(node) &&
  !isImportSpecifier(node.parent) &&
  READERS.has(node.text) &&
  page.sourceOf(node) === "wire/read.ts" &&
  !(GENERATED.has(page.path) || Object.hasOwn(READS_FROM_OUTSIDE, page.path));

const isAnId = (type, page) => page.partsOf(type).some((part) => page.isNamed(part));

const isAnyValue = (type, page) =>
  page.partsOf(type).some(({ flags }) => (flags & (TypeFlags.String | TypeFlags.Number)) !== 0) && !isAnId(type, page);

const isOurField = (field, page) => {
  const meant = page.meantBy(field.parent);
  return meant !== undefined && page.isOurField(meant, page.text(field.name));
};

function isHandedToOurs(node, page) {
  const { parent } = node;
  if (isCallExpression(parent)) {
    return parent.arguments.includes(node) && page.isOurCall(parent);
  }
  if (isPropertyAssignment(parent) || isShorthandPropertyAssignment(parent)) {
    return isObjectLiteralExpression(parent.parent) && isOurField(parent, page);
  }
  if (isJsxExpression(parent)) {
    return isJsxAttribute(parent.parent) && page.text(parent.parent.name) !== "key" && isOnOurs(parent.parent);
  }
  return (
    (isVariableDeclaration(parent) && parent.initializer === node) ||
    isReturnStatement(parent) ||
    (isArrowFunction(parent) && parent.body === node)
  );
}

const isOnOurs = (attribute) => /^[A-Z]/.test(attribute.parent.parent.tagName.text ?? "");

function isLoosened(node, page) {
  if (!(isIdentifier(node) || isMember(node) || isCallExpression(node)) || isInAType(node) || page.isIn("wire/")) {
    return false;
  }
  if (!(isHandedToOurs(node, page) && isAnId(page.typeOf(node), page))) {
    return false;
  }
  const meant = page.meantBy(node);
  return meant !== undefined && isAnyValue(meant, page);
}

const holdsAnId = (node, page) =>
  [node, ...within(node)].some(
    (each) => (isIdentifier(each) || isMember(each)) && !isFunction(each) && isAnId(page.typeOf(each), page),
  );

function isAPlace(node, page) {
  if (isElementAccessExpression(node)) {
    return holdsAnId(node.argumentExpression, page);
  }
  const callee = isCallExpression(node) ? bare(node.expression) : null;
  return (
    callee !== null &&
    isMember(callee) &&
    PICKS_BY_PLACE.has(memberOf(callee)) &&
    node.arguments.some((each) => holdsAnId(each, page))
  );
}

const SUMS = new Set([
  ...[SyntaxKind.PlusToken, SyntaxKind.MinusToken, SyntaxKind.AsteriskToken, SyntaxKind.SlashToken],
  ...[SyntaxKind.PercentToken, SyntaxKind.PlusEqualsToken, SyntaxKind.MinusEqualsToken],
]);
const COUNTED = {
  "core/conversation.ts": "Voices are numbered in the order they first speak, and wear the colours there are in turn",
};

const isCounted = (node, page) =>
  isBinaryExpression(node) &&
  SUMS.has(node.operatorToken.kind) &&
  !Object.hasOwn(COUNTED, page.path) &&
  [node.left, node.right].some((each) => isAnId(page.typeOf(each), page));

export const ids = [
  {
    id: "ids.read",
    says: "Only what comes from outside is read, so that an id is only ever one the Front desk or a session gave. Hand the id along from where it was read",
    finds: (node, page) => isTakenElsewhere(node, page) || isReadElsewhere(node, page),
  },
  {
    id: "ids.loosened",
    says: "This takes an id as any number or text, so another id could be handed in its place. Say which id it is in the type",
    finds: (node, page) => isLoosened(node, page),
  },
  {
    id: "ids.as-a-place",
    says: "An id says which one, not where it stands or how many there are. Find the one with this id, or keep them in a ReadonlyMap by id",
    finds: (node, page) => isAPlace(node, page) || isCounted(node, page),
  },
];
