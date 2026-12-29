import { SyntaxKind } from "typescript/unstable/ast";
import {
  isBinaryExpression,
  isBindingElement,
  isBlock,
  isCallExpression,
  isCaseClause,
  isConditionalExpression,
  isFunctionDeclaration,
  isIdentifier,
  isIfStatement,
  isImportSpecifier,
  isInterfaceDeclaration,
  isObjectLiteralExpression,
  isPrefixUnaryExpression,
  isPropertySignatureDeclaration,
  isReturnStatement,
  isSwitchStatement,
  isThrowStatement,
  isTypeAliasDeclaration,
  isVariableDeclaration,
  isWhileStatement,
} from "typescript/unstable/ast/is";
import { TypeFlags } from "typescript/unstable/sync";
import { excepted } from "./excepted.mjs";
import { around, bare, doerAround, isFunction, isInAType, isMember, memberOf, namesOf } from "./reading.mjs";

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
  "world/recorder_worklet.ts this.filled === this.heard.length":
    "sound goes on in stretches of one length, as the session expects them",
  "world/recorder_worklet.ts inputs[0]?.[0] ?? []":
    "a browser hands a worklet no sound at all before the mic has begun",
  "world/recorder_worklet.ts inputs[0]?.[0]": "a browser hands a worklet no sound at all before the mic has begun",
  "world/visible_height.ts viewport === null": "an old browser doesn't say how much of the page it leaves in sight",
  'world/world.ts failure instanceof DOMException && failure.name === "AbortError"':
    "a person closed the phone's own share sheet",
  "world/world.ts failure instanceof TypeError":
    "a browser says only this way that nothing answered, and anything else is a bug",
  "world/world.ts tab?.close": "the browser may have opened no tab for Checkout",
  "world/world.ts tab ?? window": "Checkout opens here where the browser opened no tab for it",
});
const WAITS_FOR = excepted("WAITS_FOR of lint/page/world.mjs", {
  "world/phone_connections.ts": {
    names: ["connect ANSWERED_WITHIN_SECONDS", "openRecorder ANSWERED_WITHIN_SECONDS"],
    why: "a connection that nothing answers has to fail, for core/ to hear of it",
  },
  "world/phone_connections.ts openRecorder AUDIO_STARTS_WITHIN_SECONDS":
    "a phone can leave the page's sound unstarted, and never say so",
  "world/world.ts answerInTime ANSWERED_WITHIN_SECONDS":
    "an ask that nothing answers has to fail, for core/ to hear of it",
  "world/world.ts eachDueOnce seconds": "core/ says how long, and is told once it is over",
  "world/clock.ts": { names: ["after", "every", "frames", "drawn"], why: "the page's one clock asks the browser here" },
});
const HAPPENINGS = "core/happening.ts";
const CLOCK = "world/clock.ts";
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
const WAITS = new Set(["queueMicrotask", "requestAnimationFrame", "setInterval", "setTimeout", "timeout"]);
const ONLY_ASKS_THE_TIME = new Set(["now", "momentWritten"]);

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
  const asked = page.isIn("world/") ? askedIn(node, page) : null;
  return asked !== null && !ONLY_THE_PHONE_KNOWS.lets(`${page.path} ${plainly(asked, page)}`);
}

const isTheClocks = (callee, page) => {
  const declared = page.declarationOf(isMember(callee) ? callee.name : callee);
  const isTakenOut = declared !== undefined && isBindingElement(declared);
  const from = isTakenOut ? bare(around(declared, isVariableDeclaration)?.initializer ?? declared) : callee.name;
  return page.path !== CLOCK && from !== undefined && isIdentifier(from) && page.sourceOf(from) === CLOCK;
};

function keepsTime(node, page) {
  if (!(page.isIn("world/") && isCallExpression(node))) {
    return false;
  }
  const name = memberOf(node.expression) ?? page.text(node.expression);
  const isOurs = isTheClocks(node.expression, page);
  if (isOurs ? ONLY_ASKS_THE_TIME.has(name) : !WAITS.has(name)) {
    return false;
  }
  const doer = doerAround(node, page);
  return !WAITS_FOR.lets(isOurs ? `${doer} ${page.text(node.arguments[0])}` : doer);
}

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
  !isInAType(node) &&
  !KEEPS_WHAT_CORE_SAYS.lets(`${page.path} ${around(node, isFunctionDeclaration)?.name?.text}`);

const PASSES_OFF = excepted("PASSES_OFF of lint/page/world.mjs", {
  "world/world.ts": {
    names: ["kept", "keep"],
    why: "a browser may refuse to keep anything on the phone, and the page works on without it",
  },
  "world/world.ts copy": "a phone may refuse to copy, and core/ is told that it did",
  "world/world.ts share": "a phone may refuse to share, and core/ is told that it did",
  "world/world.ts askFrontDesk": "an ask may be called off, and core/ is told that nothing answered",
  "world/phone_connections.ts record": "a phone may give no mic, and core/ is told that it didn't open",
  "world/phone_connections.ts openRecorder": "sound that the phone has closed already can't be closed again",
});

const passesOff = (node, page) =>
  isIdentifier(node) &&
  page.isIn("world/") &&
  page.symbolOf(node)?.name === "unlessRefused" &&
  !(isImportSpecifier(node.parent) || isFunctionDeclaration(node.parent) || PASSES_OFF.lets(doerAround(node, page)));

const RUNS_AT_ONCE = new Set(["every", "filter", "find", "flatMap", "forEach", "map", "reduce", "some"]);

const isHandedOn = (node) => isCallExpression(node.parent) && node.parent.arguments.includes(node);

function isLaterHere(node, page, seen) {
  if (isHandedOn(node)) {
    const { expression } = node.parent;
    const isAtOnce = RUNS_AT_ONCE.has(memberOf(expression)) || page.sourceOf(expression)?.startsWith("core/") === true;
    return !isAtOnce || isRunLater(node.parent, page, seen);
  }
  return !isCalled(node) || isRunLater(node, page, seen);
}

function isRunLater(node, page, seen = new Set()) {
  const fn = around(node, isFunction);
  if (fn === undefined || seen.has(fn)) {
    return false;
  }
  const known = new Set([...seen, fn]);
  if (isHandedOn(fn)) {
    return isLaterHere(fn, page, known);
  }
  const named = isVariableDeclaration(fn.parent) ? fn.parent.name : fn.name;
  return (
    named !== undefined && isIdentifier(named) && namesOf(named, page).every((each) => isLaterHere(each, page, known))
  );
}

const isCalled = (node) => isCallExpression(node.parent) && node.parent.expression === node;

const isAHappening = (type, page) => page.partsOf(type).some((part) => page.fieldIsIn(part, "kind", HAPPENINGS));

const tellsAtOnce = (node, page) =>
  page.isIn("world/") &&
  isCallExpression(node) &&
  isIdentifier(node.expression) &&
  page.givenTo(page.typeOf(node.expression)).some((each) => isAHappening(each, page)) &&
  !isRunLater(node, page);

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
    if ((part.flags & TypeFlags.TypeParameter) !== 0) {
      return isAFact(page.boundOf(part), page, known);
    }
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
    id: "world.passes-off",
    says: "What goes wrong here would be let pass, and nobody hears of it, so core/ would go on as if it had been done. Let it throw, as a bug. If a phone may truly refuse this, tell core/ with a happening, and name this function in PASSES_OFF of lint/page/world.mjs, with why",
    finds: (node, page) => passesOff(node, page),
  },
  {
    id: "world.tells-at-once",
    says: "This tells core/ while world/ still carries out a step, before anything can have come of it, so the page says what isn't so and one step runs inside another. Tell it from what the browser runs once it is done, as copy in world/world.ts does",
    finds: (node, page) => tellsAtOnce(node, page),
  },
  {
    id: "happenings.facts",
    says: "A happening is a plain fact, and an effect a plain order, so that either could be written down and given again. Work out what this gives before, and hand that in. What comes after an effect is a happening",
    finds: (node, page) => carriesMore(node, page),
  },
];
