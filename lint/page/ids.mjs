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
import { excepted } from "./excepted.mjs";
import { around, bare, isEqualTo, isFunction, isInAType, isMember, memberOf, namedAround, within } from "./reading.mjs";

const READERS = new Set(["fieldsOf", "is", "oneOf", "read"]);
const GENERATED = new Set(["wire/front_desk_asks.ts", "wire/read.ts", "wire/session_messages.ts"]);
const READS_FROM_OUTSIDE = excepted("READS_FROM_OUTSIDE of lint/page/ids.mjs", {
  "core/front_desk.ts": {
    names: ["answerIn", "hostKeyMade", "hostsKey", "pageKeyIn", "signInMarkIn"],
    why: "the Front desk's answers and each key are checked here, once, before any of the page has them",
  },
  "core/kept.ts": { names: ["aGroup", "readKept"], why: "what the phone keeps is text from an older page" },
  "core/readable.ts languageIn": "a language's code is as the phone kept it, or as our own list spells it",
  "core/whole_page.ts messageIn": "what a session says comes as text, and is checked here once",
});
const TAKEN_FROM_TEXT = excepted("TAKEN_FROM_TEXT of lint/page/ids.mjs", {
  "core/joining.ts hostKeyMade": "chance made it for the start that was tapped, whose Host this phone is",
  "core/kept.ts languageIn": "the phone kept the language somebody last read in",
  "core/languages.ts languageIn": "each language there is to choose is read from our own list",
  "core/invitation.ts pageKeyIn": "the Invite link the page was opened with holds the key",
  "core/kept.ts pageKeyIn": "the phone kept the key of the session it was in",
  "core/kept.ts signInMarkIn": "the phone kept the mark of who signed in",
});
const TAKES_FROM_TEXT = new Set(["hostKeyMade", "languageIn", "pageKeyIn", "signInMarkIn"]);
const READ_IN = new Set(["core/front_desk.ts", "core/readable.ts"]);
const PICKS_BY_PLACE = new Set(["at", "charAt", "slice", "splice", "toSpliced", "with"]);

const isTakenElsewhere = (node, page) =>
  isIdentifier(node) &&
  TAKES_FROM_TEXT.has(node.text) &&
  READ_IN.has(page.sourceOf(node)) &&
  page.path !== page.sourceOf(node) &&
  !TAKEN_FROM_TEXT.lets(`${page.path} ${node.text}`);

const isReadElsewhere = (node, page) =>
  isIdentifier(node) &&
  !isInAType(node) &&
  !isImportSpecifier(node.parent) &&
  READERS.has(node.text) &&
  page.sourceOf(node) === "wire/read.ts" &&
  !(GENERATED.has(page.path) || READS_FROM_OUTSIDE.lets(namedAround(node, page)));

const isAnId = (type, page) => page.partsOf(type).some((part) => page.isNamed(part) && !page.isToShow(part));

const isAText = (type, page) => page.partsOf(type).some((part) => page.isToShow(part));

const isAnyValue = (type, page) =>
  page.partsOf(type).some((part) => (part.flags & (TypeFlags.String | TypeFlags.Number)) !== 0 && !page.isNamed(part));

const COLLECTIONS = /^(?:Readonly)?(?:Array|Map|Set)$|^Iterable$/;

const isACollection = (type) => COLLECTIONS.test(type.getSymbol()?.name ?? "");

export const isATuple = (type) => type.isTypeReference() && type.getSymbol() === undefined;

const isHeld = (given, wanted, page) =>
  (isACollection(given) && isACollection(wanted)) ||
  (isATuple(given) && isATuple(wanted)) ||
  (given.getSymbol() !== undefined &&
    given.getSymbol()?.id === wanted.getSymbol()?.id &&
    page.argumentsOf(wanted).length > 0);

const mayBeAnId = (type, page) => isAnId(type, page) || (page.isGeneric(type) && isAnyValue(page.boundOf(type), page));

const losesItsName = (given, wanted, page) =>
  (mayBeAnId(given, page) || (isAText(given, page) && !(page.isDrawable(wanted) || isAText(wanted, page)))) &&
  !page.isGeneric(wanted) &&
  isAnyValue(wanted, page);

export function loosens(given, wanted, page) {
  if (given === undefined || wanted === undefined || given.id === wanted.id) {
    return false;
  }
  return page.askedOnce(`loosens ${given.id} ${wanted.id}`, () => loosensInside(given, wanted, page));
}

const loosensInside = (given, wanted, page) =>
  losesItsName(given, wanted, page) ||
  page
    .partsOf(given)
    .some((from) =>
      page
        .partsOf(wanted)
        .some((to) => from.isObjectType() && !areOfOtherKinds(from, to, page) && loosensWithin(from, to, page)),
    );

function areOfOtherKinds(from, to, page) {
  const [one, other] = [from, to].map((each) => page.fieldOf(each, "kind"));
  const isSaid = [one, other].every((kind) => kind?.isStringLiteralType() === true);
  return isSaid && one.value !== other.value;
}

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
const WRITTEN_WITH = excepted("WRITTEN_WITH of lint/page/ids.mjs", {
  "core/conversation.ts voiceShown": "a Voice that nobody has named is called by its number",
  "session/session_parts.ts circleOf": "a motion finds the circle it grows from by the Turn drawn beside it",
});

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
const COUNTED = excepted("COUNTED of lint/page/ids.mjs", {
  "core/conversation.ts voiceShown":
    "Voices are numbered in the order they first speak, and wear the colours there are in turn",
});

const isCounted = (node, page) =>
  isBinaryExpression(node) &&
  SUMS.has(node.operatorToken.kind) &&
  [node.left, node.right].some((each) => isAnId(page.typeOf(each), page)) &&
  !COUNTED.lets(namedAround(node, page));

export const ids = [
  {
    id: "ids.read",
    says: "Only what comes from outside is read, so that an id is only ever one the Front desk or a session gave. Hand the id along from where it was read",
    finds: (node, page) => isTakenElsewhere(node, page) || isReadElsewhere(node, page),
  },
  {
    id: "ids.loosened",
    says: "This takes an id, a time as the wire writes it, an amount of money or a name somebody made as any text or number, so another could be handed in its place, or it could be cut, summed or compared there. Say which it is in the type. What is only drawn is ReactNode, and a time is first put in words by core/, as whenShown does",
    finds: (node, page) => isLoosened(node, page),
  },
  {
    id: "ids.in-text",
    says: "An id made part of a text can be taken for any other, and one text can stand for two of them. Compare each id by itself. If a person reads it, name the function in WRITTEN_WITH of lint/page/ids.mjs, with why",
    finds: (node, page) =>
      !page.isIn("wire/") && isSpelt(node, page) && !isDrawn(node, page) && !WRITTEN_WITH.lets(namedAround(node, page)),
  },
  {
    id: "ids.as-a-place",
    says: "An id says which one, not where it stands or how many there are. Find the one with this id, or keep them in a ReadonlyMap by id",
    finds: (node, page) => isAPlace(node, page) || isCounted(node, page),
  },
];
