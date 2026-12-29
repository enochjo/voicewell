import {
  isCallExpression,
  isIdentifier,
  isObjectLiteralExpression,
  isPropertyAssignment,
  isPropertySignatureDeclaration,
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

const hidden = (page) => page.noted("fields that hide a state", () => new Set());

const stood = (page) => page.noted("fields of states", () => new Set());
const walked = (page) => page.noted("states walked through", () => new Set());
const toldKinds = (page) => page.noted("kinds told", () => new Set());

const placeOf = (path, pos) => `${path.slice(path.lastIndexOf(SRC) + SRC.length)}:${pos}`;

function walk(type, page, isWrapped) {
  for (const part of page.partsOf(type).filter(({ id }) => !walked(page).has(id))) {
    walked(page).add(part.id);
    for (const [field, held] of plainFieldsOf(part, page)) {
      const [declared] = field.declarations;
      const place = placeOf(declared.path, declared.resolve().pos);
      const [file] = place.split(":");
      stood(page).add(place);
      const isAlwaysOne = page.partsOf(held).length === 1 && held.isStringLiteralType();
      const mayBeHeld = isAlwaysOne || page.partsOf(held).every((each) => mayStand(each, page, isWrapped));
      if (!(mayBeHeld || KEPT_AS_IT_IS.lets(`${file} ${field.name}`))) {
        hidden(page).add(place);
      }
    }
  }
}

export const isOfAState = (field, page) => stood(page).has(`${page.path}:${field.pos}`);

function mayStand(part, page, isWrapped) {
  if (isGivenLater(part) || isFromTheWire(part, page)) {
    return true;
  }
  if (page.isState(part)) {
    walk(part, page, false);
    return !isWrapped;
  }
  if (!isARecordOfOurs(part, page)) {
    return false;
  }
  walk(part, page, true);
  return true;
}

function holdsAPartTwice(node, page) {
  const stands = standsOf(node, page);
  if (stands === undefined) {
    return false;
  }
  return page.partsOf(page.typeOf(stands[0])).some((state) => {
    const parts = plainFieldsOf(state, page)
      .filter(([, held]) => page.isState(held))
      .map(([, held]) => held.id);
    return new Set(parts).size < parts.length;
  });
}

function noteWhatIsTold(node, page) {
  const isAnswers = isPropertyAssignment(node.parent) && page.text(node.parent.name).includes("answers");
  const isToPhone = isVariableDeclaration(node.parent) && page.text(node.parent.name) === "toPhone";
  if (page.isIn("wire/") && isCallExpression(node) && (isAnswers || isToPhone)) {
    for (const kind of wordsIn(page.fieldOf(page.typeOf(node.typeArguments[0]), "kind"), page)) {
      toldKinds(page).add(kind);
    }
  }
}

const isMadeUp = (node, page) =>
  page.isIn("core/") &&
  isObjectLiteralExpression(node) &&
  page
    .partsOf(page.meantBy(node))
    .some(
      (part) =>
        page.isDeclaredIn(part, "wire/") &&
        wordsIn(page.fieldOf(part, "kind"), page).some((kind) => toldKinds(page).has(kind)),
    );

export const fields = [
  {
    id: "machines.field",
    says: "A state holds an id, a whole record from wire/ or a machine's own part, and nothing else, as anything else is a state that no table governs. What can be worked out, as a count or who is signed in, is worked out by a function whose name says Shown, and what was so before is not kept. What a tap or a message settles is a machine of its own in core/, as core/copying.ts is. What is only told or measured, name in KEPT_AS_IT_IS of lint/page/fields.mjs, with what it is and why it is no state",
    notes: (node, page) => {
      noteWhatIsTold(node, page);
      const stands = standsOf(node, page);
      if (stands !== undefined) {
        walk(page.typeOf(stands[0]), page, false);
      }
    },
    finds: (node, page) => isPropertySignatureDeclaration(node) && hidden(page).has(`${page.path}:${node.pos}`),
  },
  {
    id: "machines.twice",
    says: "This state holds two parts of one kind, so one of them could keep what the other was, and put it back past every table. Keep the one fact that is needed. If they are two things, give each a kind of its own, as core/row_ask.ts does for each ask",
    finds: (node, page) => holdsAPartTwice(node, page),
  },
  {
    id: "machines.made-up",
    says: "This writes what only the Front desk or the session tells, so the page would believe itself. Keep the record as it came. What a tap settles is a state of its own: make it a machine in core/",
    finds: (node, page) => isMadeUp(node, page),
  },
];
