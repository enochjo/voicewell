import stylelint from "stylelint";

const APPROVED = {
  ".panel-leaf": "only the browser can glide a box that it scrolls to bring what was opened into view",
};

export default stylelint.createPlugin("voicewell/scrolls-smoothly", () => (root, result) => {
  root.walkDecls(/^scroll-behavior$/i, (declaration) => {
    if (!Object.hasOwn(APPROVED, declaration.parent.selector)) {
      stylelint.utils.report({
        ruleName: "voicewell/scrolls-smoothly",
        result,
        node: declaration,
        message:
          "Motion runs through phone_page/page/src/look/motion.ts. If only the browser can glide this, add it to APPROVED in lint/plugins/scrolls_smoothly.mjs, with the reason",
      });
    }
  });
});
