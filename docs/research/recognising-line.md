# Where to set the Recognising line

**Conclusion: the Recognising line is 0.50, the owner's pick from three full Bench runs. It names more voices right than 0.42 and far fewer wrong, while 0.80 names almost no one. The 0.5% Named wrong target isn't met at any line tried.**

Measured for issue #485, 4 December 2026, by full Bench runs. This note keeps what the setting's comment used to say.

## What was measured

| Recognising line | Named right | Named wrong | Run in `bench/runs/` |
|---|---|---|---|
| 0.42 | 50.2% | 29.9% | `2026-12-04-060937-tune485-line042` |
| 0.50 | 54.8% | 14.4% | `2026-12-04-061017-tune485-line050` |
| 0.80 | 11.5% | 8.1% | `2026-12-04-073458-tune485-line080` |

## Why the Named wrong target isn't met

Named wrong also counts the words that hearing credited to a voice that isn't their speaker's, once that voice is named. So Named wrong can't fall far while anyone is named, whatever the line.

## The Bench's two known biases

They pull opposite ways:

- A run's Group is bigger than a real one, so there are more people to mistake someone for.
- Its returning speech is from the same day, so a voice changes less than it would between real sessions.
