# 100. Voicewell is judged by the right words from the right person, within limits on delay, steadiness and cost

**Status:** Fixed by the owner (ADR 101).

**Absorbs:** ADR 76, whole. ADR 76 had replaced ADR 60, which is not in force and is left to git history.

Voicewell is for small groups who meet in one room, such as a church ministry, where not everyone shares a language. Everyone puts their Phone on the table, and each person follows what is said, and who said it, in the language they choose.

**The reader we design for** doesn't know the speaker's language and reads every word, in a live translation that unfolds and corrects itself as the words do. Readers who know the language and mostly listen are served too, but where their needs differ, this reader wins. No deaf readers are expected.

## The goal

**The right words, from the right person**, pushed as far as it will go. It is one score: a word counts as right only if it was what was said and is credited to whoever said it. It is judged on the Saved lines, the lasting record.

## The limits

A design that breaks a limit is out, however good its words. Speed and steadiness are judged on what a reader sees moment by moment, Live lines included, since that is where they show.

| Limit | Hearing, in the spoken language | The reader, in their own language | Source |
|---|---|---|---|
| **First shown** | 1 s after it is spoken | 3 s | Hearing: the target of the old ADR 60. Reader: Ofcom's code for live subtitles, "no more than 3 seconds" |
| **Final** | 3 s after it is spoken | 5 s | Hearing: Ofcom's 3 seconds, for captions in the spoken language. Reader: students could not take part in discussion past 5 seconds (Glasser et al. 2019, as cited); Google's live translation reached final words in 4.1 s |
| **Erasure** | under 0.2 | (set with translation) | Google's re-translation papers (Arivazhagan et al. 2020) call under 0.2 "low revision" |
| **Cost** | a room of 10 Phones on one rented GPU at no more than $1 an hour to the Host, with room left on it for translation | | The owner's choice. A design costing up to $2 an hour is put to the owner, with its Bench scores beside today's at $1, and the owner decides |
| **Room** | 10 Phones | | The owner's choice. More is welcome, but never at the cost of the words |

Translation gets what is left between the two columns: 2 s for its first shown words and 2 s for its final ones. The sources are in `docs/research/what-live-caption-readers-value.md` and `docs/research/changing-text-already-shown.md`.

Each limit is a line a design must stay within. Whether it does is recorded only in the research note that measures it, never copied here.

**Reported, not limited:** how often a speaker's name changes after a reader has seen it, and how long until it stops changing. No study measures what a wrongly credited or relabelled line costs a reader, so there is nothing to set a limit from. A name changes only on clearly stronger evidence, and two voices are kept apart when unsure.

## Languages

In order of importance: English, Korean, Khmer, Mandarin Chinese, Russian, Ukrainian, Japanese, Arabic, Farsi and Spanish, and perhaps more later. Hearing is measured in English first; Korean is measured when translation is built; the rest are added once the whole app works.

Whatever way of hearing the app uses must let the Bench replay what the models heard (Recorded hearings), so trying a setting costs seconds, not a GPU rental (ADRs 120 and 140).

We chose this because the research found that readers value the right words and the right person together, that delay matters about as much as errors and past about 5 seconds a conversation breaks, and that cost decides whether a group can use captions at all rather than being something a reader trades against quality. A strict ranking lets a slower design win on a sliver of better words; limits don't.

## Considered options

- **The old ADR 60's strict ranking: the right words, then speed, then cost.** Rejected. Speed counted only once the words could get no better, so it could keep slipping for a small gain in words.
- **Right words and right person as two separate scores.** Rejected. Readers value them together, US caption rules count who said it as part of accuracy, and two scores would need a weighting nobody can source.
- **Judging only the Saved lines.** Rejected. Delay and text that jumps around show only in what the reader sees over time.
- **6 seconds to final words for the reader.** Rejected for 5, which a study backs.
- **A fixed improvement that justifies paying $2 an hour.** Rejected. No source sets one, so the owner judges each case.
- **Building translation inside the same milestone as hearing.** Rejected. Nobody has written correct translations of the Bench's recordings, so translation can't be scored yet, and the riskiest milestone would wait on it. Hearing's limits leave translation its share instead.

## Consequences

- The Bench's speed, shown beside the headline and measured only on Saved lines (ADR 142), becomes these limits, measured on what the reader sees, Live lines included. How the Bench measures them is open.
- A Bubble, which translates finished Saved lines, doesn't fit a translation that unfolds with the Live line. Translation and Bubbles need rethinking, as their own milestone.
- Saved lines today show 2.5 to 3.2 s after the speaker's last word (`docs/research/phone-ladder.md`), at the edge of hearing's 3 s limit.
