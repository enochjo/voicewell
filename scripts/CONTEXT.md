# The scripts

The commands you run by hand, and the machinery behind them. Each file says at its top what it does and why.

## You want, run

| You want to | Run |
| --- | --- |
| set up a machine to work on Voicewell | `scripts/set-up` |
| set up the outside accounts, step by step | `scripts/set-up-accounts` |
| prove every outside account is ready | `scripts/check-accounts` |
| check the code, in seconds, with no tests (every push runs this) | `scripts/check` |
| run every test, in minutes | `scripts/test` |
| run one part's tests | `uv run pytest tests/<file>` |
| read a Bench plan on the Bench | `scripts/bench <plan>` |
| remake Recorded hearings of a spoken language's Test clips on rented GPUs, so the Bench can play them | `scripts/bench remake <code>` |
| watch both sides of a run, a Hearing one beside its Recordings | `scripts/bench watch <run>` |
| have Opus label a spoken language's Test meetings' turns by meaning, once per labelling version | `scripts/bench label <code>` |
| make the Test clip set of AI Hub 464's debates, keep it on the Home shelf and record it in its language's Bench material, renting nothing | `scripts/make-test-clips` |
| make a language's Small tables and join them to its Test clip set, or its Fitting clip set, renting nothing | `scripts/make-test-clips small-table <code> [fitting]` |
| make the scorers' training examples from English's Fitting clips and their Recorded hearings, renting nothing | `scripts/make-training-examples` |
| once: file English's Recorded hearings (Home shelf and Mac) and AMI's files by language and collection, renting nothing; safe to run again | `scripts/bench file-by-language` |
| remake the scorers' learned numbers from the training examples (spec #709) | `scripts/fit-scorers` |
| try Voicewell in a browser, with nothing rented | `scripts/run-on-the-mac` |
| merge a pull request to main | `scripts/merge <pull request>` |

GitHub runs `scripts/test` on every pull request (`.github/workflows/tests.yml`); `scripts/check` runs only on the Mac.

## The machinery

Nobody runs these by hand; the commands above, Git, Claude Code or GitHub do.

| What | Run by |
| --- | --- |
| `build-phone-page` | `scripts/check`, `scripts/run-on-the-mac`, the Front desk's image |
| `what-changed` | the push gate and GitHub, to skip checks when only documents changed |
| `accounts.sh` | `scripts/check-accounts`, `scripts/set-up-accounts`, `scripts/bench` |
| `shape.py`, `deployed_image.py`, `gpu_installs_name_cuda_torch.py`, `phone_link_browser_half.py`, `watching_file_types.py`, `research_index.py`, `project_settings.py` | `scripts/check` |
| `check_runs.py` | `scripts/test` (the timed run) and `scripts/check` (its limits) |
| `slow_line_issue.py` | GitHub, after the Tests |
| `taking_turns.py`, `test-runs-take-turns.mjs` | every test run on the Mac, so two never run at once |
| `git-hooks/pre-push` | Git, before every push |
| `claude-hooks/tidy-edited-file` | Claude Code, after every file an agent edits |
