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
| run one seam's tests | `uv run pytest tests/<file>` |
| read the Diarization benchmark: who spoke when in all four Conditions, played once by the working copy and compared with its last kept run, translating nothing | `scripts/bench diarization` |
| read the Translation benchmark in one Translation direction, such as `eng_Latn→kor_Hang`: all four Conditions, played once by the working copy and compared with its last kept run in that direction | `scripts/bench translation <from>→<to>` |
| make the Stored model outputs of a spoken language's Test set, and with `training` its Training set, on rented GPUs, so the Benchmark can play them | `scripts/bench make-stored-model-outputs <code> [training]` |
| view a run beside its Recordings and the last run it is compared with | `scripts/bench view <run>` |
| make English's Test set for the Diarization benchmark, 5 one-speaker and 5 two-speaker Clips heard by 2 Phones in the ordinary simulated room, renting nothing | `scripts/make-clips` |
| make the scorers' training examples from English's Training set and its Stored model outputs, renting nothing | `scripts/make-training-examples` |
| fit the scorers' learned numbers again from the training examples (spec #709) | `scripts/fit-scorers` |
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
| `shape.py`, `deployed_image.py`, `gpu_installs_name_cuda_torch.py`, `phone_link_browser_half.py`, `viewer_file_types.py`, `research_index.py`, `project_settings.py` | `scripts/check` |
| `check_runs.py` | `scripts/test` (the timed run) and `scripts/check` (its limits) |
| `time_budget_issue.py` | GitHub, after the Tests |
| `taking_turns.py`, `test-runs-take-turns.mjs` | every test run on the Mac, so two never run at once |
| `git-hooks/pre-push` | Git, before every push |
| `claude-hooks/tidy-edited-file` | Claude Code, after every file an agent edits |
