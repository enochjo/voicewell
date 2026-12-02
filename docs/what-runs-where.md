# What runs where

> **For the owner, to understand how a change gets to main.** Agents: this is a summary, not instructions.

## Checks

| When | Where | Started by | What runs | Time | Can it stop the change? |
|---|---|---|---|---|---|
| Every file an agent edits | Mac | Automatic (Claude hook) | Formats and lints that one file | Instant | No, it fixes what it can |
| While building | Mac | The agent | Only the one test it's working on | Seconds | No |
| Ending a ticket | Mac | The agent | **Fast checks**, plus the tests for what it touched. | Seconds to ~1.5 min | No, an early warning |
| Every `git push` | Mac | Automatic (Git hook) | **Fast checks**, no tests. A push to main is refused. Skipped when only documents changed. | ~4 s | Yes, refuses the push |
| Every push to a pull request | GitHub | Automatic | **Full checks**: the Fast checks, plus every test. A documents-only pull request passes without them. | ~4 to 5 min | Yes, shows red or green |
| Merging to main | GitHub | The agent (`scripts/merge`) | Brings the branch up to date, waits for green, merges; while Full checks are switched off, merges at once without them | 0 to 6 min | Yes, `scripts/merge` refuses red. GitHub's own merge button doesn't. |
| After a merge to main | GitHub | Automatic | Deploys the Front desk (not a check), once no session is live. Skipped when only documents changed. | Varies | No |

The **Fast checks** are: the lock files, format, lint and types (the Python's and the Phone page's), the Phone page
building, layers, the Phone link's message types, the Front desk's freedom from machine-learning libraries, and the
tests' shape.

**No check opens a browser** while the Bench is the work (ADR 151). To see the Phone page, run `scripts/run-on-the-mac`
and open it in Safari on the Mac. ADR 151 says how browser checks come back, lean, when the page is the work again.

## The Bench (scores, judged by a person)

| When | Where | Started by | What runs | Time | Can it stop the change? |
|---|---|---|---|---|---|
| Trying a change that could move a score | Mac only | The agent | **Quick look**: the first Test clip of each Scenario, the branch beside main | ~1 min | Never, a hint |
| When the agent judges a change could move a score or the GPU money the Bench spends; no pull request requires one | Mac only | The agent | **Full Bench run**: every clip, the branch compared with main's newest result; main is played too only when there is no usable one, and the Summary says why. May rent GPUs within your limits. | ~7 min, ~12 when main is played too | Never, judged by a person from its Summary in the pull request |
| Whenever you choose | GitHub | You (`gh workflow run install-trial.yml`) | **Install trial**: rents one GPU and checks the real RunPod connection and models work. Its logs are kept with the run. | ~10 min, a few cents | Never, a check you read |

The Bench's own *tests* (its money rules and scoring) are part of the Full checks on GitHub, about 2.5 of the ~4 to 5
minutes. The Bench itself never runs on GitHub. The Install trial does, only when you start it, held to your limits
($1 an hour per GPU, $5 a rental, $10 a day); a quote past them stops it before anything is rented, as no one is there
to type yes. Switch it off with `gh workflow disable install-trial.yml`, back on with `gh workflow enable install-trial.yml`.
