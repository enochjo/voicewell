import stylelint from "stylelint";

const BY_ANOTHER = /:has\(|[~+](?![^[]*\])/;
const HIDES = /^(?:clip-path|content-visibility|opacity|pointer-events|visibility)$/;

const SIZES = /^(?:(?:max-)?(?:block-size|height|inline-size|width)|font-size|scale|zoom)$/;

const isHiding = ({ prop, value }) =>
  HIDES.test(prop) || (prop === "display" && value === "none") || (SIZES.test(prop) && /^0(?:px|%)?$/.test(value));

export default stylelint.createPlugin("voicewell/by-neighbours", () => (root, result) => {
  root.walkRules(BY_ANOTHER, (rule) => {
    rule.each((declaration) => {
      if (declaration.type === "decl" && isHiding(declaration)) {
        stylelint.utils.report({
          ruleName: "voicewell/by-neighbours",
          result,
          node: declaration,
          message:
            "This hides or stops one part by what else stands on the page, and core/ wouldn't know. Settle it in a function of core/ whose name says Shown, and give the part a class of its own",
        });
      }
    });
  });
});
