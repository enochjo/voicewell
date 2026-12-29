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
import { excepted } from "./excepted.mjs";
import { doneAt, standsOf } from "./fields.mjs";
import {
  around,
  bare,
  isFunction,
  isInAType,
  isMember,
  memberOf,
  nameCalled,
  namedAround,
  within,
  wordsIn,
} from "./reading.mjs";

const TAKES_STEPS_APART = excepted("TAKES_STEPS_APART of lint/page/moves.mjs", {
  "core/held.ts pageMoved": "it is where the two steps of the whole page become one, with the effects of both",
  "core/step.ts stepOf": "it runs the one handler there is, and adds what else has to be done when it comes late",
});
const ONLY_IN = {
  eachToDo: { path: "world/world.ts", inside: "carryingOut" },
  pageAfter: { path: "page.tsx", inside: "happened" },
  PageGivenTo: { path: "page.tsx", inside: "drawAgain" },
  pageBegun: { path: "core/whole_page.ts", inside: "pageOpened" },
  pageMoved: { path: "core/whole_page.ts", inside: "pageAfter" },
  pageOpened: { path: "page.tsx", inside: "open" },
  stillDoes: { path: "core/step.ts", inside: "stepOf" },
  taken: { path: "core/held.ts", inside: null },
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
  (isNamedStep(node, page) ||
    (isMadeHere(node) && holdsAStep(page.typeOf(node), page) && !goesWhereItIsMade(node, page))) &&
  !TAKES_STEPS_APART.lets(namedAround(node, page));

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

const holders = (page) => page.noted("machines that hold a connection open", () => new Map());

function heldOpenBy(node, page) {
  const does = standsOf(node, page)?.[3];
  return does === undefined ? [] : page.fieldsOf(page.typeOf(does)).flatMap(([, here]) => doneAt(here, "holds", page));
}

function heldElsewhere(node, page) {
  const held = heldOpenBy(node, page).find((each) => holders(page).get(each).size > 1);
  return held === undefined ? null : { held, by: [...holders(page).get(held)].find((path) => path !== page.path) };
}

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
  if (from === page.path || !/^(?:core\/(?:held|machine|whole_page)|world\/page_given)\.ts$/.test(from ?? "")) {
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

const hears = (fn, page) =>
  fn.parameters.some(({ name }) =>
    page.partsOf(page.typeOf(name)).some((part) => page.fieldIsIn(part, "kind", "core/happening.ts")),
  );

function strandsTheStep(node, page) {
  if (page.path !== "page.tsx") {
    return false;
  }
  if (isFunction(node)) {
    return (
      !takesAPageStep(node, page) || (hears(node, page) && [...within(node)].some(({ kind }) => BRANCHES.has(kind)))
    );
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
    says: (node, page) => {
      const { held, by } = heldElsewhere(node, page);
      return `${by} holds the ${held} open too, and each of the two would let go of what the other still needs. Keep one of them, and give it a move for this`;
    },
    notes: (node, page) => {
      for (const held of heldOpenBy(node, page)) {
        holders(page).set(held, new Set([...(holders(page).get(held) ?? []), page.path]));
      }
    },
    finds: (node, page) => heldElsewhere(node, page) !== null,
  },
  {
    id: "machines.page",
    says: "The page is opened and stepped in one place. page.tsx hands each step whole to take(), which keeps its page, draws it and has world/ carry out all of it, whatever else is so, and gives every part that same page. It tells core/ each thing it hears, whatever else is so. Report what happened, and give an effect in core/",
    finds: (node, page) => isUsedElsewhere(node, page) || strandsTheStep(node, page),
  },
];
