import {
  isBindingElement,
  isCallExpression,
  isFunctionDeclaration,
  isIdentifier,
  isNewExpression,
  isPropertyAccessExpression,
} from "typescript/unstable/ast/is";
import { TypeFlags } from "typescript/unstable/sync";
import { excepted } from "./excepted.mjs";
import { isChanged, isInAType, namedAround } from "./reading.mjs";

const READS_INTO_A_TYPE = excepted("READS_INTO_A_TYPE of lint/page/outside.mjs", {
  "core/invitation.ts invitedBy": "the Invite link the page was opened with holds the Guests' key",
  "core/kept.ts readKept": "what the phone keeps is text that an older page may have written",
  "wire/read.ts read": "every answer and message becomes a record here, each field checked",
  "world/world.ts kept": "the phone's store is asked here, and core/kept.ts reads what it gives",
});
const HANDS_ON_TEXT = excepted("HANDS_ON_TEXT of lint/page/outside.mjs", {
  "core/invitation.ts linkWith": "it writes the Guests' key onto the page's own address, for people to share",
  "core/effect.ts connectionAddress": "it adds a path to the address that the Front desk gave for a session",
  "world/phone_connections.ts heardWith": "it takes sound from the mic's worklet, and nothing else",
  "world/phone_connections.ts phoneConnections": "what a session sends goes to core/ as it came, to be read there",
  "world/world.ts answerInTime": "what the Front desk answers goes to core/ as it came, to be read there",
  "world/world.ts carryingOut": "it takes the Guests' key out of the address on show, and leaves the path",
  "world/world.ts worldOf": "the address, the languages and the time zone go to core/, which reads them",
});
const PLAIN = TypeFlags.String | TypeFlags.Any | TypeFlags.Unknown;
const ADDRESSES = new Set(["URL", "URLSearchParams"]);

const isOfTheBrowser = (field) => /\/lib\.dom\b/.test(field?.declarations[0]?.path ?? "");

const isParsed = (node, page) =>
  isIdentifier(node) &&
  node.text === "JSON" &&
  page.isGlobal(node) &&
  !(isPropertyAccessExpression(node.parent) && node.parent.name.text === "stringify");

const isPlain = (type, flags, page) =>
  type !== undefined &&
  page.partsOf(type).some((part) => [part, ...page.argumentsOf(part)].some((each) => (each.flags & flags) !== 0));

function fieldRead(node, page) {
  if (isPropertyAccessExpression(node)) {
    return page.symbolOf(node.name);
  }
  const isBound = isIdentifier(node) && isBindingElement(node.parent) && node.parent.name === node;
  return isBound ? page.fieldIn(page.typeOf(node.parent.parent), (node.parent.propertyName ?? node).text) : undefined;
}

const isCalled = (node) => isCallExpression(node.parent) && node.parent.expression === node;

const isAFailures = (node, page) =>
  isPropertyAccessExpression(node) &&
  page.partsOf(page.typeOf(node.expression)).some((part) => part.getSymbol()?.name === "DOMException");

const isFromOutside = (node, page) => {
  if (isNewExpression(node)) {
    return ADDRESSES.has(node.expression.text);
  }
  if (isParsed(node, page)) {
    return true;
  }
  if (!isOfTheBrowser(fieldRead(node, page)) || isChanged(node) || isAFailures(node, page)) {
    return false;
  }
  const flags = page.isIn("core/", "world/", "wire/") ? PLAIN : TypeFlags.Any | TypeFlags.Unknown;
  return isPlain(page.typeOf(isCalled(node) ? node.parent : node), flags, page);
};

const isNamedReader = (node, page) =>
  READS_INTO_A_TYPE.lets(namedAround(node, page)) || HANDS_ON_TEXT.lets(namedAround(node, page));

const readsAsPlain = (node, page) =>
  isFunctionDeclaration(node) &&
  READS_INTO_A_TYPE.names(namedAround(node, page)) &&
  isPlain(page.answerOf(node), PLAIN, page);

export const outside = [
  {
    id: "outside.read",
    says: "This takes text from outside, which may hold anything. Read it where the rest is read, in the functions READS_INTO_A_TYPE of lint/page/outside.mjs names, and hand on what they give",
    finds: (node, page) => !isInAType(node) && isFromOutside(node, page) && !isNamedReader(node, page),
  },
  {
    id: "outside.unread",
    says: "This reads what comes from outside, and gives it on as any text. Check it against its type with wire/read.ts, and give that type",
    finds: (node, page) => readsAsPlain(node, page),
  },
];
