# 100. Voicewell is judged by the right words from the right person, within limits on delay, steadiness and cost

**Status:** Fixed by the owner (ADR 101). Amended by the owner on 4 December 2026 for live translation through Claude Haiku ([Map #452](https://github.com/enochjo/voicewell/issues/452), [spec #470](https://github.com/enochjo/voicewell/issues/470)): hearing is English only for now, translation's Erasure limit, and the Cost row.

**Absorbs:** ADR 76, whole. ADR 76 had replaced ADR 60, which is not in force and is left to git history.

Voicewell is for small groups who meet in one room, such as a church ministry, where not everyone shares a language. Everyone puts their Phone on the table, and each person follows what is said, and who said it, in the language they choose.

**The reader we design for** doesn't know the speaker's language and reads every word, in a live translation that unfolds and corrects itself as the words do. Readers who know the language and mostly listen are served too, but where their needs differ, this reader wins. No deaf readers are expected.

## The goal

**The right words, from the right person**, pushed as far as it will go. It is one score: a word counts as right only if it was what was said and is credited to whoever said it. It is judged on the Saved lines, the lasting record.

**The next milestone** (the owner, 4 December 2026): the Typical table's Bench headline under 40% of words wrong. It was about 63% then. It is a goal to aim at, not a limit, and tightens once met.

## The limits

A design that breaks a limit is out, however good its words. Speed and steadiness are judged on what a reader sees moment by moment, Live lines included, since that is where they show.

| Limit | Hearing, in the spoken language | The reader, in their own language | Source |
|---|---|---|---|
| **First shown** | 1 s after it is spoken | 3 s | Hearing: the target of the old ADR 60. Reader: Ofcom's code for live subtitles, "no more than 3 seconds" |
| **Final** | 3 s after it is spoken | 5 s | Hearing: Ofcom's 3 seconds, for captions in the spoken language. Reader: students could not take part in discussion past 5 seconds (Glasser et al. 2019, as cited); Google's live translation reached final words in 4.1 s |
| **Erasure** | under 0.2 | under 0.2, counting translated words taken back; spoken words giving way to their translation don't count | Google's re-translation papers (Arivazhagan et al. 2020) call under 0.2 "low revision"; masking and biasing kept Google's live translation at 0.1 ([#456](https://github.com/enochjo/voicewell/issues/456)) |
| **Cost** | a room of 10 Phones on one rented GPU at no more than $1 an hour to the Host | translation through Claude Haiku at no more than $5 an hour, apart from the GPU's $1 | The owner's choice. For the GPU, a design costing up to $2 an hour is put to the owner, with its Bench scores beside today's at $1, and the owner decides. Haiku's limit has no such band and nothing in the code checks it: at about $0.33 an hour per reading language in a talkative room, it covers about 15 reading languages ([#459](https://github.com/enochjo/voicewell/issues/459)) |
| **Room** | 10 Phones | | The owner's choice. More is welcome, but never at the cost of the words |

Translation gets what is left between the two columns: 2 s for its first shown words and 2 s for its final ones. The sources are in `docs/research/what-live-caption-readers-value.md` and `docs/research/changing-text-already-shown.md`.

Each limit is a line a design must stay within. Whether it does is recorded only in the research note that measures it, never copied here.

**Reported, not limited:** how often a speaker's name changes after a reader has seen it, and how long until it stops changing; and the Correction pass's corrections, how many lines and words it moves and how long after they were said (ADR 121), kept apart from Erasure, which stays the limit on live text alone. No study measures what a wrongly credited or relabelled line costs a reader, so there is nothing to set a limit from. A name changes only on clearly stronger evidence, and two voices are kept apart when unsure.

## Languages

In order of importance: English, Korean, Khmer, Mandarin Chinese, Russian, Ukrainian, Japanese, Arabic, Farsi and Spanish, and perhaps more later. For now hearing is English only: there are no Korean recordings and nothing hears Korean. Readers read other languages through translation by Claude Haiku, which the Bench measures into Korean first, with no new clips; other reading languages rely on Anthropic's published results. Hearing other languages comes once the whole app works.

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
- A Bubble, which translated finished Saved lines, didn't fit a translation that unfolds with the Live line. Bubbles were redecided for live translation ([#456](https://github.com/enochjo/voicewell/issues/456), ADR 121) and are built in [spec #470](https://github.com/enochjo/voicewell/issues/470).
- Translation runs through Anthropic's API rather than on the GPU, so the GPU no longer keeps room for it, and Haiku's cost has a limit of its own. Until launch, the owner's own Anthropic key and credits pay for it; whether Hosts pay for it afterwards is for the Credits work.
- Saved lines today show 2.5 to 3.2 s after the speaker's last word (`docs/research/phone-ladder.md`), at the edge of hearing's 3 s limit.
