import stylelint from "stylelint";

const APPROVED = {
  scrolls: {
    ".panel-leaf.open": "what an open panel holds can be too long for it",
    ".groups-list": "a person's Groups can be too many for the panel",
    ".menu-list": "the Menu is pinned, and its rows can be too many for it",
  },
  pinned: {
    ".naming": "a Voice is named above the keyboard, over whatever the page shows (ADR 194)",
    ".menu": "it is pulled out from anywhere on the page (ADR 194)",
    ".latest": "a reader who scrolled up gets back to the newest words from anywhere on the page (ADR 194)",
  },
};
const ADD_TO_THE_LIST = "add it to APPROVED in lint/plugins/edge_to_edge.mjs, with the reason";

const EDGE_TO_EDGE = [
  {
    property: /^overflow(-(x|y|block|inline))?$/i,
    allowed: (property) => (property.toLowerCase() === "overflow" ? /^(visible|hidden|clip)$/i : /^(visible|clip)$/i),
    approved: APPROVED.scrolls,
    message: (written, selector) =>
      `"${written}" can make "${selector}" scroll inside a box. A place scrolls as the whole page, so that what scrolls passes under the clock and Safari's controls; in a box it stops short of them. Take this out and let the page scroll; to cut off what sticks out, write "overflow: hidden" or "clip". Only a list too long for its room may scroll itself: if this is one, ${ADD_TO_THE_LIST}`,
  },
  {
    property: /^position$/i,
    allowed: () => /^(static|relative|absolute)$/i,
    approved: APPROVED.pinned,
    message: (written, selector) =>
      `"${written}" can pin "${selector}" to the screen. Safari cuts off whatever is pinned, its shadow too, in a hard line where its controls start. Let it scroll with the page, or place it with "position: absolute" inside something that does. If it must stay put, end it and its shadow above Safari's controls, then ${ADD_TO_THE_LIST}`,
  },
];

function selectorOf(declaration) {
  const selectors = [];
  for (let at = declaration.parent; at !== undefined; at = at.parent) {
    if (at.type === "rule") {
      selectors.unshift(at.selector);
    }
  }
  return selectors.join(" ");
}

export default stylelint.createPlugin("voicewell/edge-to-edge", () => (root, result) => {
  root.walkDecls((declaration) => {
    const rule = EDGE_TO_EDGE.find(({ property }) => property.test(declaration.prop));
    if (rule === undefined || rule.allowed(declaration.prop).test(declaration.value)) {
      return;
    }
    const selector = selectorOf(declaration);
    if (!Object.hasOwn(rule.approved, selector)) {
      const message = rule.message(`${declaration.prop}: ${declaration.value}`, selector);
      stylelint.utils.report({ ruleName: "voicewell/edge-to-edge", result, node: declaration, message });
    }
  });
});
