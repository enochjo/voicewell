import { SyntaxKind } from "typescript/unstable/ast";
import {
  isArrowFunction,
  isBindingElement,
  isCallExpression,
  isConditionalExpression,
  isFunctionDeclaration,
  isIdentifier,
  isImportSpecifier,
  isInterfaceDeclaration,
  isObjectLiteralExpression,
  isParameterDeclaration,
  isPropertyAssignment,
  isPropertySignatureDeclaration,
  isReturnStatement,
  isSpreadAssignment,
  isVariableDeclaration,
} from "typescript/unstable/ast/is";
import { standsOf } from "./fields.mjs";
import {
  around,
  bare,
  isFunction,
  isInAType,
  isMember,
  isWords,
  memberOf,
  nameCalled,
  within,
  wordsIn,
} from "./reading.mjs";

const TAKES_STEPS_APART = new Set(["core/machine.ts", "core/step.ts", "core/held.ts"]);
const ONLY_IN = {
  eachToDo: { path: "world/world.ts", inside: "carryingOut" },
  pageAfter: { path: "page.tsx", inside: "happened" },
  pageBegun: { path: "core/whole_page.ts", inside: "pageOpened" },
  pageMoved: { path: "core/whole_page.ts", inside: "pageAfter" },
  pageOpened: { path: "page.tsx", inside: "open" },
  taken: { path: "core/held.ts", inside: null },
};
const HELD_BY = {
  begin_checkout: "core/buying.ts",
  close_checkout: "core/buying.ts",
  connect: "core/place.ts",
  "let_go audio": "core/recorder.ts",
  "let_go text": "core/place.ts",
  open_checkout: "core/buying.ts",
  record: "core/recorder.ts",
  send_audio: "core/recorder.ts",
};
const BRANCHES = new Set([
  ...[SyntaxKind.IfStatement, SyntaxKind.ConditionalExpression, SyntaxKind.SwitchStatement, SyntaxKind.TryStatement],
  ...[
    SyntaxKind.ForOfStatement,
    SyntaxKind.ForStatement,
    SyntaxKind.WhileStatement,
    SyntaxKind.AmpersandAmpersandToken,
  ],
  ...[SyntaxKind.BarBarToken, SyntaxKind.QuestionQuestionToken, SyntaxKind.QuestionDotToken],
]);

const holdsAStep = (type, page) =>
  page.isAStep(type) ||
  page
    .partsOf(type)
    .some(
      (part) => part.isObjectType() && page.isOurs(part) && page.fieldsOf(part).some(([, each]) => page.isAStep(each)),
    );

const settled = (node) => {
  const { parent } = node;
  const isPassedOn = bare(parent) !== parent || (isConditionalExpression(parent) && parent.condition !== node);
  return isPassedOn ? settled(parent) : node;
};

const isAnswered = (node) =>
  isReturnStatement(node.parent) || (isArrowFunction(node.parent) && node.parent.body === node);

const isWrittenOver = (spread, page) => {
  const names = page.fieldNames(page.typeOf(spread.expression));
  return spread.parent.properties.some(
    (each) => each !== spread && each.name !== undefined && names.includes(page.text(each.name)),
  );
};

function goesWhereItIsMade(node, page) {
  const whole = settled(node);
  const { parent } = whole;
  if (isAnswered(whole) || isPropertyAssignment(parent)) {
    return true;
  }
  if (isSpreadAssignment(parent)) {
    return !isWrittenOver(parent, page);
  }
  return isCallExpression(parent) && !page.isAStep(page.typeOf(whole));
}

const isMadeHere = (node) => isCallExpression(node) || isObjectLiteralExpression(node);

const isNamedStep = (node, page) =>
  (isVariableDeclaration(node) || isParameterDeclaration(node) || isBindingElement(node)) &&
  node.name !== undefined &&
  isIdentifier(node.name) &&
  holdsAStep(page.typeOf(node.name), page);

const isLost = (node, page) =>
  page.isIn("core/") &&
  !TAKES_STEPS_APART.has(page.path) &&
  (isNamedStep(node, page) ||
    (isMadeHere(node) && holdsAStep(page.typeOf(node), page) && !goesWhereItIsMade(node, page)));

const machinesIn = (page) => [...within(page.file)].filter((node) => standsOf(node, page) !== undefined);

function kindsOf(node, page) {
  const kind = page.fieldOf(page.boundOf(page.typeOf(node)), "kind");
  return kind === undefined ? [] : wordsIn(page.boundOf(kind), page);
}

const nameOfCall = (node) => (isMember(node.expression) ? memberOf(node.expression) : nameCalled(node));

const ledTo = (page) =>
  page.askedOnce(`leads used in ${page.path}`, () => {
    const goes = [...within(page.file)].filter((node) => isCallExpression(node) && nameOfCall(node) === "goes");
    return new Set(
      goes.flatMap(({ arguments: [from, to] }) =>
        kindsOf(from, page).flatMap((was) => kindsOf(to, page).map((now) => `${was} ${now}`)),
      ),
    );
  });

const isATable = (node, page) =>
  isInterfaceDeclaration(node.parent) &&
  machinesIn(page).some((call) => page.text(standsOf(call, page)[1]) === node.parent.name.text);

const leadsNowhere = (node, page) =>
  page.isIn("core/") &&
  isPropertySignatureDeclaration(node) &&
  isATable(node, page) &&
  wordsIn(page.typeOf(node.type), page).some((to) => !ledTo(page).has(`${page.text(node.name)} ${to}`));

const HOLDS = new Set(Object.keys(HELD_BY).map((each) => each.split(" ")[0]));

function doneTo(word, page) {
  const { parent } = word.parent;
  const its = parent.properties?.find((each) => each.name !== undefined && page.text(each.name) === "connection");
  return Object.hasOwn(HELD_BY, word.text) ? word.text : `${word.text} ${bare(its?.initializer ?? word).text}`;
}

const isAnotherMachines = (node, page) =>
  page.isIn("core/") &&
  isWords(node) &&
  HOLDS.has(node.text) &&
  !isInAType(node) &&
  HELD_BY[doneTo(node, page)] !== page.path;

const isNamed = (node, name) =>
  (isFunctionDeclaration(node) && node.name?.text === name) ||
  (isVariableDeclaration(node) && isIdentifier(node.name) && node.name.text === name);

function isUsedElsewhere(node, page) {
  if (
    !isIdentifier(node) ||
    page.path === "" ||
    isInAType(node) ||
    !Object.hasOwn(ONLY_IN, page.symbolOf(node)?.name)
  ) {
    return false;
  }
  const { path, inside } = ONLY_IN[page.symbolOf(node).name];
  const from = page.sourceOf(node);
  if (from === page.path || !/^core\/(?:held|machine|whole_page)\.ts$/.test(from ?? "")) {
    return false;
  }
  if (page.path !== path) {
    return true;
  }
  return !(isImportSpecifier(node.parent) || inside === null || around(node, (each) => isNamed(each, inside)));
}

const isAPageStep = (type, page) => page.partsOf(type).some((part) => part.getSymbol()?.name === "PageStep");

const isHeldPage = (type, page) => page.partsOf(type).some((part) => part.getSymbol()?.name === "PageHeld");

const isStatementOf = (node, fn) => node.parent.parent?.parent === fn;

function takesAPageStep(fn, page) {
  const [step] = fn.parameters;
  if (step === undefined || !isAPageStep(page.typeOf(step), page)) {
    return true;
  }
  const inside = [...within(fn)];
  const carries = inside.filter((node) => isCallExpression(node) && nameOfCall(node) === "carryOut");
  return (
    inside.every(({ kind }) => !BRANCHES.has(kind)) &&
    carries.length === 1 &&
    isStatementOf(carries[0], fn) &&
    page.text(carries[0].arguments[0]) === page.text(step.name)
  );
}

function strandsTheStep(node, page) {
  if (page.path !== "page.tsx") {
    return false;
  }
  if (isFunction(node)) {
    return !takesAPageStep(node, page);
  }
  if (isVariableDeclaration(node)) {
    const type = page.typeOf(node);
    const isThePage = isIdentifier(node.name) && node.name.text === "page" && node.initializer === undefined;
    return isAPageStep(type, page) || (isHeldPage(type, page) && !isThePage);
  }
  return isCallExpression(node) && isAPageStep(page.typeOf(node), page) && !isCallExpression(node.parent);
}

export const moves = [
  {
    id: "machines.step",
    says: "A step is a move and all that has to be done with it, and one that is kept in a name, or left here, can be lost or taken twice. Make it right where it goes: give it back, or put it in the field of the state it belongs to",
    finds: (node, page) => isLost(node, page),
  },
  {
    id: "machines.lead",
    says: "No move in this file goes this way, so the table allows what nothing does. Take the kind out of the table, or write the move that needs it",
    finds: (node, page) => leadsNowhere(node, page),
  },
  {
    id: "machines.holds",
    says: "A machine holds this, and lets go of it as it moves on, so done from elsewhere the two would part. Ask that machine for a move whose effects do it, from the file named for it in HELD_BY of lint/page/moves.mjs",
    finds: (node, page) => isAnotherMachines(node, page),
  },
  {
    id: "machines.page",
    says: "The page is opened and stepped in one place. page.tsx hands each step whole to take(), which keeps its page, draws it and has world/ carry out all of it, whatever else is so. Report what happened, and give an effect in core/",
    finds: (node, page) => isUsedElsewhere(node, page) || strandsTheStep(node, page),
  },
];
