import {
  isCallExpression,
  isIdentifier,
  isObjectLiteralExpression,
  isPropertyAssignment,
  isPropertySignatureDeclaration,
  isSpreadAssignment,
  isVariableDeclaration,
} from "typescript/unstable/ast/is";
import { TypeFlags } from "typescript/unstable/sync";
import { excepted } from "./excepted.mjs";
import { bare, SRC, wordsIn } from "./reading.mjs";

const KEPT_AS_IT_IS = excepted("KEPT_AS_IT_IS of lint/page/fields.mjs", {
  "core/place.ts speaks": "the language a person reads. None is chosen at first, and types let none be put back",
  "core/place.ts here": "how many people the session last said are here, or null until it says",
  "core/place.ts credits": "what the session last said of the Host's Credits, or null until it says",
  "core/pace.ts since": "the moment a start began. What it means is worked out against the time now",
  "core/pace.ts expectedSeconds":
    "how long the Front desk expects a start to take. It is measured, and nothing is settled by it",
  "core/row_open.ts of": "which row is open. The types let it be only what a tap opens, as the tap itself names it",
  "core/said.ts bubbles": "every Bubble as the session last told it, in order",
  "core/said.ts saidBy": "which Voice the session says spoke each Bubble",
  "core/said.ts names": "what each Voice is called, as the session says",
  "core/said.ts notes": "what the session told between Bubbles, each once, for good",
  "core/said.ts justCorrected": "which correction moved a Bubble last, so that a timer clears its own alone",
  "core/said.ts originalsShown": "each Bubble shows its words as heard or not on its own, and any tap may turn either",
});

export function standsOf(node, page) {
  const callee = isCallExpression(node) && page.isIn("core/") ? bare(node.expression) : undefined;
  const isIt = callee !== undefined && isIdentifier(callee) && page.symbolOf(callee)?.name === "machine";
  return isIt && page.path !== "core/machine.ts" ? node.typeArguments : undefined;
}

const plainFieldsOf = (type, page) =>
  page.fieldsOf(type).filter(([{ name }]) => name !== "kind" && !name.startsWith("__@"));

const isGivenLater = ({ flags }) => (flags & TypeFlags.TypeParameter) !== 0;

const isFromTheWire = (part, page) =>
  page.isNamed(part) || page.fieldIn(part, "kind")?.declarations[0]?.path.includes(`${SRC}wire/`) === true;

const isARecordOfOurs = (part, page) =>
  part.isObjectType() && !page.isAList(part) && page.isDeclaredIn(part, "core/") && page.answersOf(part).length === 0;

const hidden = (page) => page.noted("fields that hide a state", () => new Map());
const heldAt = (page) => page.noted("where each thing is held", () => new Map());

const stood = (page) => page.noted("fields of states", () => new Set());
const walked = (page) => page.noted("states walked through", () => new Set());
const toldKinds = (page) => page.noted("kinds told", () => new Map());

const placeOf = (path, pos) => `${path.slice(path.lastIndexOf(SRC) + SRC.length)}:${pos}`;

function whyNot(held, named, { isWrapped, holds, page }) {
  const parts = page.partsOf(held);
  const isAYesOrNo = parts.some(({ flags }) => (flags & TypeFlags.BooleanLike) !== 0);
  const mayBeHeld = parts.every((each) => mayStand(each, page, isWrapped));
  if (isAYesOrNo || !(mayBeHeld || KEPT_AS_IT_IS.lets(named))) {
    return isAYesOrNo || wordsIn(held, page).length > 0 ? A_STATE_OF_ITS_OWN : HOLDS_TOO_MUCH;
  }
  return leavesTheMicOn(held, holds, page) ? LEAVES_THE_MIC_ON : null;
}

function walk(type, page, { isWrapped, does }) {
  for (const part of page.partsOf(type).filter(({ id }) => !walked(page).has(id))) {
    walked(page).add(part.id);
    const holds = doneBy({ part, does: does ?? doesOf(part, page) }, "holds", page);
    for (const [field, held] of plainFieldsOf(part, page)) {
      const [declared] = field.declarations;
      const place = placeOf(declared.path, declared.resolve().pos);
      const named = `${place.split(":")[0]} ${field.name}`;
      stood(page).add(place);
      noteWhereHeld(held, named, page);
      const why = whyNot(held, named, { isWrapped, holds, page });
      if (why !== null) {
        hidden(page).set(place, why);
      }
    }
  }
}

export const doneAt = (here, what, page) => wordsIn(page.fieldOf(here, what), page);

function doesOf(part, page) {
  const own = page.fieldsOf(part).find(([{ name }]) => name.startsWith("__@OF"))?.[1];
  return own === undefined ? undefined : page.fieldOf(own, "does");
}

function doneBy({ part, does }, what, page) {
  const here = does === undefined ? undefined : page.fieldOf(does, page.fieldOf(part, "kind")?.value ?? "");
  return here === undefined ? [] : doneAt(here, what, page);
}

const leavesTheMicOn = (held, holds, page) =>
  page.partsOf(held).some((part) => doneBy({ part, does: doesOf(part, page) }, "holds", page).includes("audio")) &&
  !holds.includes("text");

function noteWhereHeld(held, place, page) {
  for (const part of page.partsOf(held)) {
    const isARecord = isFromTheWire(part, page) && !page.isNamed(part);
    for (const what of [...(isARecord ? [part.id] : []), ...doneBy({ part, does: doesOf(part, page) }, "asks", page)]) {
      heldAt(page).set(what, new Map([...(heldAt(page).get(what) ?? []), [place, part]]));
    }
  }
}

function otherPlaceOf(node, page) {
  const place = `${page.path} ${page.text(node.name)}`;
  const shared = [...heldAt(page).values()].find((places) => places.size > 1 && places.has(place));
  return [...(shared?.keys() ?? [])].find((each) => each !== place);
}

export const isOfAState = (field, page) => stood(page).has(`${page.path}:${field.pos}`);

function mayStand(part, page, isWrapped) {
  if (isGivenLater(part) || isFromTheWire(part, page)) {
    return true;
  }
  if (page.isState(part)) {
    walk(part, page, { isWrapped: false });
    return !isWrapped;
  }
  if (!isARecordOfOurs(part, page)) {
    return false;
  }
  walk(part, page, { isWrapped: true });
  return true;
}

function holdsAPartTwice(node, page) {
  const stands = standsOf(node, page);
  if (stands === undefined) {
    return false;
  }
  return page.partsOf(page.typeOf(stands[0])).some((state) => {
    const parts = plainFieldsOf(state, page)
      .flatMap(([, held]) => page.partsOf(held))
      .filter((part) => page.isState(part) || page.isNamed(part))
      .map(({ id }) => id);
    return new Set(parts).size < parts.length;
  });
}

const HOLDS_TOO_MUCH =
  "A state holds an id, a whole record from wire/ or a machine's own part, and nothing else, as anything else is a state that no table governs. What can be worked out, as a count or who is signed in, is worked out by a function whose name says Shown, and what was so before is not kept. What a tap or a message settles is a machine of its own in core/, as core/copying.ts is. What is only told or measured, name in KEPT_AS_IT_IS of lint/page/fields.mjs, with what it is and why it is no state";
const A_STATE_OF_ITS_OWN =
  "A yes or no, or a word from a few, is a state, and here no table says how it may change. Make it a machine of its own in core/, as core/copying.ts is, or another kind of this state, and never name it in KEPT_AS_IT_IS";
const LEAVES_THE_MIC_ON =
  "The mic would stay on in this state, which holds no connection to the session it records for. Give the field RecorderOff of core/recorder.ts, so that whatever leads here switches the mic off with recorderOnceLost";

function noteWhatIsTold(node, page) {
  const isAnswers = isPropertyAssignment(node.parent) && page.text(node.parent.name).includes("answers");
  const isToPhone = isVariableDeclaration(node.parent) && page.text(node.parent.name) === "toPhone";
  if (page.isIn("wire/") && isCallExpression(node) && (isAnswers || isToPhone)) {
    for (const kind of wordsIn(page.fieldOf(page.typeOf(node.typeArguments[0]), "kind"), page)) {
      toldKinds(page).set(kind, fieldsTold(node, kind, page));
    }
  }
}

const fieldsTold = (node, kind, page) =>
  page
    .partsOf(page.typeOf(node.typeArguments[0]))
    .filter((part) => wordsIn(page.fieldOf(part, "kind"), page).includes(kind))
    .flatMap((part) => page.fieldNames(part));

const kindsOf = (type, page) =>
  page.partsOf(type).flatMap((part) => (page.isDeclaredIn(part, "wire/") ? doneAt(part, "kind", page) : []));

function writesATold(literal, page) {
  const written = literal.properties.flatMap((each) => (each.name === undefined ? [] : [page.text(each.name)]));
  const copied = literal.properties.filter(isSpreadAssignment);
  const changes = copied
    .flatMap((each) => kindsOf(page.typeOf(each.expression), page))
    .some((from) => written.some((name) => name !== "kind" && toldKinds(page).get(from)?.includes(name)));
  const kind = literal.properties.find((each) => isPropertyAssignment(each) && page.text(each.name) === "kind");
  const told = toldKinds(page).get(kind === undefined ? "" : bare(kind.initializer).text) ?? [];
  return changes || (told.length > 1 && told.every((name) => written.includes(name)));
}

const isMadeUp = (node, page) =>
  page.isIn("core/") &&
  isObjectLiteralExpression(node) &&
  (kindsOf(page.meantBy(node), page).some((kind) => toldKinds(page).has(kind)) || writesATold(node, page));

export const fields = [
  {
    id: "machines.field",
    says: (node, page) => hidden(page).get(`${page.path}:${node.pos}`),
    notes: (node, page) => {
      noteWhatIsTold(node, page);
      const stands = standsOf(node, page);
      if (stands !== undefined) {
        walk(page.typeOf(stands[0]), page, { isWrapped: false, does: stands[3] && page.typeOf(stands[3]) });
      }
    },
    finds: (node, page) => isPropertySignatureDeclaration(node) && hidden(page).has(`${page.path}:${node.pos}`),
  },
  {
    id: "machines.twice",
    says: "This state holds two parts of one kind, or two of one kind of id, so one of them could keep what the other was, and put it back past every table. Keep the one fact that is needed. If they are two things, give each a kind of its own, as core/row_ask.ts does for each ask",
    finds: (node, page) => holdsAPartTwice(node, page),
  },
  {
    id: "machines.held-twice",
    says: (node, page) =>
      `${otherPlaceOf(node, page)} holds this too, and as one of the two changes they part, or one tap is asked twice. Keep it in one of them, and read it from there where the other is needed`,
    finds: (node, page) => isPropertySignatureDeclaration(node) && otherPlaceOf(node, page) !== undefined,
  },
  {
    id: "machines.made-up",
    says: "This writes what only the Front desk or the session tells, so the page would believe itself. Keep the record as it came. What a tap settles is a state of its own: make it a machine in core/",
    finds: (node, page) => isMadeUp(node, page),
  },
];
