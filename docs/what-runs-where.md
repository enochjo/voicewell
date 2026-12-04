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
| Before and after a change that could move a score, to compare the two | Mac only | The agent | **Quick look**, `scripts/bench`: the first 3 Test clips of each Scenario, played by this checkout's code, one clip at a time | a few minutes | Never |
| Checking a promising change more widely | Mac only | The agent | **Full run**, `scripts/bench --full`: the first 10 Test clips of each Scenario | longer, 70 clips against 21 | Never, judged by a person from the before and after in the pull request |
| A Bench run stopped because Recorded hearings are missing | One rented GPU | The agent | **Remaking Recorded hearings**, `scripts/bench remake-hearings`: one GPU at a time, at $1 an hour or less, ended after an hour at most | up to an hour | Never |

Each Bench run writes one results file; the agent compares two runs by reading their files. A Bench run never rents.
The Bench's own *tests* (its money rules and scoring) are part of the Full checks on GitHub. The Bench itself never runs
on GitHub. Remaking Recorded hearings is the one use of the real RunPod connection and the real models.

Word statistics (ADR 122) adds to every install, on GitHub and on each rented GPU: its library, KenLM, is built from
source (about half a minute, and it needs a C++ compiler), and the first program on a machine to load the Transcript
downloads the 13.7 MB word list from openslr.org into `~/.cache/voicewell/`, so that site must be reachable then.
