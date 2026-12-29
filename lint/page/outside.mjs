import { SyntaxKind } from "typescript/unstable/ast";
import {
  isBinaryExpression,
  isFunctionDeclaration,
  isIdentifier,
  isPropertyAccessExpression,
  isPropertySignatureDeclaration,
  isSwitchStatement,
  isTypeAliasDeclaration,
} from "typescript/unstable/ast/is";
import { TypeFlags } from "typescript/unstable/sync";
import { around, isFunction, isInAType, isMember, memberOf, ofItsOwn } from "./reading.mjs";

const ASKED_OF_THE_BROWSER = {
  Document: ["addEventListener", "createElement", "documentElement", "head", "removeEventListener"],
  Navigator: ["clipboard", "languages", "mediaDevices", "share"],
  Window: ["addEventListener", "close", "history", "location", "open", "removeEventListener", "scrollBy", "scrollY"],
};
const LETS_GO_WHILE_IT_OPENS = {
  "world/phone_connections.ts": "the mic may be let go of while the phone still asks whether it may be used",
};
const KEEPS_ON_THE_PHONE = new Set(["caches", "cookieStore", "indexedDB", "localStorage", "sessionStorage"]);
const KEEPS_WHAT_CORE_SAYS = {
  "world/world.ts keep": "it writes down what core/ gives to be kept",
  "world/world.ts kept": "it reads that back as the page opens, for core/ to settle by",
};
const PICKS = new Set([
  ...[SyntaxKind.IfStatement, SyntaxKind.ConditionalExpression, SyntaxKind.SwitchStatement],
  ...[SyntaxKind.ForStatement, SyntaxKind.ForOfStatement, SyntaxKind.WhileStatement, SyntaxKind.TryStatement],
]);
const JOINS = new Set([SyntaxKind.AmpersandAmpersandToken, SyntaxKind.BarBarToken, SyntaxKind.QuestionQuestionToken]);
const PLAIN =
  TypeFlags.StringLike | TypeFlags.NumberLike | TypeFlags.BooleanLike | TypeFlags.Null | TypeFlags.Undefined;
const SOUND = "Float32Array";

const isOfAnEffect = (node, page) => {
  const asked = isSwitchStatement(node) && isMember(node.expression) ? node.expression : null;
  return (
    asked !== null &&
    memberOf(asked) === "kind" &&
    page.partsOf(page.typeOf(asked.expression)).some((part) => page.fieldIsIn(part, "kind", "core/effect.ts"))
  );
};

function picks(node, page) {
  const isAPick = PICKS.has(node.kind) || (isBinaryExpression(node) && JOINS.has(node.operatorToken.kind));
  if (!(isAPick && page.isIn("world/"))) {
    return false;
  }
  const does = around(node, isFunction);
  const settles = does === undefined ? undefined : [...ofItsOwn(does)].find((each) => isOfAnEffect(each, page));
  return settles !== undefined && settles !== node;
}

const isAskedForMore = (node, page) =>
  isPropertyAccessExpression(node) &&
  !isInAType(node) &&
  page.isIn("world/") &&
  page
    .partsOf(page.typeOf(node.expression))
    .flatMap((part) => (part.isIntersectionType() ? part.getTypes() : [part]))
    .some((part) => {
      const asked = ASKED_OF_THE_BROWSER[part.getSymbol()?.name];
      return asked !== undefined && !asked.includes(node.name.text);
    });

const isNamedOnly = ({ parent }, node) => isMember(parent) && parent.expression !== node;

const isKeptOnThePhone = (node, page) =>
  isIdentifier(node) &&
  page.isIn("world/") &&
  KEEPS_ON_THE_PHONE.has(node.text) &&
  page.isGlobal(node) &&
  !(isNamedOnly(node, node) || isInAType(node)) &&
  !Object.hasOwn(KEEPS_WHAT_CORE_SAYS, `${page.path} ${around(node, isFunctionDeclaration)?.name?.text}`);

const isASignalKept = (node, page) =>
  isMember(node) &&
  /^(?:aborted|reason|throwIfAborted)$/.test(memberOf(node) ?? "") &&
  page.partsOf(page.typeOf(node.expression)).some((part) => part.getSymbol()?.name === "AbortSignal") &&
  !Object.hasOwn(LETS_GO_WHILE_IT_OPENS, page.path);

function isAFact(type, page, seen = new Set()) {
  return page.partsOf(type).every((part) => {
    if ((part.flags & PLAIN) !== 0 || page.isNamed(part) || seen.has(part.id) || part.getSymbol()?.name === SOUND) {
      return true;
    }
    const known = new Set([...seen, part.id]);
    if (page.isAList(part)) {
      return page.argumentsOf(part).every((each) => isAFact(each, page, known));
    }
    return (
      (part.isIntersectionType() || (part.isObjectType() && page.isOurs(part))) &&
      page.answersOf(part).length === 0 &&
      page.fieldsOf(part).every(([, each]) => isAFact(each, page, known))
    );
  });
}

const carriesMore = (node, page) =>
  page.path === "core/happening.ts" &&
  (isPropertySignatureDeclaration(node) || (isTypeAliasDeclaration(node) && node.name.text === "Happening")) &&
  node.name.text !== undefined &&
  !isAFact(page.typeOf(node.name), page);

export const outside = [
  {
    id: "world.keeps",
    says: "What the phone keeps, core/ gives with a keep effect and reads back as the page opens, in core/kept.ts. Add this to Kept there",
    finds: (node, page) => isKeptOnThePhone(node, page),
  },
  {
    id: "world.chooses",
    says: "world/ carries out each effect just as core/ gave it. If it matters whether it should, tell core/ what the phone knows by a happening, and let core/ give another effect or none",
    finds: (node, page) => picks(node, page),
  },
  {
    id: "world.asks",
    says: "world/ hears of this only to act on it, and core/ never learns. Listen for the change, tell core/ by a happening, and let core/ settle what follows. If an effect can't be carried out without it, name it in ASKED_OF_THE_BROWSER of lint/page/outside.mjs",
    finds: (node, page) => isAskedForMore(node, page),
  },
  {
    id: "state.signal",
    says: "A signal asked whether it was given remembers what happened, where core/ can't see it. Keep that in core/. If a wait can be called off halfway, name the file in LETS_GO_WHILE_IT_OPENS of lint/page/outside.mjs, with why",
    finds: (node, page) => isASignalKept(node, page),
  },
  {
    id: "happenings.facts",
    says: "A happening is a plain fact, so that it could be written down and told again. Work out what this gives before it is told, and hand that in",
    finds: (node, page) => carriesMore(node, page),
  },
];
