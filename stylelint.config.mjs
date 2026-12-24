import stylelint from "stylelint";

// The Phone page's look check, run by scripts/check: every colour, size, spacing step, corner and timing in its style
// sheets is a token from phone_page/page/src/look/tokens.css, the one sheet that may write a raw value; and the page stays
// edge to edge, which phone_page_edge_to_edge.grit holds its code to.
const useAToken = "use a token from phone_page/page/src/look/tokens.css";

// All that may scroll in a box or be pinned to the screen, by its selector. A new one needs its reason, and a pinned thing
// must end, shadow and all, above Safari's controls.
const APPROVED = {
  scrolls: [
    // What is open in Start's panel, at larger text.
    ".panel-leaf.open",
    // The Groups there, when there are more than fit, so that creating another stays in sight.
    ".groups-list",
    // The Menu's rows, at larger text.
    ".menu-list",
  ],
  pinned: [
    // The naming card.
    ".naming",
    // The Menu, with its tab.
    ".menu",
  ],
};
const addToTheList = "add it to APPROVED in stylelint.config.mjs, with the reason";

// Each says what may be written, as anything else, such as a value worked out elsewhere, could hide a breach. One
// direction alone can't be hidden: the browser then makes the other one scroll.
const EDGE_TO_EDGE = [
  {
    property: /^overflow(-(x|y|block|inline))?$/i,
    allowed: (property) => (property.toLowerCase() === "overflow" ? /^(visible|hidden|clip)$/i : /^(visible|clip)$/i),
    approved: APPROVED.scrolls,
    message: (written, selector) =>
      `"${written}" can make "${selector}" scroll inside a box. A place scrolls as the whole page, so that what scrolls passes under the clock and Safari's controls; in a box it stops short of them. Take this out and let the page scroll; to cut off what sticks out, write "overflow: hidden" or "clip". Only a list too long for its room may scroll itself: if this is one, ${addToTheList}`,
  },
  {
    property: /^position$/i,
    allowed: () => /^(static|relative|absolute)$/i,
    approved: APPROVED.pinned,
    message: (written, selector) =>
      `"${written}" can pin "${selector}" to the screen. Safari cuts off whatever is pinned, its shadow too, in a hard line where its controls start. Let it scroll with the page, or place it with "position: absolute" inside something that does. If it must stay put, end it and its shadow above Safari's controls, then ${addToTheList}`,
  },
];

const edgeToEdge = stylelint.createPlugin("voicewell/edge-to-edge", () => (root, result) => {
  root.walkDecls((declaration) => {
    const rule = EDGE_TO_EDGE.find(({ property }) => property.test(declaration.prop));
    if (rule === undefined || rule.allowed(declaration.prop).test(declaration.value)) {
      return;
    }
    // Every selector it is written under, outermost first, so one approved is approved only where it stands alone.
    const selectors = [];
    for (let at = declaration.parent; at !== undefined; at = at.parent) {
      if (at.type === "rule") {
        selectors.unshift(at.selector);
      }
    }
    const selector = selectors.join(" ");
    if (!rule.approved.includes(selector)) {
      const message = rule.message(`${declaration.prop}: ${declaration.value}`, selector);
      stylelint.utils.report({ ruleName: "voicewell/edge-to-edge", result, node: declaration, message });
    }
  });
});

export default {
  plugins: ["stylelint-declaration-strict-value", edgeToEdge],
  rules: {
    "voicewell/edge-to-edge": true,
    // Each part of these properties' values is a token or a keyword.
    "scale-unlimited/declaration-strict-value": [
      [
        "/color$/",
        "background",
        "fill",
        "stroke",
        "/^border/",
        "/^outline/",
        "box-shadow",
        "font-size",
        "letter-spacing",
        "/^margin/",
        "/^padding/",
        "/gap$/",
        "opacity",
        "/^inset/",
        "top",
        "right",
        "bottom",
        "left",
        "/width$/",
        "/height$/",
        "font-weight",
        "z-index",
        "line-height",
      ],
      {
        ignoreValues: ["0", "none", "auto", "100%", "fit-content", "inherit", "transparent", "currentcolor", "solid"],
        disableFix: true,
        message: `Expected a token for "\${value}" of "\${property}": ${useAToken}`,
      },
    ],
    // A raw colour or size can hide inside a function, such as calc() or rgba(), which the rule above lets through.
    "color-no-hex": [true, { message: `A raw colour: ${useAToken}` }],
    "color-named": ["never", { message: `A raw colour: ${useAToken}` }],
    "function-disallowed-list": [
      ["rgb", "rgba", "hsl", "hsla", "hwb", "lab", "lch", "oklab", "oklch", "color"],
      { message: `A raw colour: ${useAToken}` },
    ],
    // A raw number can hide among a motion's or a transform's names and keywords, which the rule above can't split.
    "declaration-property-value-disallowed-list": [
      { "/^(transform|animation|transition)/": ["/(?<![\\w-])\\.?\\d/"] },
      { message: (property, value) => `A raw number in "${value}" of "${property}": ${useAToken}` },
    ],
    // Motion runs only through the motion module, which keeps to the motion tokens and to Reduce motion.
    "property-disallowed-list": [
      ["/^transition/", "/^animation/"],
      { message: "Motion runs through phone_page/page/src/look/motion.ts" },
    ],
    "at-rule-disallowed-list": [["keyframes"], { message: "Motion runs through phone_page/page/src/look/motion.ts" }],
    // Sizes that go by the page's height change in use, as Safari's controls show and shrink; `tight` doesn't.
    "media-feature-name-disallowed-list": [
      ["/height$/", "/aspect-ratio$/"],
      { message: "A page's height changes in use, as Safari's controls do: write it under :root.tight in tokens.css" },
    ],
    "unit-disallowed-list": [
      ["px", "em", "rem", "ex", "ch", "pt", "vw", "vh", "dvh", "svh", "lvh", "vmin", "vmax", "s", "ms"],
      { message: `A raw size or timing: ${useAToken}` },
    ],
  },
  overrides: [
    {
      files: ["phone_page/page/src/look/tokens.css"],
      rules: {
        "scale-unlimited/declaration-strict-value": null,
        "color-no-hex": null,
        "color-named": null,
        "function-disallowed-list": null,
        "unit-disallowed-list": null,
        "declaration-property-value-disallowed-list": null,
      },
    },
  ],
};
