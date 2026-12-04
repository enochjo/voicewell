# Where to set the Updating line: how alike strangers' pooled voices are

**Conclusion: set the Updating line at 0.63. Two different people's pooled voices are at least that alike about 1 time in 1,000 (0.103% of 120,841 comparisons). That is above the Recognising line (0.50), so it stands as measured. A voice recognised by sound then refreshes its Remembered voice only when it clearly sounds like it. The price is that most real returns don't refresh: the same person's pooled voices in two different clips are a median 0.60 alike, and only 41.5% of those comparisons reach 0.63. Someone naming a voice still refreshes it at any likeness, so a Remembered voice keeps growing anyway. Redo this study only if the voiceprint model changes.**

Measured for issue #486 of spec #470, 4 December 2026, on the Mac with throwaway scripts that are not kept. No GPU was rented and no Bench run was made.

## What was measured

- **Clips.** The 70 clips of a full run: the first 10 Test clips of each of the 7 Scenarios in Test clip set `6ba4805a…`, each replayed from its Recorded hearing (the same hearings a full run plays). They hold 128 different AMI people.
- **Turns.** Each clip was replayed through today's session code, with an empty Group. Every turn the Transcript credited to a Temporary voice was written down: its time and the voiceprint it was credited with. These are the turns a real session pools.
- **Whose turn.** Each turn was given to the Answer-key person whose words fill most of it, by time. Turns with no Answer-key word in them were left out.
- **Pooled voices.** For each person in each clip, their turns' voiceprints were pooled the way the Transcript pools a voice: each scaled to a length of 1, then summed, then scaled to a length of 1 (the code's own functions). That gives 494 pooled voices, a median of 27 turns each. This is each person's voice as it would be if hearing credited every one of their turns to them, so it is a little cleaner than a real Temporary voice. **[inferred]**
- **Strangers.** Every two pooled voices of different AMI speaker ids, in the same clip or in different clips: 120,841 comparisons. Likeness is the cosine similarity the code uses, from -1 to 1.
- **The same person.** Every two pooled voices with the same speaker id, from different clips: 930 comparisons. Shown for context; they don't set the line.
- **The line.** The likeness that 1 in 1,000 strangers' comparisons reach (the 99.9th percentile), never below the Recognising line.

## Results

### Strangers

| | Comparisons | Median likeness | Line passed by 1 in 1,000 | Share at or above 0.63 |
|---|---|---|---|---|
| **All strangers** | **120,841** | **0.21** | **0.631** | **0.103%** |
| Strangers in different clips | 119,272 | 0.21 | 0.626 | 0.095% |
| Strangers in the same clip | 1,569 | 0.23 | 0.694 | 0.701% |

Share of strangers' comparisons at or above each line:

| Line | 0.42 | 0.50 (Recognising) | 0.55 | 0.60 | **0.63** |
|---|---|---|---|---|---|
| Strangers | 5.9% | 1.7% | 0.64% | 0.20% | **0.10%** |
| The same person, different clips | 75.9% | 65.6% | 57.0% | 49.0% | **41.5%** |

The 124 strangers' comparisons at or above 0.63 come from 111 different pairs of people, so no handful of look-alikes carries the figure.

### Leaving out voices pooled from few turns

| Fewest turns a voice is pooled from | Pooled voices | Line passed by 1 in 1,000 | The same person: median / share at or above the line |
|---|---|---|---|
| 1 | 494 | 0.631 | 0.60 / 41.5% |
| 3 | 478 | 0.633 | 0.61 / 44.7% |
| 5 | 457 | 0.636 | 0.62 / 46.4% |

The line hardly moves, so 0.63 holds whether or not short voices are counted.

## What it means

- **A wrong match rarely refreshes.** Among voices at least as alike as the Recognising line (0.50), about 1 in 16 strangers' comparisons also reaches 0.63. So a voice recognised as the wrong person seldom changes who that Remembered voice sounds like. **[inferred]**
- **Strangers at one table sound more alike.** Two people in the same clip share a room and Phones, and 0.7% of their comparisons pass 0.63. In a real Group the same people meet in the same room, so this is the case that matters most for one Group. It is only 1,569 comparisons, too few to set the line on. **[inferred]**
- **Most returns don't refresh by sound.** The median return is just under the line. That is the trade the spec chose: a Remembered voice changes slowly but rarely goes wrong.

## Limits of this measurement

- English AMI speech only, in simulated rooms. Returning speech is from the same meeting day, so the same person's voices are likely more alike here than between weekly sessions.
- Pooled voices are built from true speaker turns, not from the Temporary voices hearing made, so crediting mistakes are left out.
- A refresh compares a voice with a Remembered voice that is itself half earlier sessions' speech; here two single clips' voices are compared.
