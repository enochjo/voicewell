# 70. The Bench, from the outside, is a fourth test seam

**Status:** Today's approach, open to change by a new ADR (ADR 61). It amends ADR 39, whose three seams become four. ADR 73 replaces the two-minute budget it names with the suite's Slow line.

Tests may enter at a fourth seam, the Bench from the outside, beside a session from the outside, the Front desk from the outside and the Phone page's pure piece (ADR 39). A test there runs the Bench's command on a tiny Test clip set the test makes for itself and puts on the Home shelf's fake, with RunPod, the Home shelf and the clock faked by their ports' fakes, and the Listener's fake standing in for the GPU listener on the GPUs the Bench rents. It reads what a person or agent would: the results file, the summary, and the state the fakes are left in, such as every GPU ended or a remade Recorded hearing kept on the Home shelf. Like the other seams, it has one test file, `tests/test_bench.py`, and a test imports from Voicewell only the Bench's interface, which offers its command and, while the Home shelf's port lives in the Bench, that port's fake, and the interfaces of the modules offering the other fakes it enters with: Renting for RunPod's, the clock for the stepped clock, and Hearing for the Listener's. The check that holds tests to their shape accepts that file and those imports, still refuses a test anywhere else, and the one check command prints the Bench's tests under their own program, grouped by feature like the others.

These tests check the Bench's behaviour, never its scores. They hold what it promises to do: refusing a stale or unmatched Recorded hearing, remaking a stale Test clip, its money rules, scoring a hand-written Transcript to the number the rules give, and reporting. Whether a score is good stays a judgment, and the Bench still never passes or fails a change (ADR 22). The Bench itself is still never run in the checks; only its tests are, inside the same two-minute budget.

The owner chose this because the Bench rents GPUs with real money, and its money rules, the Rental limit and the Day limit, always ending every GPU, and stopping a remake at its quote (ADR 45), would otherwise be checked only by hand, and a refactor would have nothing kept to show it left them alone. That is the reason ADR 39 keeps tests at all. The Bench is the third place the app is put together (ADR 51), so it has an outer edge of its own to enter at, as the Front desk and a session do.

## Considered options

- **No kept tests of the Bench.** Rejected by the owner. Its money rules would be checked only by hand, on real rentals.
- **Testing the Bench's modules from inside, such as the scorer or the staleness rule alone.** Rejected, as ADR 39 rejects tests of a module's inside: they break when the inside is reshaped while nothing the Bench promises has changed.
- **Testing the Bench through the session's seam.** Rejected. A session's seam knows nothing of Test clip sets, rentals or results files, which are what the Bench promises.

## Consequences

- One more test file, kept within the suite's two-minute budget, which is not raised for it.
- On rented GPUs the Bench's tests hear with the Listener's fake, a short script of who says what; a test doesn't write out the models' answers by hand (ADR 39).
