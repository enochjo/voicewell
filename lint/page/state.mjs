import { NodeFlags, SyntaxKind } from "typescript/unstable/ast";
import {
  isArrayLiteralExpression,
  isArrowFunction,
  isAsExpression,
  isBindingElement,
  isCallExpression,
  isClassDeclaration,
  isClassExpression,
  isExportAssignment,
  isExportDeclaration,
  isExpressionStatement,
  isFunctionExpression,
  isIdentifier,
  isImportClause,
  isImportDeclaration,
  isImportSpecifier,
  isNamespaceImport,
  isNewExpression,
  isObjectLiteralExpression,
  isPropertyDeclaration,
  isSatisfiesExpression,
  isSourceFile,
  isStringLiteral,
  isVariableDeclaration,
  isVariableDeclarationList,
} from "typescript/unstable/ast/is";
import { TypeFlags } from "typescript/unstable/sync";
import { excepted } from "./excepted.mjs";
import {
  around,
  bare,
  functionCalled,
  isAtTheTop,
  isChanged,
  isFunction,
  isInAType,
  isMember,
  memberOf,
  nameCalled,
  within,
} from "./reading.mjs";

const REACT = new Set([
  ...["Children", "Fragment", "memo", "useCallback", "useEffect", "useEffectEvent", "useId", "useLayoutEffect"],
  "useRef",
]);
const CONTEXTS = excepted("CONTEXTS of lint/page/state.mjs", {
  "world/page_given.ts": "it hands the whole page the one page page.tsx holds",
  "session/hooks/session_motions.ts": "it hands a session's parts the motions they share",
});
const KEPT_FOR_MOTION = excepted("KEPT_FOR_MOTION of lint/page/state.mjs", {
  "look/hooks/came_in.ts first": "how a part arrives is settled as it is first drawn",
  "look/hooks/changed.ts isHeld": "a look moves on from where a finger holds it",
  "look/hooks/kept.ts kept": "what is leaving is drawn until its motion ends",
  "look/hooks/kept.ts last": "what is leaving keeps what it last said",
  "look/hooks/last_drawn.ts last": "a motion starts from what was drawn last",
  "look/hooks/sent.ts sent": "a part sent on again starts from where its motion had brought it",
  "session/hooks/coming.ts comes": "what is there at first doesn't rise",
  "session/hooks/each_kept.ts all": "a problem put right is drawn until it has faded",
  "session/hooks/following.ts isHeld": "the page stands still while something lies over it",
  "session/hooks/grown.ts hasGrown": "a button that is still growing isn't tapped by mistake",
  "session/hooks/lifted.ts now": "the Menu has its shadow while a finger or a motion holds it",
  "session/hooks/pull.ts now": "a finger's pull outlasts each drawing",
  "session/hooks/shown_ahead.ts steps": "the loading bar starts empty, then moves a step at a time",
});
const DRAWS_AGAIN = new Set([
  ...["look/hooks/kept.ts useKeptUntilGone", "session/hooks/each_kept.ts useEachKeptUntilGone"],
  ...["session/hooks/shown_ahead.ts useShownAhead", "session/hooks/lifted.ts useLifted"],
]);
const STARTS_THE_PAGE = excepted("STARTS_THE_PAGE of lint/page/state.mjs", {
  "page.tsx": "the browser runs it to open the page",
  "world/recorder_worklet.ts": "the browser runs it to begin the mic's worklet, in a world of its own",
});
const RUN_BY_THE_BROWSER = excepted("RUN_BY_THE_BROWSER of lint/page/state.mjs", {
  "world/recorder_worklet.ts": {
    names: ["port", "heard", "filled"],
    why: "a browser runs a worklet only as a class, which fills one stretch of sound at a time",
  },
});
const HOLDERS = new Set(["Array", "Map", "Set", "WeakMap", "WeakSet", "WeakRef", "Object"]);
const UNCHANGING = new Set(["Symbol", "createContext", "memo"]);
const CHANGES = new Set([
  ...["add", "clear", "copyWithin", "delete", "fill", "pop", "push", "reverse", "set", "shift", "sort", "splice"],
  "unshift",
]);

export function changedByCall(node) {
  const callee = isCallExpression(node) ? bare(node.expression) : null;
  return callee !== null && isMember(callee) && CHANGES.has(memberOf(callee)) ? bare(callee.expression) : null;
}

export function rootOf(node) {
  return isMember(node) ? rootOf(bare(node.expression)) : node;
}

const isReacts = (call, page, name) => isCallExpression(call) && page.symbolOf(bare(call.expression))?.name === name;

const isNothing = ({ flags }) => (flags & (TypeFlags.Null | TypeFlags.Undefined | TypeFlags.Void)) !== 0;

const onlyActs = (type, page) =>
  type.isObjectType() &&
  page.isOurs(type) &&
  page.fieldsOf(type).length > 0 &&
  page.fieldsOf(type).every(([, held]) => page.answersOf(held).length > 0 || onlyActs(held, page));

const isAnElementOrAMotion = (type, page) =>
  page.partsOf(type).every((part) => isNothing(part) || page.has(part, "tagName") || onlyActs(part, page));

const isKeptForMotion = ({ parent }, page) =>
  isVariableDeclaration(parent) && KEPT_FOR_MOTION.lets(`${page.path} ${page.text(parent.name)}`);

function refHeld(call, page) {
  const [held] = page.fieldsOf(page.typeOf(call)).filter(([{ name }]) => name === "current");
  return held?.[1];
}

const isKept = (list) => (list.flags & NodeFlags.Const) === 0;

function keepsAnything(fn, page, seen = new Set()) {
  if (seen.has(fn)) {
    return false;
  }
  seen.add(fn);
  return [...within(fn)].some((node) => {
    if (isVariableDeclarationList(node)) {
      return isKept(node);
    }
    if (isNewExpression(node)) {
      return HOLDERS.has(node.expression.text);
    }
    const inner = functionCalled(node, page);
    return inner !== null && keepsAnything(inner, page, seen);
  });
}

const isIntls = (callee, page) => isMember(callee) && page.text(callee.expression) === "Intl";

function isCallThatKeepsNothing(call, page) {
  const callee = bare(call.expression);
  if (isIntls(callee, page) || (isIdentifier(callee) && UNCHANGING.has(callee.text))) {
    return true;
  }
  const fn = functionCalled(call, page);
  if (fn !== null) {
    return !keepsAnything(fn, page);
  }
  return isIdentifier(callee) && isBindingElement(page.declarationOf(callee) ?? callee);
}

const isConst = (value, page) =>
  isSatisfiesExpression(value)
    ? isConst(value.expression, page)
    : isAsExpression(value) && page.text(value.type) === "const";

function keepsNothing({ initializer, type }, page) {
  const makes = [initializer, ...within(initializer)].filter(
    (node) =>
      (isCallExpression(node) || isNewExpression(node)) &&
      around(node, (each) => isFunction(each) || each === initializer.parent) === initializer.parent,
  );
  const isWritten = type !== undefined || isConst(initializer, page) || !isLiteral(bare(initializer));
  return (
    isWritten && makes.every((each) => isCallThatKeepsNothing(each, page) || (type !== undefined && isCollection(each)))
  );
}

const isLiteral = (value) => isObjectLiteralExpression(value) || isArrayLiteralExpression(value);

const isCollection = (node) => isNewExpression(node) && ["Map", "Set"].includes(node.expression.text);

const comesFrom = (node, page) => {
  const from = around(node, isImportDeclaration)?.moduleSpecifier;
  return from !== undefined && isStringLiteral(from)
    ? { from: from.text, path: page.path }
    : { from: "", path: page.path };
};

const isDrawAgain = (node) => isIdentifier(node) && node.text === "drawAgain" && !isInAType(node);

const isDrawingAgain = (callee, page) => DRAWS_AGAIN.has(`${page.sourceOf(callee)} ${page.symbolOf(callee)?.name}`);

function isHandedToItsHook(node, page) {
  const call = node.parent;
  return isCallExpression(call) && call.arguments.includes(node) && isDrawingAgain(bare(call.expression), page);
}

const isOfThePage = (from, page) =>
  /(?:^|\/)page_given$/.test(from.text) ||
  (/(?:^|\/)core\//.test(from.text) && page.text(from.parent.importClause ?? from) !== "type { Told }");

export const state = [
  {
    id: "state.react",
    says: "React would keep what the page knows outside core/. Keep it in core/ and draw it from there, or, if only motion needs it, in a ref of a hook in hooks/",
    finds: (node, page) => {
      const { from, path } = comesFrom(node, page);
      if (!/^react(?:$|\/)/.test(from)) {
        return false;
      }
      if (isNamespaceImport(node) || (isImportClause(node) && node.name !== undefined)) {
        return true;
      }
      if (!isImportSpecifier(node) || node.isTypeOnly || around(node, isImportClause).phaseModifier !== undefined) {
        return false;
      }
      const name = (node.propertyName ?? node.name).text;
      return !(REACT.has(name) || (/^(?:create|use)Context$/.test(name) && CONTEXTS.lets(path)));
    },
  },
  {
    id: "state.loaded",
    says: "Lint can't follow what is taken in or handed on this way. Import each thing by its name, from the file that has it, at the top of the file",
    finds: (node, page) =>
      isNamespaceImport(node) ||
      (isExportDeclaration(node) && (node.moduleSpecifier !== undefined || node.exportClause?.elements.length > 0)) ||
      (isCallExpression(node) &&
        (node.expression.kind === SyntaxKind.ImportKeyword || nameCalled(node) === "require")) ||
      isExportAssignment(node) ||
      (node.kind === SyntaxKind.MetaProperty && !page.isIn("world/")),
  },
  {
    id: "state.ref",
    says: "A ref holds only an element, as useRef<HTMLElement>(null), or what moves one, whose fields are all functions. What the page knows goes in core/. If a motion can't start without this, keep it in a hook of hooks/, and name it in KEPT_FOR_MOTION of lint/page/state.mjs, with why",
    finds: (node, page) => {
      if (isReacts(node, page, "useCallback")) {
        return !isFunction(bare(node.arguments[0] ?? node));
      }
      return (
        isReacts(node, page, "useRef") &&
        !(isAnElementOrAMotion(refHeld(node, page), page) || isKeptForMotion(node, page))
      );
    },
  },
  {
    id: "state.memo",
    says: "React would go on drawing what was so, whenever this comparison forgets a field. Take the comparison out, and hand in no more than is drawn",
    finds: (node, page) => isReacts(node, page, "memo") && node.arguments.length > 1,
  },
  {
    id: "state.set",
    says: "A view only draws what core/ gives it, so it changes nothing itself. Report what happened, or move this into a hook in hooks/",
    finds: (node, page) =>
      isMember(node) &&
      ((memberOf(node) === "current" && isChanged(node) && !page.isAHook) || memberOf(node) === "dataset"),
  },
  {
    id: "state.hook",
    says: "A hook moves what is drawn and knows nothing of the page. Hand it what it needs from the view",
    finds: (node, page) =>
      page.isAHook && isStringLiteral(node) && isImportDeclaration(node.parent) && isOfThePage(node, page),
  },
  {
    id: "state.drawn-again",
    says: "Only a hook whose motion has ended draws the page again, or a view could keep state of its own. Hand drawAgain straight to one of those in DRAWS_AGAIN of lint/page/state.mjs",
    finds: (node, page) => {
      if (page.path === "page.tsx" || page.path === "world/page_given.ts" || page.isAHook) {
        return false;
      }
      if (isStringLiteral(node)) {
        return node.text === "drawAgain";
      }
      return (
        isDrawAgain(node) &&
        !isHandedToItsHook(node, page) &&
        !(isBindingElement(node.parent) && !node.parent.propertyName)
      );
    },
  },
  {
    id: "state.module",
    says: "This outlives every page and session, and nothing owns it. Keep it in the function that starts what needs it, and if it never changes, write as const or a readonly type. If it holds sentences to look one up by, ask a kind instead",
    finds: (node, page) => {
      if (isVariableDeclarationList(node) && isAtTheTop(node)) {
        return isKept(node) && !page.isIn("wire/front_desk", "wire/session_m");
      }
      return (
        isVariableDeclaration(node) && node.initializer !== undefined && isAtTheTop(node) && !keepsNothing(node, page)
      );
    },
  },
  {
    id: "state.starts",
    says: "This runs once as the file loads, and what it leaves behind has no owner. Do it in a function that page.tsx starts",
    finds: (node, page) => isExpressionStatement(node) && isSourceFile(node.parent) && !STARTS_THE_PAGE.lets(page.path),
  },
  {
    id: "state.class",
    says: "A class keeps what it knows out of sight. Keep it in core/, or in the function that starts what needs it",
    finds: (node, page) =>
      (isClassDeclaration(node) || isClassExpression(node)) &&
      node.members.some(
        (each) =>
          (isPropertyDeclaration(each) || each.modifiers?.some(({ kind }) => kind === SyntaxKind.StaticKeyword)) &&
          !RUN_BY_THE_BROWSER.lets(`${page.path} ${page.text(each.name)}`),
      ),
  },
  {
    id: "state.shared",
    says: "Any file that imports this sees it change, and nothing owns it. Keep it in the function that starts what needs it",
    finds: (node, page) => {
      const target = isMember(node) && isChanged(node) ? node : changedByCall(node);
      const root = target === null ? null : rootOf(target);
      if (root === null || !isIdentifier(root) || page.isGlobal(root)) {
        return false;
      }
      const declared = page.declarationOf(root);
      return declared !== undefined && isAtTheTop(declared) && !isInsideOwnFunction(declared);
    },
  },
  {
    id: "state.run-at-once",
    says: "What this function keeps is hidden in the file that runs it at once. Name it, and call it where it is needed",
    finds: (node) =>
      isCallExpression(node) &&
      isAtTheTop(node) &&
      (isArrowFunction(bare(node.expression)) || isFunctionExpression(bare(node.expression))),
  },
];

const isInsideOwnFunction = (declared) => declared.kind === SyntaxKind.Parameter;
