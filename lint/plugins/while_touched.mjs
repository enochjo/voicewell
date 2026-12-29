import stylelint from "stylelint";

const TOUCHED = /:(?:active|focus|focus-visible|focus-within|hover)(?![\w-])/;
const ITSELF = /:(?:active|focus|focus-visible|hover)$/;
const LOOKS = /^(?:background-color|border|color|opacity|outline|pointer-events)(?:-|$)/;

const isItself = (selector) => ITSELF.test(selector.trim()) && !TOUCHED.test(selector.trim().replace(ITSELF, ""));

export default stylelint.createPlugin("voicewell/while-touched", () => (root, result) => {
  root.walkRules(TOUCHED, (rule) => {
    const touched = rule.selectors.filter((each) => TOUCHED.test(each));
    rule.walkDecls((declaration) => {
      if (!(touched.every(isItself) && LOOKS.test(declaration.prop))) {
        stylelint.utils.report({
          ruleName: "voicewell/while-touched",
          result,
          node: declaration,
          message:
            "What a finger or the keyboard is on may look pressed, and shows or hides nothing, as core/ wouldn't know. Report the tap, and draw what it opens from core/, by a class",
        });
      }
    });
  });
});
