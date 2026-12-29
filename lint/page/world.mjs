import { SyntaxKind } from "typescript/unstable/ast";
import {
  isBinaryExpression,
  isBlock,
  isCallExpression,
  isCaseClause,
  isConditionalExpression,
  isFunctionDeclaration,
  isIdentifier,
  isIfStatement,
  isInterfaceDeclaration,
  isObjectLiteralExpression,
  isPrefixUnaryExpression,
  isPropertySignatureDeclaration,
  isReturnStatement,
  isSwitchStatement,
  isThrowStatement,
  isTypeAliasDeclaration,
  isWhileStatement,
} from "typescript/unstable/ast/is";
import { TypeFlags } from "typescript/unstable/sync";
import { excepted } from "./excepted.mjs";
import { around, bare, isInAType, isMember, memberOf } from "./reading.mjs";

const ONLY_THE_PHONE_KNOWS = excepted("ONLY_THE_PHONE_KNOWS of lint/page/world.mjs", {
  "world/google_button.ts": {
    names: ["wanted", "loading ??= googleLoaded(() => { loading = null; })"],
    why: "Google's script comes once, however many buttons are drawn, and a button may be gone before it has come",
  },
  "world/phone_connections.ts held[connection] === its":
    "sound and messages may still be on their way from a connection that was let go of",
  "world/phone_connections.ts held[connection]?.close": "core/ lets go of a mic that may have failed already",
  "world/phone_connections.ts held[connection]?.socket":
    "nothing can be sent before the connection is open, which throws",
  "world/phone_connections.ts its.socket?.addEventListener": "a mic is held before it has a connection to listen to",
  'world/phone_connections.ts typeof data === "string"': "the browser gives what a session sends no type",
  "world/phone_connections.ts failure instanceof MicNotAllowed":
    "the phone alone says why it opened no mic, and core/ is told which it was",
  "world/phone_connections.ts failure instanceof RecorderFailed":
    "core/ is told that the mic didn't open, and what isn't one of its known failures is a bug to throw as well",
  "world/phone_connections.ts data instanceof Float32Array": "the browser gives what a worklet sends no type",
  'world/phone_connections.ts !isStopped && (audio.state !== "running" || tracks.some(({ readyState }) => readyState === "ended"))':
    "a phone says in several ways, or twice, that it has stopped the mic, and core/ is told once",
  "world/phone_connections.ts signal.aborted":
    "the mic may be let go of while the phone still asks whether it may be used",
  "world/phone_connections.ts": {
    names: ["audio?.close", "socket?.close"],
    why: "the mic may be let go of before its sound or its connection was begun",
  },
  "world/phone_connections.ts mic.getAudioTracks()[0]?.getSettings": "a phone may say nothing at all of its mic",
  "world/phone_connections.ts micRate === undefined": "some phones don't say how fast their mic records",
  "world/visible_height.ts viewport === null": "an old browser doesn't say how much of the page it leaves in sight",
  'world/world.ts failure instanceof DOMException && failure.name === "AbortError"':
    "a person closed the phone's own share sheet",
  "world/world.ts failure instanceof TypeError":
    "a browser says only this way that nothing answered, and anything else is a bug",
  "world/world.ts tab?.close": "the browser may have opened no tab for Checkout",
  "world/world.ts tab ?? window": "Checkout opens here where the browser opened no tab for it",
});
const WAITS_FOR = excepted("WAITS_FOR of lint/page/world.mjs", {
  "world/phone_connections.ts ANSWERED_WITHIN_SECONDS":
    "a connection that nothing answers has to fail, for core/ to hear of it",
  "world/phone_connections.ts AUDIO_STARTS_WITHIN_SECONDS":
    "a phone can leave the page's sound unstarted, and never say so",
  "world/world.ts ANSWERED_WITHIN_SECONDS": "an ask that nothing answers has to fail, for core/ to hear of it",
  "world/world.ts effect.seconds": "core/ says how long, and is told once it is over",
});
const KEEPS_ON_THE_PHONE = new Set(["caches", "cookieStore", "indexedDB", "localStorage", "sessionStorage"]);
const KEEPS_WHAT_CORE_SAYS = excepted("KEEPS_WHAT_CORE_SAYS of lint/page/world.mjs", {
  "world/world.ts keep": "it writes down what core/ gives to be kept",
  "world/world.ts kept": "it reads that back as the page opens, for core/ to settle by",
});
const PLAIN =
  TypeFlags.StringLike | TypeFlags.NumberLike | TypeFlags.BooleanLike | TypeFlags.Null | TypeFlags.Undefined;
const THE_BROWSERS_FACTS = new Set(["ArrayBuffer", "Float32Array", "MediaTrackConstraints"]);

const JOINS = new Set([
  ...[SyntaxKind.AmpersandAmpersandToken, SyntaxKind.BarBarToken, SyntaxKind.QuestionQuestionToken],
  ...[SyntaxKind.AmpersandAmpersandEqualsToken, SyntaxKind.BarBarEqualsToken, SyntaxKind.QuestionQuestionEqualsToken],
]);
const WAITS = new Set(["after", "every", "setInterval", "setTimeout", "timeout"]);

const isJoined = (node) => isBinaryExpression(node) && JOINS.has(node.operatorToken.kind);

const onlyFails = ({ thenStatement, elseStatement }) =>
  elseStatement === undefined &&
  (isThrowStatement(thenStatement) || (isBlock(thenStatement) && isThrowStatement(thenStatement.statements[0])));

const isOfAnEffect = ({ expression }, page) =>
  isMember(expression) &&
  memberOf(expression) === "kind" &&
  page.partsOf(page.typeOf(expression.expression)).some((part) => page.fieldIsIn(part, "kind", "core/effect.ts"));

const isTestOf = (node, parent) =>
  isPrefixUnaryExpression(parent) ||
  isIfStatement(parent) ||
  (isConditionalExpression(parent) && parent.condition === node);

const isPartOfAnother = (node) =>
  bare(node.parent) === node.parent
    ? isJoined(node.parent) || isTestOf(node, node.parent)
    : isPartOfAnother(node.parent);

const isLeftToFail = (node) => (isIfStatement(node) ? onlyFails(node) : isThrowStatement(node.parent));

const PICKS_SOME = new Set(["every", "filter", "find", "findLast", "some"]);

const isAskedAlone = (node) =>
  isJoined(node) || (isCallExpression(node) && PICKS_SOME.has(memberOf(node.expression)))
    ? !isPartOfAnother(node)
    : isMember(node) && node.questionDotToken !== undefined;

function askedIn(node, page) {
  if (isIfStatement(node) || isConditionalExpression(node)) {
    return isLeftToFail(node) ? null : (node.condition ?? node.expression);
  }
  if (isSwitchStatement(node) || isWhileStatement(node)) {
    return isOfAnEffect(node, page) ? null : node.expression;
  }
  return isAskedAlone(node) ? node : null;
}

const plainly = (asked, page) => {
  const value = bare(asked);
  const isDenied = isPrefixUnaryExpression(value) && value.operator === SyntaxKind.ExclamationToken;
  return isDenied ? plainly(value.operand, page) : page.text(value).replaceAll(/\s+/g, " ");
};

function decides(node, page) {
  const asked = page.isIn("world/") && page.path !== "world/recorder_worklet.ts" ? askedIn(node, page) : null;
  return asked !== null && !ONLY_THE_PHONE_KNOWS.lets(`${page.path} ${plainly(asked, page)}`);
}

const keepsTime = (node, page) =>
  page.isIn("world/") &&
  page.path !== "world/clock.ts" &&
  isCallExpression(node) &&
  WAITS.has(memberOf(node.expression) ?? page.text(node.expression)) &&
  !WAITS_FOR.lets(`${page.path} ${page.text(node.arguments[0])}`);

const doesMore = (node, page) =>
  isCaseClause(node) &&
  isOfAnEffect(node.parent.parent, page) &&
  node.statements.filter((each) => !isReturnStatement(each)).length > 1;

const isHistorys = (node, page) =>
  isMember(node) && page.partsOf(page.typeOf(node.expression)).some((part) => part.getSymbol()?.name === "History");

const isKeptInHistory = (node, page) =>
  page.isIn("world/") &&
  (isCallExpression(node)
    ? isHistorys(node.expression, page) && page.text(node.arguments[0]) !== "null"
    : isHistorys(node, page) && memberOf(node) === "state");

const isKeptOnThePhone = (node, page) =>
  isIdentifier(node) &&
  page.isIn("world/") &&
  KEEPS_ON_THE_PHONE.has(node.text) &&
  page.isGlobal(node) &&
  !((isMember(node.parent) && node.parent.expression !== node) || isInAType(node)) &&
  !KEEPS_WHAT_CORE_SAYS.lets(`${page.path} ${around(node, isFunctionDeclaration)?.name?.text}`);

const isOfOurFields = (part, page) => page.fieldNames(part).every((name) => page.isOurField(part, name));

function isAFact(type, page, seen = new Set()) {
  return page.partsOf(type).every((part) => {
    if (
      (part.flags & PLAIN) !== 0 ||
      page.isNamed(part) ||
      seen.has(part.id) ||
      THE_BROWSERS_FACTS.has(part.getSymbol()?.name)
    ) {
      return true;
    }
    const known = new Set([...seen, part.id]);
    if (page.isAList(part)) {
      return page.argumentsOf(part).every((each) => isAFact(each, page, known));
    }
    return (
      (part.isIntersectionType() || (part.isObjectType() && isOfOurFields(part, page))) &&
      page.answersOf(part).length === 0 &&
      page.fieldsOf(part).every(([, each]) => isAFact(each, page, known))
    );
  });
}

const TELLS_OR_DOES = {
  Happening: "core/happening.ts",
  Effect: "core/effect.ts",
  AskEffect: "core/front_desk.ts",
  KeepEffect: "core/kept.ts",
};

const isToldOrDone = (node, page) =>
  (isPropertySignatureDeclaration(node) && /^core\/(?:happening|effect)\.ts$/.test(page.path)) ||
  ((isTypeAliasDeclaration(node) || isInterfaceDeclaration(node)) && TELLS_OR_DOES[node.name.text] === page.path);

const carriesMore = (node, page) =>
  isToldOrDone(node, page) && node.name.text !== undefined && !isAFact(page.typeOf(node.name), page);

const waitsForEver = (node, page) =>
  isIdentifier(node) &&
  node.text === "fetch" &&
  page.isGlobal(node) &&
  !isInAType(node) &&
  around(node, isFunctionDeclaration)?.name?.text !== "answerInTime";

const saysWhenToStop = ({ arguments: [, told] }) =>
  told !== undefined && isObjectLiteralExpression(told) && told.properties.at(-1)?.name?.text === "signal";

export const world = [
  {
    id: "world.called-off",
    says: "Nothing calls this off, so on a bad line a person waits for ever. Ask with answerInTime in world/world.ts, which gives up by the signal it hands to fetch last of all",
    finds: (node, page) =>
      waitsForEver(node, page) ||
      (isCallExpression(node) && page.text(node.expression) === "fetch" && !saysWhenToStop(node)),
  },
  {
    id: "world.keeps",
    says: "What the phone keeps, core/ gives with a keep effect and reads back as the page opens, in core/kept.ts. Add this to Kept there",
    finds: (node, page) => isKeptOnThePhone(node, page) || isKeptInHistory(node, page),
  },
  {
    id: "world.chooses",
    says: "world/ decides nothing. It does the one thing each effect says, or tells core/ what happened. Tell core/ what the phone knows by a happening, and let core/ give another effect or none. If only the phone can know this, and core/ could do nothing with it, name it in ONLY_THE_PHONE_KNOWS of lint/page/world.mjs, with why",
    finds: (node, page) => decides(node, page) || doesMore(node, page),
  },
  {
    id: "world.waits",
    says: "Only core/ says when something is due. Give a later effect there, whose happening settles what follows. If it is how long to wait for an answer, name it in WAITS_FOR of lint/page/world.mjs, with why",
    finds: (node, page) => keepsTime(node, page),
  },
  {
    id: "happenings.facts",
    says: "A happening is a plain fact, and an effect a plain order, so that either could be written down and given again. Work out what this gives before, and hand that in. What comes after an effect is a happening",
    finds: (node, page) => carriesMore(node, page),
  },
];
