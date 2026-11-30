# What runs where

> **For the owner, to understand how a change gets to main.** Agents: this is a summary, not instructions.

## Checks

| When | Where | Started by | What runs | Time | Can it stop the change? |
|---|---|---|---|---|---|
| Every file an agent edits | Mac | Automatic (Claude hook) | Formats and lints that one file | Instant | No, it fixes what it can |
| While building | Mac | The agent | Only the one test it's working on | Seconds | No |
| Ending a ticket | Mac | The agent | **Fast checks**, plus the tests for what it touched. The journeys too, unless only the Bench and documents changed. | Seconds to ~1.5 min | No, an early warning |
| Every `git push` | Mac | Automatic (Git hook) | **Fast checks**, no tests. A push to main is refused. Skipped when only documents changed. | ~4 s | Yes, refuses the push |
| Every push to a pull request | GitHub | Automatic | **Full checks**: the Fast checks, plus every test and the Phone page journeys. A documents-only pull request passes without them. A pull request that changes only the Bench and documents skips the journeys and their browser install. | ~5 to 6 min; ~1 min less without the journeys | Yes, shows red or green |
| Merging to main | GitHub | The agent (`scripts/merge`) | Brings the branch up to date, waits for green, merges | 0 to 6 min | Yes, `scripts/merge` refuses red. GitHub's own merge button doesn't. |
| After a merge to main | GitHub | Automatic | Deploys the Front desk (not a check), once no session is live. Skipped when only documents changed. | Varies | No |

The **Fast checks** are: the lock files, format, lint and types (the Python's and the Phone page's), layers, the Phone
link's message types, the Front desk's freedom from machine-learning libraries, and the tests' shape.

The **journeys** tap through the Phone page the way a person would, in Safari's engine on an iPhone's screen and in
Chrome's on an Android phone's screen. They're skipped only when the change can't reach the page: the Bench and
documents (ADR 74). Anything else, including a new folder, runs them.

## The Bench (scores, judged by a person)

| When | Where | Started by | What runs | Time | Can it stop the change? |
|---|---|---|---|---|---|
| Trying a change that could move a score | Mac only | The agent | **Quick look**: the first Test clip of each Scenario, the branch beside main | ~1 min | Never, a hint |
| Before a pull request that could move a score | Mac only | The agent | **Full Bench run**: every clip, the branch beside main. May rent GPUs within your limits. | ~7 to 12 min | Never, judged by a person |

The Bench's own *tests* (its money rules and scoring) are part of the Full checks on GitHub, about 2.5 of the ~6
minutes. The Bench itself never runs on GitHub.
