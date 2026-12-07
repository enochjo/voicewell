# Can the full checks run on GitHub's machines, and what would it cost?

Research for issue #147 (map #146), 2026-11-30. Repo facts are read from this commit's files; GitHub and Playwright facts from their own docs, fetched the same day; one measurement on the owner's Mac.

## Answer in short

- **Yes, every check can run on GitHub's standard Linux machine.** Nothing in `scripts/check` needs the Mac, a GPU, a secret, or a model download.
- **Cost: about $6–9 a month at today's pace, inside the free allowance** ($12 a month on Free, $18 on Pro), on Linux. A Mac machine on GitHub costs about ten times as much a minute and would use up the free allowance after roughly 20–25 runs.
- **Length: an estimated 7–12 minutes a run** on Linux, mostly installing PyTorch's GPU build (about 4 GB to download). Not yet measured on GitHub.
- **Blocker: on the current plan (GitHub Free), a passing run cannot be made required before a merge to main.** GitHub refuses both branch protection and rulesets on this private repository with "Upgrade to GitHub Pro or make this repository public to enable this feature." GitHub Pro, or making the repository public, unlocks it.

## The account's plan

`gh api user --jq .plan` returns nothing (the token lacks the `user` scope). The repository's own API answers instead (2026-11-30):

- `gh api repos/enochjo/voicewell/branches/main/protection` → HTTP 403, "Upgrade to GitHub Pro or make this repository public to enable this feature."
- `gh api repos/enochjo/voicewell/rulesets` → the same 403 and message.

So the account is on **GitHub Free**, and the repository is private (`gh repo view --json isPrivate` → `true`).

## What the checks need (repo facts)

`scripts/check` runs, in order: `uv lock --check`; the Phone page's lock against `package.json` (`npm ci`); ruff format and lint; mypy; import-linter; the Phone page's message types; biome; tsc; the Front desk's no-ML check; the test-shape check; the suite (pytest's three seams, then Vitest), within two minutes; the Playwright journeys in WebKit ("iPhone 15") and Chromium ("Pixel 7"), within their own two minutes (`scripts/check`, `scripts/check_tests.py`, `playwright.config.ts`).

- **No Mac needed.** The only platform branch in the code is `os.sched_getaffinity`, used on Linux and skipped elsewhere (`src/voicewell/hearing/listener/adapter.py`). Multiprocessing named its start method explicitly where it was used (`spawn` in `tests/test_bench.py`, `forkserver` in the Bench's playing of main's side, both since removed by ADR 144), so it behaved the same on Linux. The journeys' web server is `scripts/run-on-the-mac`, which only builds the page with Vite and serves on 127.0.0.1 and ::1 (`src/voicewell/startups/on_the_mac.py`); nothing in it is Mac-only despite the name. `pyproject.toml`'s `[tool.uv] environments` already lock for Linux x86_64.
- **No GPU needed; a GPU-less machine is required.** `TestStartingOnAGpu` asserts that a session refuses to start "without a working GPU", and says "The checks run on a machine with no GPU" (`tests/test_session.py`). Standard GitHub runners have no GPU (see below).
- **No model downloads.** The models load only in `GpuModels`, after the GPU check stops the program (`adapter.py`), and in the Bench's install trial, which no test runs. Tests use the Listener's fake.
- **No secrets.** Tests set `SHARED_SECRET` themselves with `monkeypatch`; RunPod, the Home shelf (`FakeHomeShelf`) and the clock are faked. The only secret GitHub holds, `FLY_API_TOKEN`, is for the deploy (`.github/workflows/deploy-front-desk.yml`) and the checks don't need it.
- **One heavy install: PyTorch's GPU build on Linux.** The tests import `torch` (`tests/test_session.py`), and on Linux `pyproject.toml` takes torch from PyTorch's CUDA 12.8 index (`[tool.uv.sources]`). Summed from `uv.lock`'s Linux x86_64 wheels: about 3.2 GB of packages, mostly NVIDIA's CUDA libraries (cudnn 707 MB, cublas 594 MB, nccl 322 MB, ...), plus the torch wheel itself, 889 MB (its Content-Length) — **about 4.1 GB to download**. On the Mac, plain PyPI's torch is used and the whole `.venv` is 1.0 GB. The CUDA build runs on a machine without a GPU; it simply reports none, which is what the test above expects.
- **Linux arm64 runners are cheaper but not usable as is**: the lock file covers only Mac arm64 and Linux x86_64 (`[tool.uv] environments`).

## GitHub's machines and prices (GitHub docs)

From [GitHub Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions):

| Plan | Included each month (private repos) | Cache storage per repo |
|---|---|---|
| GitHub Free | $12 of compute | 10 GB |
| GitHub Pro | $18 of compute | 10 GB |

- Included compute is "a monetary amount, not a fixed number of minutes". Per-minute rates: Linux 2-core x64 **$0.006**, Linux 2-core arm64 $0.005, Windows $0.010, macOS **$0.062**. So $12 buys 2,000 Linux minutes or about 190 Mac minutes; $18 buys 3,000 Linux or about 290 Mac minutes.
- Without a payment method on file, usage is **blocked** when the included amount is used up; with one, extra usage is billed, limited by any budget set. Emails go out at 90% and 100%.
- Public repositories use standard runners free. Self-hosted runners are free.

From [GitHub-hosted runners](https://docs.github.com/en/actions/reference/runners/github-hosted-runners), standard runners for private repositories: Ubuntu x64 **2 CPUs, 8 GB RAM, 14 GB SSD**; macOS arm64 (M1) 3 CPUs, 7 GB RAM, 14 GB SSD. GPU runners are only among the larger runners, for Team and Enterprise organizations.

From [GitHub's plans](https://docs.github.com/en/get-started/learning-about-github/githubs-plans): "Protected branches" is listed under GitHub Pro's (and Team's) "Advanced tools and insights in private repositories", not under Free. [About rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets) covers Team and Enterprise; for this repo, the API's own 403 names Pro as the upgrade that enables both. Pro's price was not shown on [github.com/pricing](https://github.com/pricing) when fetched; check it in the account's billing settings.

[About protected branches](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches): required status checks must pass before a merge; "strict" also requires the branch to be up to date with main. **By default the rule doesn't apply to repository admins** (the owner, and agents using the owner's token); "Do not allow bypassing the above settings" applies it to them too.

## Playwright on Linux (Playwright docs)

- [CI intro](https://playwright.dev/docs/ci-intro): the GitHub Actions example runs on `ubuntu-latest` and installs browsers with `npx playwright install --with-deps`.
- [Browsers](https://playwright.dev/docs/browsers): Playwright's WebKit is built from WebKit's sources, not branded Safari; "for the closest-to-Safari experience you should run WebKit on mac". Linux is described as the cheaper CI option.
- [CI](https://playwright.dev/docs/ci): caching browser binaries is "not recommended" (restoring takes about as long as downloading), and Linux system dependencies must be installed each run. It recommends one worker on CI.

## Speed

Measured on the owner's Mac (Apple M1, 8 cores), 2026-11-30, while another agent was also running checks (load average about 13):

- Full `scripts/check`: **174 s**, and the suite **failed its two-minute limit** in that run — the same busy-Mac failure the map describes.
- The suite alone, straight after: **102 s** (Bench seam 87 s, session seam 8.5 s, Front desk 0.2 s, Phone page 0.9 s).
- The journeys: **20.5 s**.
- Everything else (lint, types, layers, ...): about 50 s with cold caches in a fresh worktree.

Estimate for a GitHub Linux run (a judgement, not measured): setting up (checkout, uv, about 4.1 GB of Python packages, npm, Playwright's two browsers with their system packages) about 4–7 minutes; the checks themselves about 3–5 minutes. **About 7–12 minutes in all.** uv's cache can be kept between runs ([uv's GitHub guide](https://docs.astral.sh/uv/guides/integration/github/): `astral-sh/setup-uv` with `enable-cache`), within the 10 GB free cache.

## Cost at today's pace

- The repository merged 51 pull requests in the 30 days to 2026-11-30. If each pull request gets 2–3 runs, that is about 100–150 runs a month.
- **Linux:** 100–150 runs × about 10 minutes × $0.006 ≈ **$6–9 a month**: inside Free's $12 and Pro's $18.
- **macOS:** about 8 minutes × $0.062 ≈ $0.50 a run, so Free's $12 covers about 24 runs and Pro's $18 about 36; 100–150 runs would be about $50–75 a month.
- The deploy workflow already uses the same allowance, but little: 18 runs, about 29 billed minutes (about $0.18) in the same 30 days, from `gh run list`.

## Risks

- **The two-minute limits on a 2-CPU machine.** The suite took 102 s on a busy M1; a GitHub runner's cores are typically slower one for one, so the suite may run close to, or over, two minutes there. Not measured; the first real run will tell.
- **Disk space.** 14 GB SSD on the standard runner; PyTorch's CUDA build is about 4.1 GB to download and several GB installed, plus browsers. Expected to fit, but the tightest resource.
- **WebKit on Linux is further from Safari than WebKit on the Mac** (Playwright's own words). The journeys check the page's behaviour, not Safari's exact rendering, so this is a small loss.
- **Without branch protection**, a GitHub run shows red or green on a pull request but does not stop a merge.
