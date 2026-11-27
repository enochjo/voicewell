# 38. The Phone's browser page is the product, built with React and TypeScript

**Status:** Fixed by the owner: the Phone page is React and TypeScript in the browser. The rest is today's approach, open to change by a new ADR (ADR 61).

What runs on a Phone is a page in its browser, and that page is the product, not a test tool waiting for a native app. The Phone page is written in React with TypeScript and built into plain browser files once, while the Front desk's image is built, on a builder that has Node. The Front desk serves those files (ADR 54). Node never runs in the Front desk or on a GPU, and a GPU serves no pages, so its software stays RunPod's template plus the app's own (ADR 35). The page still draws only what the Session app sends it (ADR 2).

We chose this because no native app is coming. The earlier build's page was plain JavaScript with no build step, chosen for a page a native app would replace. A page kept for years, written mostly by agents, needs a checker that finds mistakes while it is written and one well-known structure that every new part follows.

## Considered options

- **Staying plain JavaScript.** Rejected. Nothing checks the page before it runs, and hand-built UI has no shared structure to follow.
- **TypeScript with no framework.** Rejected. It adds the checker but leaves every part of the page built by hand in its own way, so agents still have no one structure to follow.
- **A native app.** Rejected. The browser page already reaches every Phone with nothing to install, and a second product would double the work for features the page already serves.
- **A GPU serving the built page.** Replaced by ADR 54. It needed a check that the page a GPU served was no older than the code beside it; a page built once with the Front desk's image can't be stale.

## Consequences

- The Bench scores the session's ended view, the same Bubbles the Session app sends a Phone arriving after the end, so a reading it scores is the one a Phone shows.
