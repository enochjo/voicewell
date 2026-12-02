# Keeping a test suite fast without a hard time limit

**Conclusion: established tools and large projects do not fail a whole suite for being slow on one run. Their hard time limits are generous safety nets for hung tests, set per test or per test file, several times the usual time. Speed is kept by reporting: every major runner prints the slowest tests on each run, and CI services show the slowest tests and their trend across the last runs. Projects that run tests side by side on one machine stop them overloading it by declaring how much each test needs, or by running heavy ones alone. Measuring CPU time instead of clock time resists a busy machine much better but not fully (in a test here, 4 times longer on the clock but only 1.4 times more CPU time), and it misses waiting, which is one of the ways suites quietly grow. Nothing found replaces a hard budget with a single mechanism that both ignores load and stops quiet growth; the common answer is a generous hard limit plus a warning or report at a tighter level.**

Issue #148, researched 30 November 2026, for map #146. Primary sources only: official tool documentation and source, Google's own publications, and one measurement on the owner's Mac. **[Inference]** marks conclusions drawn for Voicewell that no source states.

## Where Voicewell is today

- `scripts/check_tests.py` times the suite with `time.monotonic()`, the wall clock, from before pytest starts to after Vitest ends. It hands each test runner a timeout of whatever is left of 120 seconds, and a run that overruns fails with "Prune it; the budget is never raised (ADR 150)". The journeys have their own 120-second limit, measured the same way, and are stopped with Ctrl-C when they overrun.
- After a passing run it saves each seam's seconds to `.check-timings.json`, overwritten each time, for the Module map. Nothing keeps earlier runs.
- ADR 150 says the budget is "the decision, not a tuning": it exists so the suite stays cheap to run on every change, and so pruning happens before the suite grows large.
- The trip in map #146: several agents ran the suite at once on one Mac, and a re-run passed. On a wall clock, the time a run takes depends on everything else the machine is doing.

## What the tools do with time limits

| Tool | Hard limit by default | What the limit is for |
|---|---|---|
| pytest | none | `pytest --durations=10 --durations-min=1.0` lists the slowest tests; it reports, never fails ([pytest docs, "Profiling test execution duration"](https://docs.pytest.org/en/stable/how-to/usage.html)) |
| pytest-timeout (plugin) | none until set | "designed to catch excessively long test durations like deadlocked or hanging tests, it is not designed for precise timings or performance regressions … timeouts being a last resort, not an expected failure mode" ([README](https://github.com/pytest-dev/pytest-timeout/blob/main/README.rst)) |
| Vitest | 5 s per test | `slowTestThreshold`, default 300 ms: a test over it is "considered slow and reported as such in the results" ([Vitest docs](https://vitest.dev/config/slowtestthreshold)) |
| Jest | 5 s per test | `slowTestThreshold`, default 5 s, "considered as slow and reported as such in the results" ([Jest docs](https://jestjs.io/docs/configuration)) |
| Playwright | 30 s per test, 5 s per assertion; **no** whole-run limit | `globalTimeout` is off by default, and is there because "This prevents excess resource usage when everything went wrong" ([Playwright, Timeouts](https://playwright.dev/docs/test-timeouts)). `reportSlowTests` lists up to 5 test files slower than 5 minutes ([TestConfig](https://playwright.dev/docs/api/class-testconfig)). `test.slow()` gives one test "triple the default timeout" ([Test](https://playwright.dev/docs/api/class-test#test-slow)) |
| Bazel (Google's build tool, open source) | 60 s / 300 s / 900 s / 3600 s per test, by its declared size | "set your timeout as tight as you can without incurring any flakiness"; an over-generous timeout is not penalised, but `--test_verbose_timeout_warnings` "will show the tests whose specified size is too big" ([Test encyclopedia](https://bazel.build/reference/test-encyclopedia)) |
| GitLab (its own test suite) | none stated | a backend test file "that averages more than 5 minutes on the default branch is slow", judged on the average, not one run ([GitLab, Unhealthy tests](https://docs.gitlab.com/development/testing_guide/unhealthy_tests/)) |

Pattern: hard limits exist to catch something hung, and are set far above normal. Slowness is reported, at a tighter level, and slowness that matters is judged on an average over runs.

## The alternatives, one by one

### 1. Warn instead of fail (a soft limit), often beside a generous hard one

- **What it is.** Above a soft level the run passes but prints a warning; only a much higher hard level fails. Every runner above ships the soft part (pytest's `--durations`, Vitest's and Jest's `slowTestThreshold`, Playwright's `reportSlowTests`, Bazel's timeout warnings), and the hard part is the per-test timeout.
- **Under load.** The warning can fire falsely, but it costs nothing: nobody is blocked and nobody is pushed to delete a test. The hard level, if several times the usual time, trips only when something has hung.
- **Stops quiet growth?** Only if someone acts on the warning. [Inference: an agent that sees a warning and is not told what to do will usually carry on. In Voicewell, the warning would need a reader: the owner, the Module map, or the regular test audit the map already has in "Not yet specified".]
- **Common practice.** Yes; this is the default shape of every tool listed.

### 2. CPU time instead of wall-clock time

- **What it is.** Count the processor time the test programs actually used, not the time on the clock. Python offers this for its own process (`time.process_time()`, "the sum of the system and user CPU time of the current process. It does not include time elapsed during sleep", [Python, `time`](https://docs.python.org/3/library/time.html)) and for child processes (`resource.getrusage(RUSAGE_CHILDREN)`, `os.times()`, `os.wait4()`, below).
- **Under load.** Much steadier than the clock, but not steady. Measured on the owner's Mac (8 cores), running the same Python loop as a child process, with N other processes each using a full core:

  | Other processes busy | Wall clock | CPU time |
  |---|---|---|
  | 0 | 4.6 s | 4.2–4.4 s |
  | 8 (one per core) | 8.7 s | 4.9 s |
  | 16 (two per core) | 18.2 s | 5.9 s |

  The clock time went up 4 times; the CPU time went up about 1.4 times. [Inference: CPU time still grows under load because a busy chip runs each program slower per second it gets (shared caches, a crowded chip running at lower speed, and on Apple chips being placed on the slower efficiency cores), so a CPU-time limit with little headroom could still trip on a very busy Mac, only much less often.]
- **Stops quiet growth?** Partly. It catches a suite that does more computing. It misses a suite that waits more: a test that sleeps, polls, waits on a timeout or waits on a browser to paint uses little CPU. Google's book names waiting as a cause of slow suites: "Tests can also become slow due to unnecessary speed limits introduced by functions like sleep() and setTimeout()" ([Software Engineering at Google, ch. 11](https://abseil.io/resources/swe-book/html/ch11.html)). [Inference: the journeys, which mostly wait on browsers and programs, are where a CPU budget would see least of the time a person waits.]
- **Also changes the number.** Runners that use several cores add their cores' time together: Playwright runs files in parallel on "half of the number of logical CPU cores" by default ([TestConfig](https://playwright.dev/docs/api/class-testconfig)). A CPU budget is therefore a different, larger number than two minutes on the clock, and would need choosing afresh rather than reusing 120.
- **Common practice.** No, not as a pass/fail limit for test suites. None of the tools above offers one; all their limits are clock time. [Inference: CPU time is common for measuring programs (profilers, benchmarks), not for budgeting tests.]

#### Measuring CPU time across child processes

The suite runs pytest and Vitest as child processes, and the journeys run Playwright, which starts browsers and the programs under test. So the parent must count its children's and grandchildren's time.

- `resource.getrusage(RUSAGE_CHILDREN)` counts "child processes of the calling process which have been terminated and waited for" ([Python, `resource`](https://docs.python.org/3/library/resource.html)). It "will include the resources used by grandchildren, and further removed descendants, if all of the intervening descendants waited on their terminated children" ([Linux `getrusage(2)`](https://man7.org/linux/man-pages/man2/getrusage.2.html); Python's `os.times()` gives the same totals as `children_user` and `children_system`, and `os.wait4()` gives one child's, [Python `os` docs](https://github.com/python/cpython/blob/main/Doc/library/os.rst)).
- Checked on the Mac: a grandchild reached through a shell that waited for it was counted in full (4.5 s of 4.5 s). A grandchild that outlived the shell that started it was **not counted at all** (0.01 s).
- So the count is only right when every layer waits for what it started. [Inference: a normal pass or failure of pytest, Vitest and Playwright should be counted, since Node and Python both collect their finished children. Two cases would go missing: the journeys' overrun path, which kills the whole process group with SIGKILL after 30 seconds, leaving browsers and programs to be collected by the system instead; and anything a test leaves running in the background. A count read before the children end (for example while a time limit is running) sees nothing yet; the number exists only after they finish, so a CPU limit cannot stop a run in the middle the way the clock limit does now.]
- `time.process_time()` alone would count only `check_tests.py`'s own Python, almost nothing; it does not include children.

### 3. Per-test time limits

- **What it is.** Each test has its own limit (pytest-timeout, Vitest's and Jest's 5 s, Playwright's 30 s, Bazel's limit by size).
- **Under load.** Same weakness as the whole-suite clock limit, but projects set these generously, as hang detectors (pytest-timeout says so outright, above). Bazel's limits are 60 seconds even for its smallest tests.
- **Stops quiet growth?** It stops one test getting slow. It does not stop many fast tests piling up, which is the growth ADR 150 worries about ("small fast tests still piled up under a time budget alone"). [Inference.]
- **Common practice.** Yes, as a safety net for hangs; not as a speed budget.

### 4. Slow-test reports on every run

- **What it is.** The run prints the slowest tests and their times, pass or fail (pytest `--durations`, Vitest/Jest slow-test marks, Playwright `reportSlowTests`). Voicewell already saves each seam's time to `.check-timings.json`.
- **Under load.** Numbers swell with the machine, but nothing fails, so nobody is pushed to delete a good test.
- **Stops quiet growth?** Not by itself. It tells whoever looks where the time goes, which makes pruning cheap when it is needed.
- **Common practice.** Yes, in every major runner.

### 5. Trends over many runs

- **What it is.** Keep each run's times and look at them over weeks. CircleCI's Test Insights lists "the 100 tests with the longest run times in their most recent pipeline executions" and summarises "your most recent 100 runs" ([CircleCI, Test Insights](https://circleci.com/docs/guides/insights/insights-tests/)). Buildkite's Test Engine aims to "Surface the slowest and least reliable tests in each suite" and "Monitor test performance, reliability, and ownership over time" ([Buildkite Test Engine](https://buildkite.com/docs/test-engine)). GitLab calls a test file slow by its average on the main branch, not by one run ([GitLab](https://docs.gitlab.com/development/testing_guide/unhealthy_tests/)).
- **Under load.** The most resistant option. One busy run is a blip; an average, or better the fastest of the last several runs, only rises when the suite really grew. [Inference: the fastest recent run is a fair measure of the suite's own size, since load can only slow a run down, never speed it up.]
- **Stops quiet growth?** Yes, if the trend is checked against a line and someone is told when it crosses. It also shows growth early, before any limit.
- **Common practice.** Yes, in hosted CI services (paid features there). [Inference: for Voicewell, it would mean keeping a short history in `.check-timings.json` instead of only the last run; GitHub runs nothing on pull requests today, so no hosted service sees the runs.]

### 6. Quarantine

- **What it is.** A test that fails unreliably is taken off the must-pass path and a bug is filed. Google: "A tool that monitors the flakiness of tests and if the flakiness is too high, it automatically quarantines the test. Quarantining removes the test from the critical path and files a bug", with the warning that it "could easily mask a real race condition" ([Google Testing Blog, 2016](https://testing.googleblog.com/2016/05/flaky-tests-at-google-and-how-we.html)). GitLab quarantines "When a flaky test is blocking development" ([GitLab](https://docs.gitlab.com/development/testing_guide/unhealthy_tests/)); Buildkite offers to "Detect and quarantine flaky tests so they stop blocking builds".
- **Under load.** Not about load. It is for single tests that pass and fail on the same code. Google measured that about 1.5% of all its test runs give such results, that "Almost 16% of our tests have some level of flakiness", and that "the larger the test (as measured by binary size, RAM use, or number of libraries built), the more likely it is to be flaky", with browser (WebDriver) and Android-emulator tests among the flakier kinds ([Google Testing Blog, 2016](https://testing.googleblog.com/2016/05/flaky-tests-at-google-and-how-we.html); [2017](https://testing.googleblog.com/2017/04/where-do-our-flaky-tests-come-from.html)). The 2017 author believes "much of the flakiness in these tests comes from absolute timing (you expect something to complete in XX time and it doesn't)".
- **Stops quiet growth?** No; it is a different problem. [Inference: the two-minute trip is the whole-suite version of Google's "absolute timing" flake, so the lesson carries over even if quarantine itself does not: a check that depends on the clock will fail on a busy machine.]
- **Common practice.** Yes, at large scale, with an owner for each quarantined test. Related, and also common: rerun before declaring failure (Bazel's `flaky` attribute "executes the test up to three times, marking it as failed only if it fails each time", [Bazel common definitions](https://bazel.build/reference/be/common-definitions); Google's re-run options in the 2016 post). Google's book cautions that "rerunning a test is only delaying the need to address the root cause" ([ch. 11](https://abseil.io/resources/swe-book/html/ch11.html)).

### 7. Running heavy suites one at a time

- **What it is.** Do not let heavy runs overlap on one machine. Bazel reserves resources per test by its size (at least one core each, plus an assumed amount of memory) and schedules only as many as fit; a test tagged `exclusive` runs "ensuring that no other tests are running at the same time" ([Bazel common definitions](https://bazel.build/reference/be/common-definitions)). GitHub Actions' concurrency groups allow "at most one running job or workflow in a concurrency group at any time", others waiting ([GitHub docs](https://docs.github.com/en/actions/writing-workflows/choosing-what-your-workflow-does/control-the-concurrency-of-workflows-and-jobs)).
- **Under load.** It removes the cause instead of tolerating it: each run gets the machine to itself, so its wall-clock time means what it used to. The cost is waiting: with several agents finishing at once, each waits for the ones before it. [Inference: it does not protect against load from things that are not test runs, such as the Bench or a browser the owner is using, so it works best paired with headroom or a soft limit.]
- **Stops quiet growth?** Yes, indirectly: it keeps the existing two-minute clock budget meaningful, so the budget keeps doing its job.
- **Common practice.** Yes. Build systems and CI services all limit how many runs share a machine. [Inference: on a single Mac, the simple form is a lock file that a check run waits on; the map's "Full-check runs taking turns" note is this option.]

## How they compare

| Option | Busy Mac causes a false failure? | Stops quiet growth? | Common practice? |
|---|---|---|---|
| Hard wall-clock budget (today) | Yes | Yes | No, not for a whole suite on a shared machine |
| Soft warning + generous hard limit | Only if far over (a hang) | Only if someone reads the warning | Yes |
| CPU-time budget | Rarely, needs headroom | Catches more work, misses more waiting | No |
| Per-test limits | Only if far over | No (doesn't see many small tests) | Yes, as hang detection |
| Slow-test report each run | Never fails | Not alone | Yes |
| Trend over runs (fastest or average) | Rarely; one busy run is a blip | Yes, with a line and a reader | Yes, in CI services |
| Quarantine / rerun | Hides it | No | Yes, for flaky tests |
| One heavy run at a time | Only from non-test load | Yes, keeps the budget meaningful | Yes |

**[Inference: for Voicewell, judgement calls, not common practice.]** The options combine well. Running full checks one at a time keeps a clock budget honest; a soft line at two minutes keeps telling agents when the suite is near its size without making them delete tests on one busy run; a hard limit well above it catches hangs; and a short history of runs, judged by the fastest recent run, is what decides whether the suite truly outgrew its budget and needs pruning. A rerun of a failed-for-time run before failing is the cheapest single change but, as Google's book warns, only delays the cause.
