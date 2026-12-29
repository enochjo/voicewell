import stylelint from "stylelint";
import { wrongIn } from "./style_jobs.mjs";

const NAMED = /var\(\s*(--[\w-]+)/gi;

const definesAToken = ({ prop }, { source }) =>
  prop.startsWith("--") && source.input.file?.endsWith("/look/tokens.css") === true;

export default stylelint.createPlugin("voicewell/token-jobs", () => (root, result) => {
  root.walkDecls((declaration) => {
    const named = definesAToken(declaration, root) ? [] : [...declaration.value.matchAll(NAMED)];
    for (const message of named.map(([, token]) =>
      wrongIn({ property: declaration.prop.toLowerCase(), value: declaration.value }, token),
    )) {
      if (message !== null) {
        stylelint.utils.report({ ruleName: "voicewell/token-jobs", result, node: declaration, message });
      }
    }
  });
});
