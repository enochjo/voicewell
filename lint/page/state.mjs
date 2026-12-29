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
  isSourceFile,
  isStringLiteral,
  isVariableDeclaration,
  isVariableDeclarationList,
} from "typescript/unstable/ast/is";
import {
  around,
  bare,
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
const CONTEXTS = {
  "world/page_given.ts": "it hands the whole page the one page page.tsx holds",
  "session/hooks/session_motions.ts": "it hands a session's parts the motions they share",
};
const KEPT_FOR_MOTION = {
  "look/hooks/came_in.ts useCameIn": "how a part arrives is settled as it is first drawn",
  "look/hooks/changed.ts useChanged": "a look moves from what was drawn last, or from where a finger holds it",
  "session/hooks/drawn_before.ts useDrawnBefore": "what is there at first doesn't rise",
  "session/hooks/each_kept.ts useEachKeptUntilGone": "a problem put right is drawn until it has faded",
  "session/hooks/first_drawn.ts useFirstDrawn": "words that move are written once by React, then by their motion",
  "session/hooks/following.ts useFollowing": "the page glides on from where the last frame left it",
  "session/hooks/grown.ts useGrown": "a button that is still growing isn't tapped by mistake",
  "look/hooks/kept.ts useKeptUntilGone": "what is leaving is drawn until its motion ends",
  "look/hooks/last_drawn.ts useLastDrawn": "a motion starts from what was drawn last",
  "look/hooks/kept.ts useLastShown": "what is leaving keeps what it last said",
  "session/hooks/lifted.ts useLifted": "the Menu has its shadow while a finger or a motion holds it",
  "session/hooks/session_motions.ts useNewSessionMotions": "a session's parts move together",
  "session/hooks/preparing_read.ts usePreparingRead": "a line stands long enough to be read",
  "session/hooks/pull.ts usePull": "a finger's pull outlasts each drawing",
  "look/hooks/sent.ts useSent": "a part sent on again starts from where its motion had brought it",
  "session/hooks/fill_steps.ts useStepping": "the loading bar starts empty, then moves a step at a time",
  "session/hooks/untouched.ts useUntouched": "a field somebody has typed in is left alone",
  "session/hooks/words.ts useWords": "words are typed on from those that stand",
};
const DRAWS_AGAIN = new Set([
  ...["look/hooks/kept.ts useKeptUntilGone", "session/hooks/each_kept.ts useEachKeptUntilGone"],
  ...["session/hooks/fill_steps.ts useStepping", "session/hooks/grown.ts useGrown"],
  ...["session/hooks/lifted.ts useLifted", "session/hooks/preparing_read.ts usePreparingRead"],
]);
const STARTS_THE_PAGE = {
  "page.tsx": "the browser runs it to open the page",
  "world/recorder_worklet.ts": "the browser runs it to begin the mic's worklet, in a world of its own",
};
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

const isMotions = (node, page) => {
  const fn = around(node, (each) => isFunction(each) && isAtTheTop(each));
  return fn?.name !== undefined && Object.hasOwn(KEPT_FOR_MOTION, `${page.path} ${fn.name.text}`);
};

const isReacts = (call, page, name) => isCallExpression(call) && page.symbolOf(bare(call.expression))?.name === name;

const isElement = (type, page) => page.partsOf(type).some((part) => page.has(part, "tagName"));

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
    const inner = isCallExpression(node) ? functionCalled(node, page) : null;
    return inner !== null && keepsAnything(inner, page, seen);
  });
}

function functionCalled(call, page) {
  const callee = bare(call.expression);
  if (!isIdentifier(callee) || page.isGlobal(callee)) {
    return null;
  }
  const declared = page.declarationOf(callee);
  const fn = declared !== undefined && isVariableDeclaration(declared) ? declared.initializer : declared;
  return fn !== undefined && isFunction(fn) ? fn : null;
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

const isConst = (value, page) => isAsExpression(value) && page.text(value.type) === "const";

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
      return !(REACT.has(name) || (/^(?:create|use)Context$/.test(name) && Object.hasOwn(CONTEXTS, path)));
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
    says: "A ref in a view holds only the element it draws, as useRef<HTMLElement>(null). What the page knows goes in core/. If only motion needs this, write a hook in hooks/, and say why in KEPT_FOR_MOTION of lint/page/state.mjs",
    finds: (node, page) => {
      if (isReacts(node, page, "useCallback")) {
        return !isFunction(bare(node.arguments[0] ?? node));
      }
      return isReacts(node, page, "useRef") && !isMotions(node, page) && !isElement(refHeld(node, page), page);
    },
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
      page.isAHook &&
      isStringLiteral(node) &&
      isImportDeclaration(node.parent) &&
      /(?:^|\/)(?:core\/|page_given$)/.test(node.text),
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
    says: "This outlives every page and session, and nothing owns it. Keep it in the function that starts what needs it, and if it never changes, write as const or a readonly type",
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
    finds: (node, page) =>
      isExpressionStatement(node) && isSourceFile(node.parent) && !Object.hasOwn(STARTS_THE_PAGE, page.path),
  },
  {
    id: "state.class",
    says: "A class keeps what it knows out of sight. Keep it in core/, or in the function that starts what needs it",
    finds: (node, page) =>
      (isClassDeclaration(node) || isClassExpression(node)) &&
      page.path !== "world/recorder_worklet.ts" &&
      node.members.some(
        (each) => isPropertyDeclaration(each) || each.modifiers?.some(({ kind }) => kind === SyntaxKind.StaticKeyword),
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
