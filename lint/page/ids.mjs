import { SyntaxKind } from "typescript/unstable/ast";
import {
  isArrowFunction,
  isBinaryExpression,
  isCallExpression,
  isElementAccessExpression,
  isExpression,
  isIdentifier,
  isImportSpecifier,
  isJsxAttribute,
  isJsxExpression,
  isJsxSpreadAttribute,
  isNewExpression,
  isObjectLiteralExpression,
  isPrefixUnaryExpression,
  isPropertyAssignment,
  isReturnStatement,
  isShorthandPropertyAssignment,
  isTemplateSpan,
  isVariableDeclaration,
} from "typescript/unstable/ast/is";
import { TypeFlags } from "typescript/unstable/sync";
import { around, bare, isEqualTo, isFunction, isInAType, isMember, memberOf, namedAround, within } from "./reading.mjs";

const READERS = new Set(["fieldsOf", "is", "oneOf", "read"]);
const GENERATED = new Set(["wire/front_desk_asks.ts", "wire/read.ts", "wire/session_messages.ts"]);
const READS_FROM_OUTSIDE = {
  "core/kept.ts": "what the phone keeps is text from an older page",
  "core/readable.ts": "a language's code, as the phone kept it or our own list spells it",
  "core/front_desk.ts": "the Front desk's answers, and a key the phone was given",
  "core/whole_page.ts": "what a session says",
};
const TAKEN_FROM_TEXT = {
  hostKeyMade: {
    "core/ending.ts": "it ends only a session this phone hosts, whose key is the Host's",
    "core/joining.ts": "it starts or cancels only a session this phone hosts, whose key is the Host's",
  },
  languageIn: {
    "core/kept.ts": "the phone kept the language somebody last read in",
    "core/languages.ts": "each language there is to choose is read from our own list",
  },
  pageKeyIn: {
    "core/invitation.ts": "the Invite link the page was opened with holds the key",
    "core/kept.ts": "the phone kept the key of the session it was in",
  },
  signInMarkIn: { "core/kept.ts": "the phone kept the mark of who signed in" },
};
const READ_IN = new Set(["core/front_desk.ts", "core/readable.ts"]);
const PICKS_BY_PLACE = new Set(["at", "charAt", "slice", "splice", "toSpliced", "with"]);

const isTakenElsewhere = (node, page) =>
  isIdentifier(node) &&
  Object.hasOwn(TAKEN_FROM_TEXT, node.text) &&
  READ_IN.has(page.sourceOf(node)) &&
  page.path !== page.sourceOf(node) &&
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
  page.partsOf(type).some((part) => (part.flags & (TypeFlags.String | TypeFlags.Number)) !== 0 && !page.isNamed(part));

const COLLECTIONS = /^(?:Readonly)?(?:Array|Map|Set)$|^Iterable$/;

const isACollection = (type) => COLLECTIONS.test(type.getSymbol()?.name ?? "");

const isATuple = (type) => type.isTypeReference() && type.getSymbol() === undefined;

const isHeld = (given, wanted, page) =>
  (isACollection(given) && isACollection(wanted)) ||
  (isATuple(given) && isATuple(wanted)) ||
  (given.getSymbol() !== undefined &&
    given.getSymbol()?.id === wanted.getSymbol()?.id &&
    page.argumentsOf(wanted).length > 0);

const mayBeAnId = (type, page) => isAnId(type, page) || (page.isGeneric(type) && isAnyValue(page.boundOf(type), page));

function loosens(given, wanted, page) {
  if (given === undefined || wanted === undefined || given.id === wanted.id) {
    return false;
  }
  return page.askedOnce(`loosens ${given.id} ${wanted.id}`, () => loosensInside(given, wanted, page));
}

const loosensInside = (given, wanted, page) =>
  (mayBeAnId(given, page) && !page.isGeneric(wanted) && isAnyValue(wanted, page)) ||
  page
    .partsOf(given)
    .some((from) => page.partsOf(wanted).some((to) => from.isObjectType() && loosensWithin(from, to, page)));

function loosensWithin(from, to, page) {
  if (!to.isObjectType() || page.isGeneric(to)) {
    return false;
  }
  if (isHeld(from, to, page)) {
    const held = page.argumentsOf(from);
    return page.argumentsOf(to).some((each, at) => loosens(held[at], each, page));
  }
  const [gives] = page.answersOf(from);
  const [wants] = page.answersOf(to);
  if (wants !== undefined) {
    const told = page.givenTo(to);
    return loosens(gives, wants, page) || page.givenTo(from).some((each, at) => loosens(told[at], each, page));
  }
  return page
    .fieldsOf(to)
    .some(([{ name, declarations }, each]) => isOurs(declarations) && loosens(page.fieldOf(from, name), each, page));
}

const isOurs = ([declared]) => declared?.path.includes("/phone_page/") === true;

const isOurField = (field, page) => {
  const meant = page.meantBy(field.parent);
  return meant !== undefined && page.isOurField(meant, page.text(field.name));
};

const HANDS_ON_WHOLE = new Set([
  ...[SyntaxKind.ArrayLiteralExpression, SyntaxKind.ConditionalExpression, SyntaxKind.ParenthesizedExpression],
  SyntaxKind.SatisfiesExpression,
]);

function isHandedToOurs(node, page) {
  const { parent } = node;
  if (HANDS_ON_WHOLE.has(parent.kind) && parent.condition !== node) {
    return isHandedToOurs(parent, page);
  }
  if (isCallExpression(parent)) {
    return parent.arguments.includes(node) && page.isOurCall(parent);
  }
  if (isPropertyAssignment(parent) || isShorthandPropertyAssignment(parent)) {
    return isObjectLiteralExpression(parent.parent) && isOurField(parent, page);
  }
  return isJsxExpression(parent) ? isInOurAttribute(parent, page) : isGivenOn(node);
}

const isInOurAttribute = ({ parent }, page) =>
  isJsxAttribute(parent) && page.text(parent.name) !== "key" && isOnOurs(parent);

const isGivenOn = (node) => {
  const { parent } = node;
  return (
    (isVariableDeclaration(parent) && parent.initializer === node) ||
    (isBinaryExpression(parent) && parent.right === node && parent.operatorToken.kind === SyntaxKind.EqualsToken) ||
    isReturnStatement(parent) ||
    (isArrowFunction(parent) && parent.body === node)
  );
};

const isOnOurs = (attribute) => /^[A-Z]/.test(attribute.parent.parent.tagName.text ?? "");

const isComparedWithAny = (node, page) =>
  isBinaryExpression(node) &&
  isEqualTo(node) &&
  [
    [node.left, node.right],
    [node.right, node.left],
  ].some(([one, other]) => isAnId(page.typeOf(one), page) && isAnyValue(page.typeOf(other), page));

const isPutIn = (node) =>
  isNewExpression(node.parent) &&
  node.parent.expression !== node &&
  !HANDS_ON_WHOLE.has(node.kind) &&
  isExpression(node);

const takesAnyForAnId = (node, page) =>
  ((isFunction(node) && isCallExpression(node.parent)) || isPutIn(node)) &&
  loosens(page.typeOf(node), page.meantBy(node), page);

const isLoosened = (node, page) =>
  !(page.isIn("wire/") || isInAType(node)) &&
  (isComparedWithAny(node, page) ||
    takesAnyForAnId(node, page) ||
    (isExpression(node) &&
      !HANDS_ON_WHOLE.has(node.kind) &&
      isHandedToOurs(node, page) &&
      loosens(page.typeOf(node), page.meantBy(node), page)));

const SPELT = new Set(["join", "toFixed", "toString", "valueOf"]);
const MAKES_TEXT = new Set(["BigInt", "Number", "String"]);
const WRITTEN_WITH = {
  "core/conversation.ts voiceShown": "a Voice that nobody has named is called by its number",
  "session/session_parts.ts circleOf": "a motion finds the circle it grows from by the Turn drawn beside it",
};

const holdsIds = (type, page) =>
  isAnId(type, page) || page.partsOf(type).some((part) => page.argumentsOf(part).some((each) => isAnId(each, page)));

const isAnyName = (node, name, page) => page.text(node) === name;

const heldIn = (type, page) => page.partsOf(type).flatMap((part) => page.argumentsOf(part));

function isSpelt(node, page) {
  if (isPrefixUnaryExpression(node)) {
    return isAnId(page.typeOf(node.operand), page);
  }
  if (isTemplateSpan(node)) {
    return holdsIds(page.typeOf(node.expression), page);
  }
  const callee = isCallExpression(node) ? bare(node.expression) : null;
  if (callee === null) {
    return false;
  }
  if (isAnyName(callee, "JSON.stringify", page)) {
    return !page.isIn("world/");
  }
  if (isAnyName(callee, "Object.fromEntries", page)) {
    return node.arguments.some((each) => heldIn(page.typeOf(each), page).some((one) => holdsIds(one, page)));
  }
  return isMember(callee)
    ? SPELT.has(memberOf(callee)) && holdsIds(page.typeOf(callee.expression), page)
    : MAKES_TEXT.has(callee.text) && node.arguments.some((each) => holdsIds(page.typeOf(each), page));
}

const isDrawn = (node, page) => {
  const at = around(node, (each) => isJsxExpression(each) || isJsxSpreadAttribute(each) || isFunction(each));
  if (at === undefined || !isJsxExpression(at)) {
    return false;
  }
  return !isJsxAttribute(at.parent) || /^(?:aria-|title$|alt$)/.test(page.text(at.parent.name));
};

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
    id: "ids.in-text",
    says: "An id made part of a text can be taken for any other, and one text can stand for two of them. Compare each id by itself. If a person reads it, name the function in WRITTEN_WITH of lint/page/ids.mjs, with why",
    finds: (node, page) =>
      !(page.isIn("wire/") || Object.hasOwn(WRITTEN_WITH, namedAround(node, page))) &&
      isSpelt(node, page) &&
      !isDrawn(node, page),
  },
  {
    id: "ids.as-a-place",
    says: "An id says which one, not where it stands or how many there are. Find the one with this id, or keep them in a ReadonlyMap by id",
    finds: (node, page) => isAPlace(node, page) || isCounted(node, page),
  },
];
