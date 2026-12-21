// The Phone page's look check, run by scripts/check: every colour, size, spacing step, corner and timing in its style
// sheets is a token from phone_page/page/src/tokens.css, the one sheet that may write a raw value.
const useAToken = "use a token from phone_page/page/src/tokens.css";

export default {
  plugins: ["stylelint-declaration-strict-value"],
  rules: {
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
    // Motion runs only through the motion module, which steps it on the page's clock.
    "property-disallowed-list": [
      ["/^transition/", "/^animation/"],
      { message: "Motion runs through phone_page/page/src/motion.ts, on the page's clock" },
    ],
    "at-rule-disallowed-list": [
      ["keyframes"],
      { message: "Motion runs through phone_page/page/src/motion.ts, on the page's clock" },
    ],
    "unit-disallowed-list": [
      ["px", "em", "rem", "ex", "ch", "pt", "vw", "vh", "dvh", "svh", "lvh", "vmin", "vmax", "s", "ms"],
      { message: `A raw size or timing: ${useAToken}` },
    ],
  },
  overrides: [
    {
      files: ["phone_page/page/src/tokens.css"],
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
