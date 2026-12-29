import stylelint from "stylelint";
import { JOBS, jobsOf } from "../page/token_jobs.mjs";

const NAMED = /var\(\s*(--[\w-]+)/gi;

const definesAToken = ({ prop }, { source }) =>
  prop.startsWith("--") && source.input.file?.endsWith("/look/tokens.css") === true;

function wrongIn(property, token) {
  const its = JOBS.filter(({ property: wanted }) => wanted.test(property));
  const jobs = jobsOf(token);
  if (jobs.some((each) => its.includes(each)) || (jobs.length === 0 && its.length === 0)) {
    return null;
  }
  return jobs.length > 0
    ? `${token} is the token of ${jobs[0].job}, and ${property} isn't one. Give this job a token of its own in phone_page/page/src/look/tokens.css, defined from ${token} if the two must agree`
    : `${property} takes only a token of ${its[0].job}, whose name says so: ${its[0].named}. Name one for this in phone_page/page/src/look/tokens.css, defined from ${token} if the two must agree`;
}

export default stylelint.createPlugin("voicewell/token-jobs", () => (root, result) => {
  root.walkDecls((declaration) => {
    const named = definesAToken(declaration, root) ? [] : [...declaration.value.matchAll(NAMED)];
    for (const message of named.map(([, token]) => wrongIn(declaration.prop.toLowerCase(), token))) {
      if (message !== null) {
        stylelint.utils.report({ ruleName: "voicewell/token-jobs", result, node: declaration, message });
      }
    }
  });
});
