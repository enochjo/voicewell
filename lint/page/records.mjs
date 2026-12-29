import { SyntaxKind } from "typescript/unstable/ast";
import {
  isFunctionDeclaration,
  isInterfaceDeclaration,
  isPropertySignatureDeclaration,
  isTypeAliasDeclaration,
  isTypeLiteralNode,
  isTypeReferenceNode,
  isVariableDeclaration,
} from "typescript/unstable/ast/is";
import { TypeFlags } from "typescript/unstable/sync";
import { isAtTheTop, isFunction } from "./reading.mjs";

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
    fields: ["speaks", "invited"],
    why: "people choose a language, answer the Invite and copy its link in any order",
  },
  "core/place.ts InSession": {
    fields: ["speaks", "invited", "membership", "creditsLow"],
    why: "becoming a Member, copying the link, changing language and running low come in any order",
  },
  "core/place.ts OnTheWay": {
    fields: ["pace"],
    why: "a session can be on its way for the first time or again, at a pace known or not",
  },
  "core/place.ts Joining": {
    fields: ["speaks", "invited", "pace"],
    why: "a session joined again after a lost connection keeps whatever of these there was",
  },
  "core/place.ts StartingUp": {
    fields: ["speaks", "invited", "pace", "stage", "silent"],
    why: "the Front desk may be slow at any stage, first start or not, whatever the person is doing",
  },
  "core/conversation.ts BubbleShown": {
    fields: ["voice", "original"],
    why: "words may be shown in translation, or not, whoever is thought to have said them",
  },
  "core/conversation.ts NamingShown": {
    fields: ["name", "remember"],
    why: "a Voice may have a name already, and be remembered from now on or not",
  },
  "core/conversation.ts VoiceShown": {
    fields: ["named", "corrected"],
    why: "a Bubble can go to another Voice whether or not anyone has named it",
  },
  "core/joining.ts InvitedShown": {
    fields: ["choosing", "ready"],
    why: "a language can be chosen again once one has been",
  },
  "core/membership.ts MembershipShown": {
    fields: ["note", "button"],
    why: "a note says how the last ask went, whether or not there is anything left to tap",
  },
  "core/menu.ts MenuShown": {
    fields: ["out", "open"],
    why: "a row stays open while the Menu is in",
  },
  "core/place.ts MenuPart": {
    fields: ["out", "row"],
    why: "a row stays open while the Menu is in",
  },
  "core/session.ts SessionShown": {
    fields: ["naming", "menuOut", "conversation", "underWay"],
    why: "the Menu or a card may lie over a session that has said nothing yet, goes on or has ended",
  },
  "core/session.ts UnderWayShown": {
    fields: ["waits", "problems"],
    why: "Credits can run low while the Start-up still waits for whoever joined",
  },
  "core/sign_in.ts Account": {
    fields: ["group", "chosenVoice", "refundable", "refunded"],
    why: "choosing a Group, choosing a voice and buying have nothing to do with one another",
  },
  "core/sign_in.ts SigningIn": {
    fields: ["mark", "group", "silent", "chosenVoice", "refundable", "refunded"],
    why: "a phone that kept no mark can still know its last Group, and the Front desk may be slow for any",
  },
  "core/sign_in.ts AccountTold": {
    fields: ["group", "refundable", "refunded"],
    why: "choosing a Group and buying have nothing to do with one another",
  },
  "core/joining.ts OpenedWith": {
    fields: ["speaks", "key"],
    why: "a phone can know its language whether or not it was in a session",
  },
  "core/start.ts PanelsShown": {
    fields: ["groups", "new_group", "members", "languages", "account"],
    why: "each panel is drawn by its own part, and whichIsOpen makes this from the one that is open",
  },
  "core/start.ts OpenShown": {
    fields: ["panel", "row", "member"],
    why: "each row stays open in its panel while the panel is shut",
  },
  "core/start.ts StartShown": {
    fields: ["group", "problem"],
    why: "something can be in the way of a start whether or not the Group is known",
  },
  "core/start.ts groupsShown": {
    fields: ["chosen", "making"],
    why: "another Group can be made while one is chosen",
  },
  "core/start_up.ts FillingShown": {
    fields: ["cancellable", "micAsks"],
    why: "only the Host may cancel, and whoever waits is asked for the mic but once",
  },
  "look/hooks/sent.ts Stands": {
    fields: ["part", "cuts"],
    why: "an element is null until it is drawn, and only some cut off what sticks out",
  },
  "session/hooks/words.ts DrawnWith": {
    fields: ["unfinished", "translated"],
    why: "words can be on their way still, whether or not they are in translation",
  },
  "parts/hooks/uncovered.ts Folding": {
    fields: ["open", "foldedAway"],
    why: "whoever draws what is under a row may ask to hear that it has folded, open or not",
  },
  "parts/under.tsx Under": {
    fields: ["open", "foldedAway"],
    why: "whoever draws what is under a row may ask to hear that it has folded, open or not",
  },
  "session/conversation.tsx Said": {
    fields: ["opensRun", "justSaid"],
    why: "words come in as others stop talking, or go on",
  },
  "session/hooks/following.ts useFollowing": {
    fields: ["conversing", "held"],
    why: "something can lie over the page before or after anyone has spoken",
  },
  "session/hooks/pull.ts Pulled": {
    fields: ["able", "out"],
    why: "the Menu can't be pulled while a Voice is named over it, in or out",
  },
  "session/hooks/words.ts Says": {
    fields: ["unfinished", "turnsOver", "moves"],
    why: "words can be half said, take the place of those heard, and come before anyone looks, in any mix",
  },
  "session/hooks/words.ts useWords": {
    fields: ["unfinished", "moves", "translated"],
    why: "words can be half said, take the place of those heard, and come before anyone looks, in any mix",
  },
  "session/menu.tsx MenuTab": {
    fields: ["out", "micOn", "pointsBack"],
    why: "the mic is on or off wherever the Menu stands, and the arrow turns as a finger passes halfway",
  },
  "session/naming_card.tsx NamingCard": {
    fields: ["open", "name", "remember"],
    why: "the card fades out with what stood on it",
  },
  "session/pull.ts Press": {
    fields: ["onTab", "pulledTo"],
    why: "a finger on the tab, or beside it, may not have pulled yet",
  },
  "session/start_up.tsx WhileFilling": {
    fields: ["filling", "over"],
    why: "what was said while the session started fades out once it has",
  },
  "session/words.tsx Words": {
    fields: ["original", "justSaid"],
    why: "words just said may be in translation or not",
  },
  "session/words.tsx ShowsOriginal": {
    fields: ["shown", "comes"],
    why: "the words as heard can be shown of a Bubble that came long ago or just now",
  },
  "start/start.tsx NewGroup": {
    fields: ["open", "making"],
    why: "a Group goes on being made while its panel is shut",
  },
};

const isAFlag = ({ flags }) => (flags & (TypeFlags.Boolean | TypeFlags.BooleanLiteral)) !== 0;

const isMissing = ({ flags }) => (flags & (TypeFlags.Null | TypeFlags.Undefined)) !== 0;

const isReacts = (part) => part.getSymbol()?.declarations[0]?.path.includes("/@types/react/") === true;

const isEither = (type, page) => {
  const parts = page.partsOf(type);
  return !parts.some(isReacts) && (parts.some(isMissing) || parts.every(isAFlag));
};

const isGivenUnnamed = (node) => isFunction(node) && node.type === undefined && isAtTheTop(node);

const isARecord = (node) =>
  isInterfaceDeclaration(node) ||
  isTypeLiteralNode(node) ||
  node.kind === SyntaxKind.IntersectionType ||
  node.kind === SyntaxKind.TupleType ||
  node.kind === SyntaxKind.MappedType ||
  isGivenUnnamed(node) ||
  (isTypeReferenceNode(node) && node.typeName.text === "Record");

const NAMES = [
  isPropertySignatureDeclaration,
  isInterfaceDeclaration,
  isTypeAliasDeclaration,
  isFunctionDeclaration,
  isVariableDeclaration,
];

function nameOf(record) {
  const names = [];
  for (let at = record; at !== undefined; at = at.parent) {
    if (NAMES.some((isNamed) => isNamed(at)) && at.name?.text !== undefined) {
      names.unshift(at.name.text);
    }
  }
  return names.join(".");
}

const inOrder = (nodes, page) => [
  nodes.filter((each) => isEither(page.typeOf(each.type ?? each), page)).map((_, at) => `${at}`),
];

const isWrittenHere = (type) =>
  type.getSymbol()?.declarations.some(({ kind }) => kind === SyntaxKind.ObjectLiteralExpression);

function eithersOf(record, page) {
  if (record.kind === SyntaxKind.TupleType) {
    return inOrder(record.elements, page);
  }
  return isFunction(record)
    ? eithersOfType(page.answerOf(record), page, isWrittenHere)
    : eithersOfType(page.typeOf(record), page, () => true);
}

const eithersOfType = (type, page, isMeant) =>
  page
    .partsOf(type)
    .filter((part) => (part.isObjectType() || part.isIntersectionType()) && isMeant(part))
    .map((part) =>
      page
        .fieldsOf(part)
        .filter(([, held]) => held !== undefined && isEither(held, page))
        .map(([{ name }]) => name),
    );

function mayContradict(record, page) {
  if (!isARecord(record) || page.isIn("wire/")) {
    return false;
  }
  const known = APART[`${page.path} ${nameOf(record)}`]?.fields ?? [];
  return eithersOf(record, page).some((names) => names.length > 1 && names.some((each) => !known.includes(each)));
}

export const records = [
  {
    id: "records.apart",
    says: "Two of these fields or more may each be missing, or yes or no, and some of the ways of being so never happen. Name those that do, as one field whose kind says which. If any may go with any, name them in APART of lint/page/records.mjs, with why",
    finds: (node, page) => mayContradict(node, page),
  },
];
