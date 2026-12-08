# What keeping the Intestines costs a Bench run

**Conclusion: keeping every Test clip's Intestines adds about 2.6% to a Quick look: 175.5 s on average kept, 171.0 s without. Too little to be worth an option, so `--no-intestines` was removed (ADR 160).**

Ticket #643 of spec #639, measured in pull request #645 before the option was removed. Every run was `scripts/bench` (a Quick look, replaying saved hearings, no GPU) on the Mac, one after another, alternating kept and without. The time is each results file's `took_seconds`.

| Run | Intestines | took_seconds | Results folder |
|---|---|---|---|
| 1 | kept | 180.0 s | bench/runs/2026-12-08-141434-ticket-643 |
| 2 | without (`--no-intestines`) | 174.8 s | bench/runs/2026-12-08-141755-ticket-643 |
| 3 | kept | 176.3 s | bench/runs/2026-12-08-142056-ticket-643 |
| 4 | without (`--no-intestines`) | 167.1 s | bench/runs/2026-12-08-142400-ticket-643 |
| 5 | kept | 170.1 s | bench/runs/2026-12-08-142702-ticket-643 |

Averages: kept 175.5 s (3 runs), without 171.0 s (2 runs), a difference of about 2.6%. Run 1 was the first, cold run; leaving it out, kept averages 173.2 s, about 1.3% over without. Runs vary by a few seconds either way, so the difference is within what one run to the next shows.

Keeping the Intestines moved no score: the results files before and after the option's removal match in every Scenario's Measures.
