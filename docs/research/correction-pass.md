# What a correction pass over the recent record could win, and how it would run

**Conclusion: a correction pass is worth building only for "who said it", and only once it has a better signal than today's voiceprints. Given perfect hindsight about who said each word, the Typical table would fall from 50.1% to 34.4% of words wrong, under the 40% milestone, and the Big table from 61.5% to 32.3%. Perfect joining of one person's split voices alone reaches 40 to 42%. But re-deciding with the voiceprints Voicewell already has wins nothing: after two minutes, the pooled voiceprints of one person's two voices are only a little more alike than two different people's, so no Joining line separates them, and lowering it hurts as often as it helps (from −9 to +5 points by Scenario). Fixing the words themselves later is worth much less: at most about 6 in 100 words are within reach (4.6 heard and then dropped, 1.7 heard only on a Phone not chosen), and hearing again with longer windows lowered errors by about 4% of them when measured. Every pass considered is cheap: re-crediting runs on the CPU in milliseconds, and re-running the Diarizer over two minutes takes about a tenth of a second on the GPU. Published systems settle "who" 15 to 50 s late, so a pass that runs every few seconds over the last two minutes fits the evidence. The missing piece is the signal, which deserves its own research ticket.**

Research for [#519](https://github.com/enochjo/voicewell/issues/519), part of map [#514](https://github.com/enochjo/voicewell/issues/514), 5 December 2026. Measured on `main` at `1038c28` (after PR #513) by replaying the Quick look's Recorded hearings on the Mac. Nothing was rented. How a correction shows to readers is [#524](https://github.com/enochjo/voicewell/issues/524) and is not covered here. **[inferred]** marks a conclusion no source states.

Words used below:
- **Correction pass**: a step that runs after words are shown, rewrites the recent Saved lines (the last minute or two) with what is known by then, and sends the changes to Phones.
- **Oracle**: a correction that uses the Answer key, so no real system could make it. It shows the most a kind of correction could ever win: an upper bound.
- **Split voice**: one person heard as two or more Temporary voices.
- **Re-crediting**: deciding again which person a word belongs to.

## Where the Typical table's lost words are now

The buckets of `where-lost-words-go.md`, rerun after PR #513, per 100 words said. The buckets a correction pass could reach are **D** (heard on a transcribed Phone, then dropped), **E** (kept, but under the wrong person or too late) and the extra words **said, but under the wrong person**.

| Scenario | Right | A nothing heard | B misheard on every Phone | C only an unchosen Phone | D dropped after hearing | E wrong person or late | Extra: said, wrong person | Extra: Overheard copy | Extra: not said |
|---|---|---|---|---|---|---|---|---|---|
| Typical table | 58.5 | 7.7 | 17.9 | 1.7 | 4.6 | 9.7 | 7.1 | 1.6 | 16.3 |
| Talking over each other | 32.2 | 28.1 | 18.1 | 2.2 | 5.8 | 13.7 | 11.4 | 2.2 | 18.3 |
| Big table | 52.4 | 9.5 | 18.1 | 1.6 | 2.7 | 15.8 | 13.0 | 1.7 | 15.4 |
| Short replies | 57.7 | 7.2 | 17.2 | 1.9 | 3.6 | 12.3 | 8.5 | 2.0 | 19.4 |

In the Typical table, D, E and the wrong-person extras add up to 21.4 per 100 words said. E and the wrong-person extras, 16.8 of them, are about crediting. D, 4.6, is about keeping words that were heard.

## Measured: what correcting "who" in hindsight could win

Each of the Quick look's 12 Test clips (3 per Scenario, each 2 minutes long) was replayed exactly as `scripts/bench` plays it. Its Saved lines were then relabelled after the fact, with the whole 2-minute clip known, and rescored by the Bench's own tcpWER. The 2-minute clip stands in for a correction window of the last 2 minutes. "As played" matches the Bench run of the same commit exactly (`bench/runs/2026-12-05-011014-worktree-agent-ab9b070a9b6e0093d`). The script is in the appendix.

The corrections tried:

- **Perfect joining (oracle):** each voice is joined into the person who was talking alone during most of its words. This is the best that joining split voices can do: it never splits a voice that holds two people's words.
- **Each voice named as the Bench names it (oracle):** each voice gets the name of the person who said most of its words, by the Answer key's nearest word, as the Bench already does at the end of each clip to fill the Group. Voices with one name are joined. This is a second, slightly different reading of perfect joining.
- **Every word re-credited (oracle):** each word moves to the person talking when it was said, and, when two people were talking, to the one who said that word nearest in time. This is the best that re-deciding "who" word by word could do, joining and overlapped speech included.
- **Re-credited, copies dropped (oracle):** the same, and then a word kept twice under one person within 1 s is kept once.
- **Hindsight join (real):** at the end of the clip, the voices' pooled Voiceprints are joined at a lower Joining line than today's 0.42, with no feedback into later crediting. This is what a correction pass using only today's signal could do.

Words wrong (tcpWER), each Scenario's 3 clips pooled:

| Correction | Typical table | Talking over each other | Big table | Short replies |
|---|---|---|---|---|
| As played (main today) | 50.1% | 81.1% | 61.5% | 55.8% |
| Oracle: perfect joining | 42.1% | 75.7% | 48.1% | 43.2% |
| Oracle: each voice named as the Bench names it | **40.3%** | 68.8% | 48.9% | 42.5% |
| Oracle: every word re-credited | **34.4%** | **56.8%** | **32.3%** | **35.2%** |
| Oracle: re-credited, copies dropped | 35.2% | 56.9% | 33.8% | 35.7% |
| Hindsight join at 0.38 | 49.2% | 78.8% | 66.5% | 52.8% |
| Hindsight join at 0.35 | 49.4% | 82.6% | 63.8% | 46.8% |
| Hindsight join at 0.30 | 50.2% | 93.5% | 69.5% | 72.5% |
| For comparison: wrong whoever said them (greedy tcORC-WER, Bench) | 33.4% | 55.1% | 30.8% | 32.7% |

What this says:

- **Perfect re-crediting is worth 15.7 points in the Typical table and 29 in the Big table.** It reaches nearly all of the crediting losses: the Typical table's 16.8 per 100 in E and wrong-person extras. It ends within about 1 point of the Bench's "wrong whoever said them", which is the floor for any change to "who" alone. **[inferred]** No correction of "who" can take the Typical table below about 33%; the rest is hearing.
- **Perfect joining alone is worth 8 to 10 points in the Typical table**, about half of the crediting loss. The other half is words credited to the wrong person inside a voice that is mostly right: short replies and overlapped speech, which joining cannot reach.
- **Dropping copies afterwards adds nothing.** Since PR #512, Overheard copies are 0 to 0.7% of words, and dropping repeats removes right words as often as wrong ones.
- **Re-joining with today's voiceprints is noise.** At 0.38 it helps three Scenarios by 1 to 3 points and costs the Big table 5. At 0.35 it ranges from −9 (Short replies) to +2.3 (Big table). Each step pulls different people together as often as one person's voices. On 3 clips a Scenario that is no signal, the same pattern PR #513 found joining by copy counts.

### Why today's voiceprints can't rejoin a split voice

How alike two voices' pooled Voiceprints are at the end of a clip, over every pair of voices in the Quick look's 12 clips. "One person" means both voices belong mostly to the same person:

| Scenario | Pairs that are one person | Their mean likeness | Their highest | At or above 0.35 | Pairs that are two people | Their mean likeness | Their highest | At or above 0.35 |
|---|---|---|---|---|---|---|---|---|
| Typical table | 39 | 0.23 | 0.41 | 6 | 277 | 0.10 | 0.39 | 6 |
| Talking over each other | 26 | 0.23 | 0.39 | 5 | 140 | 0.13 | 0.42 | 3 |
| Big table | 45 | 0.21 | 0.42 | 5 | 370 | 0.10 | 0.41 | 4 |
| Short replies | 63 | 0.22 | 0.41 | 6 | 223 | 0.11 | 0.40 | 4 |

One person's split voices are on average about twice as alike as two people's, but the two ranges overlap completely: the most alike pair of strangers is as alike as the most alike pair of one person's voices, at about 0.40, and no pair of either kind reaches today's Joining line of 0.42. At 0.35, a line would catch only 22 of the 173 pairs that are one person, and 17 pairs of strangers with them. Since there are 5 to 9 times as many pairs of strangers, any line low enough to join most split voices joins more strangers. Waiting for more speech doesn't fix this: these are the voices as pooled over the whole 2 minutes. **[inferred]** The split happens because a far Phone hears the same person through a different room and microphone (PR #513), so the voiceprint differs for reasons that more speech won't average away.

## Each correction, against the evidence

| Correction | Published gain | Our measured reach (Typical table) | Runs on | Cost against ADR 100's $1 an hour | How far behind live |
|---|---|---|---|---|---|
| **Re-deciding who said each word**, overlap and short turns included, over the last stretch | Google Cloud Speech-to-Text's final speaker labels beat its first by **27.0 to 32.2 cpWER points** on AMI and multilingual meetings ([VibeVoice-ASR-Streaming report, §5 and Table 2](https://arxiv.org/pdf/2609.02812)) | Up to **15.7 points** (50.1% → 34.4%), only with a signal better than today's | CPU | Nothing measurable: comparing a few dozen voices and a few hundred words | Google's labels kept changing for **16.5 to 31.3 s** (median per recording); final labels came **51 s** later on average, and within a 30 s budget **66 to 78%** of labels already matched the final ones ([same report, appendix](https://arxiv.org/pdf/2609.02812)) |
| **Rejoining split voices** with longer pooled voiceprints | Same Google result, which includes joining | Oracle up to **8 to 10 points**; with today's voiceprints, **none** (above) | CPU | Nothing measurable | As above |
| **Re-running "who spoke when" over the whole recent stretch** | Nemotron 3 Diarization at 30.4 s of delay against 1.04 s: speaker errors **11.14% vs 12.80%** on AMI one far microphone, **11.00% vs 12.77%** on NOTSOFAR one channel ([model card](https://huggingface.co/nvidia/Nemotron-3-Diarization)) | Not measured: the Diarizer marks where the speaker changes on one Phone, while most lost credit is one person split across Phones (PR #513) **[inferred]** | GPU | About 1,340 times faster than real time at that setting, one stream at a time ([model card](https://huggingface.co/nvidia/Nemotron-3-Diarization)), so a tenth of a second for 2 minutes of one Phone | 30 s by design |
| **Re-decoding words with context on both sides**, or hearing again with longer windows | Google's cascaded encoders: a second, non-streaming pass is **10 to 27% relatively better** than the streaming first pass ([Narayanan et al. 2021](https://arxiv.org/abs/2010.14606)). Not available to us: it needs a model built for two passes, and the speech model stays Omnilingual CTC (ADR 167), which already hears both sides within its 4 s window | Our own measurement: 6 s windows heard three times lowered character errors by at most **0.016, about 4%** of them, against 4 s heard twice (`windows-and-speech-models.md`). Words dropped after hearing (D) are **4.6 per 100** at most | GPU for hearing again; CPU for decoding the kept guesses again | Hearing everything a second time about doubles the GPU's work per Phone. The cost would still fit (a room of 10 costs $0.13 to $0.16 an hour today), but one GPU already keeps up with only 5 Phones at today's setting (`windows-and-speech-models.md`, `phone-ladder.md`) | A few seconds |
| **Choosing the best Phone's copy of each word in hindsight** | DOVER-Lap and ROVER-style voting across devices (`one-person-on-several-devices-in-published-systems.md`) | At most **1.7 per 100** (words only an unchosen Phone heard, bucket C) | CPU | Nothing measurable | A few seconds |

The best offline systems are far ahead of any live one: DiCoW fed by Nemotron 3 reaches **17.1%** tcpWER on AMI with one far microphone, against 39% for the best live system with speaker labels ([`best-systems-for-many-microphones.md`](best-systems-for-many-microphones.md)). That gap belongs mostly to models Voicewell can't use: Whisper-based recognition told which speaker to write down, and guided separation of the voices, both after the meeting. **[inferred]** The part of that gap open to Voicewell is "who", which this note's oracle puts at about 16 points in the Typical table.

## How it would run live

**[inferred]**, from the measurements above and Google's published behaviour:

- **A step after each beat, over the last 2 minutes**, on the CPU, beside the Transcript. It re-decides each recent word's person and sends Phones the Saved lines whose person changed, as joining already does today (ADR 167: "a Saved line's voice may change, only by joining").
- **Most corrections would land 15 to 30 s after a word is said**, as Google's did, and the rest within a minute. The Quick look already reports 41 s from a line first shown to its last voice change in the Typical table, so readers already see names change this late.
- **Its cost is nothing new:** no extra GPU work, unless it re-runs the Diarizer, which takes a fraction of a second for 2 minutes.
- **The words themselves would rarely change**, since the reachable word fixes are small (about 6 in 100 at most). The correction would mostly move words between people and split lines where the person changes.
- **What it needs is a signal that tells one person's two voices apart from two people.** Candidates no study here has measured on our clips: words heard at the same moment on two Phones as two voices (one person heard twice, the evidence PR #513 used for picking copies), comparing voiceprints only between voices heard on the same Phone, a voiceprint model that hears past room and microphone differences, or the words themselves (the VibeVoice report finds an end-to-end model settles "who" "from lexical and conversational evidence as much as from voice").

## Limits

- 3 clips of 2 minutes per Scenario, about 1,000 words each: a move of a few points is a tie (ADR 144). The oracle gains are large enough to stand; the hindsight joins' moves are not.
- The oracles use the Answer key to say who was talking. A word during overlap goes to whoever said that word nearest in time, which is generous: no real signal would be that good.
- The whole 2-minute clip stands in for a 2-minute correction window. A real pass at 30 s behind live sees less.
- Hindsight joins here never feed back into crediting later turns; a pass that did could gain or lose more.
- The published gains are on other systems and data (Google on AMI and English meetings; Nemotron on AMI and NOTSOFAR). None is measured on several Phones.

## Sources

- *VibeVoice-ASR-Streaming Technical Report.* Microsoft, 2026. §5, Table 2 and the Google STT appendix: https://arxiv.org/pdf/2609.02812
- *Nemotron 3 Diarization* model card, NVIDIA: https://huggingface.co/nvidia/Nemotron-3-Diarization
- Narayanan et al. *Cascaded encoders for unifying streaming and non-streaming ASR.* ICASSP 2021: https://arxiv.org/abs/2010.14606
- Voicewell's notes: `where-lost-words-go.md`, `best-systems-for-many-microphones.md`, `windows-and-speech-models.md`, `phone-ladder.md`, `one-person-on-several-devices-in-published-systems.md`; PR [#513](https://github.com/enochjo/voicewell/pull/513).

## Appendix: the script

Run from a checkout, with the Bench's settings in the environment as `scripts/bench` hands them over, writing JSON to its argument. It reads the Bench's and the Transcript's private parts, so it is a measurement, not kept code. The buckets table came from the script in `where-lost-words-go.md`, unchanged.

```python
"""What a correction pass could win, as upper bounds: replays the Quick look's clips exactly as the Bench does, then
relabels the Saved lines' words in hindsight and rescores them by the Bench's tcpWER. Also measures how alike the pooled
Voiceprints of one person's split voices are, against two people's. Run from a checkout with the Bench's settings in
the environment, as scripts/bench runs. Writes JSON to argv[1]."""

import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path

import voicewell.session_app as session_app
from voicewell.bench import AS_HEARD, PLAYED_SCENARIOS, SCENARIOS, TEST_CLIP_SET, HearingsShelf, open_test_clip_set
from voicewell.bench.replaying.replay import replay
from voicewell.bench.replaying.scoring import _segments, _Spoken, _tcpwer
from voicewell.bench.settings import HomeShelfSettings, MacBenchFolder
from voicewell.group_voices import GroupVoices
from voicewell.hearing.listener.adapter import GpuListener
from voicewell.settings import read_settings
from voicewell.transcript.voices import _likeness

NEAR = 1.0  # seconds: the same word said and heard this close is one word
LINES = (0.42, 0.38, 0.35, 0.30)  # hindsight Joining lines tried

# The Bench takes the Saved lines by SessionApp.saved, then names every voice by the Answer key, which joins voices by
# name; so each voice's pooled Voiceprint is taken here, before that naming.
pooled_then: list[dict[int, tuple[float, ...]]] = []
_saved = session_app.SessionApp.saved


def saved_and_pooled(self):
    transcript = self._transcript
    pooled = transcript._voices._pooled
    # Saved lines carry the voice's shown number, not its Temporary voice's own id.
    pooled_then.append({n: pooled[v] for v, n in transcript._numbers.items() if v in pooled})
    return _saved(self)


session_app.SessionApp.saved = saved_and_pooled


def mid(segment):
    return (segment["said"][0] + segment["said"][1]) / 2


def joined_in_hindsight(pooled, line):
    """Each voice -> the voice it ends in, joining the likeliest two pooled voices while at least `line` alike."""
    pooled = dict(pooled)
    into = {voice: voice for voice in pooled}
    while len(pooled) > 1:
        likeness, one, other = max((_likeness(pooled[a], pooled[b]), a, b) for a in pooled for b in pooled if a < b)
        if likeness < line:
            break
        pooled[one] = tuple(x + y for x, y in zip(pooled[one], pooled.pop(other), strict=True))
        into = {voice: one if now == other else now for voice, now in into.items()}
    return into


def main():
    home, bench = read_settings(os.environ, HomeShelfSettings, MacBenchFolder)
    shelf = home.shelf()
    opened = open_test_clip_set(SCENARIOS, TEST_CLIP_SET, shelf, bench.local_copies())
    played_names = {recipe.scenario for recipe in PLAYED_SCENARIOS}
    hearings = HearingsShelf(shelf)
    group = GroupVoices.kept_in_memory()
    report = {}
    for scenario, clips in opened.first(3).items():
        if scenario not in played_names:
            continue
        totals = defaultdict(Counter)
        for clip in clips:
            pooled_then.clear()
            played = replay(clip, GpuListener.builds, hearings, AS_HEARD, group).played
            pooled = pooled_then[-1]
            said = _segments(
                _Spoken(line.speaker, w.text, w.start_s, w.end_s, turn=n)
                for n, line in enumerate(clip.answer_key)
                for w in line.words
            )
            heard = _segments(
                _Spoken(f"{line.voice}", w.text, w.start, w.end, (0.0, 0.0))
                for line in sorted(played.saved, key=lambda line: line.words[0].start)
                for w in line.words
            )
            turns = [(line.speaker, line.start_s, line.end_s) for line in clip.answer_key]
            said_when = defaultdict(list)
            for word in said:
                said_when[word["words"]].append((word["speaker"], mid(word)))

            def talking(word, turns=turns):
                return {person for person, start, end in turns if start - 0.3 <= mid(word) <= end + 0.3}

            # Each voice's person: whoever was talking alone during most of its words.
            alone = defaultdict(Counter)
            for word in heard:
                if len(people := talking(word)) == 1:
                    alone[word["speaker"]][next(iter(people))] += 1
            person_of_voice = {voice: counts.most_common(1)[0][0] for voice, counts in alone.items()}

            def person_of_word(word, said_when=said_when, person_of_voice=person_of_voice):
                """Who said `word`: the one person talking then; of several, the one who said that word nearest
                in time, else the voice's person if talking, else any talking; of nobody, the voice's person."""
                people = talking(word)
                if len(people) == 1:
                    return next(iter(people))
                near = [(abs(at - mid(word)), p) for p, at in said_when[word["words"]] if abs(at - mid(word)) <= NEAR]
                if near and (not people or min(near)[1] in people):
                    return min(near)[1]
                voice_person = person_of_voice.get(word["speaker"], word["speaker"])
                return voice_person if voice_person in people or not people else sorted(people)[0]

            def relabelled(who, heard=heard):
                return [{**word, "speaker": who(word)} for word in heard]

            def without_copies(words):
                kept = []
                for word in words:
                    if not any(
                        k["speaker"] == word["speaker"]
                        and k["words"] == word["words"]
                        and abs(mid(k) - mid(word)) <= NEAR
                        for k in kept[-30:]
                    ):
                        kept.append(word)
                return kept

            named = clip._names_at_the_end(played)
            variants = {
                "as played": heard,
                "oracle: each voice named as the Bench names it": relabelled(
                    lambda w, named=named: named.get(int(w["speaker"]), w["speaker"])
                ),
                "oracle: perfect joining": relabelled(lambda w, p=person_of_voice: p.get(w["speaker"], w["speaker"])),
                "oracle: every word re-credited": relabelled(person_of_word),
                "oracle: re-credited, copies dropped": without_copies(relabelled(person_of_word)),
            }
            for line in LINES:
                into = joined_in_hindsight({v: pooled[v] for v in {int(w["speaker"]) for w in heard}}, line)
                variants[f"hindsight join at {line:.2f}"] = relabelled(
                    lambda w, into=into: str(into[int(w["speaker"])])
                )
            for name, words in variants.items():
                _, errors = _tcpwer(said, words)
                totals[name].update(errors=errors.errors, said=errors.length, voices=len({w["speaker"] for w in words}))
            # How alike two voices' pooled Voiceprints are, by whether they are one person's.
            voices = sorted(person_of_voice)
            for i, one in enumerate(voices):
                for other in voices[i + 1 :]:
                    likeness = _likeness(pooled[int(one)], pooled[int(other)])
                    kind = "one person" if person_of_voice[one] == person_of_voice[other] else "two people"
                    totals[f"likeness, {kind}"].update(pairs=1, over_035=likeness >= 0.35, over_042=likeness >= 0.42)
                    totals[f"likeness, {kind}"]["sum"] += likeness
                    totals[f"likeness, {kind}"]["max"] = max(totals[f"likeness, {kind}"]["max"], likeness)
            print(scenario, clip.name, "done", file=sys.stderr, flush=True)
        report[scenario] = {name: dict(counts) for name, counts in totals.items()}
    Path(sys.argv[1]).write_text(json.dumps(report, indent=1))


main()
```
