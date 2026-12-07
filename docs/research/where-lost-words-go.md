# Where the lost words go

**Conclusion: in the Typical table, about 59 in 100 words said are shown right. Of the 41 lost, about 26 never come out right on any Phone (the speech model: 8 with nothing heard there at all, 18 heard as something else), 9 are kept under the wrong person, 5 are heard on a transcribed Phone and then dropped, and only 2 are lost to the choice of Phone. The Transcript also adds about 41 extra words in 100 said: 17 Overheard copies, 18 garbled words during speech, 6 said words under the wrong person, and none in silence. Overheard copies and crediting are pipeline problems with Omnilingual unchanged. Fixing both would bring the Typical table under the owner's 40% milestone (ADR 100). Phone choice is not worth working on.**

Asked by the owner on 4 December 2026, after PR #487, with the speech model fixed as Omnilingual (ADR 121). Measured on main at `b5859bc` plus the Bench change that rests three Scenarios; nothing in hearing or the Transcript was changed.

## How it was measured

The Quick look's 12 Test clips (the first 3 of the Typical table, Talking over each other, the Big table and Short replies) were replayed on the Mac from their Recorded hearings, exactly as `scripts/bench` plays them, in one Group, in the same order. A Recorded hearing keeps the speech model's guesses for **every** Phone at every beat, chosen or not (`hearing/listener/replay.py`), so nothing needed a GPU.

During each replay, the Transcript's decoding was watched: every word a transcribed Phone decoded in its beat's middle stretch was recorded. Separately, every Phone's kept guesses at every beat were decoded the same way, with today's dials and English, giving what any Phone heard.

Each Answer-key word, cleaned up as the Bench cleans it, was put in the first bucket that fits:

| Bucket | Meaning |
|---|---|
| right | tcpWER counts it right, as the Bench does |
| E | the same word is in the Transcript within 1 s, but under the wrong person or past tcpWER's collar |
| D | a transcribed Phone decoded it within 1 s, but the Transcript didn't keep it |
| C | only a Phone not transcribed at that beat decoded it |
| B | no Phone decoded it, but some Phone decoded other words there |
| A | no Phone decoded anything there |

A word is **overlapped** when someone else in the Answer key was talking during it. Each Transcript word tcpWER doesn't count right was put in one bucket too: an Overheard copy (said then and kept more than once within 1 s), said then but under the wrong person, not said and during someone's speech, or not said and in silence.

The "right" share matches the Bench: 59.4% here against about 61% from the Bench's missed and misheard counts in the Typical table.

## Results, per 100 words said

| Scenario | Words said (overlapped) | Right | A nothing heard | B misheard on every Phone | C only an unchosen Phone | D dropped after hearing | E wrong person or late |
|---|---|---|---|---|---|---|---|
| Typical table | 1,081 (28%) | 59.4 | 7.7 | 17.9 | 1.7 | 4.6 | 8.8 |
| Talking over each other | 1,112 (61%) | 33.3 | 28.1 | 18.1 | 2.2 | 5.8 | 12.5 |
| Big table | 941 (28%) | 55.4 | 9.5 | 18.1 | 1.5 | 2.7 | 13.0 |
| Short replies | 1,080 (27%) | 59.1 | 7.2 | 17.2 | 1.9 | 3.6 | 10.9 |

| Scenario | Extra words | Overheard copies | Said, wrong person | Not said, during speech | Not said, in silence |
|---|---|---|---|---|---|
| Typical table | 40.7 | 17.4 | 5.5 | 17.9 | 0 |
| Talking over each other | 46.6 | 17.6 | 8.2 | 20.8 | 0 |
| Big table | 55.6 | 28.4 | 9.0 | 18.2 | 0 |
| Short replies | 39.8 | 11.9 | 6.7 | 21.2 | 0 |

**Talking over each other is where most is lost.** In the Typical table, 71% of words said alone are right, but only 29% of overlapped words. In Talking over each other, 239 of the 313 words nobody heard were overlapped: when two talk at once, every Phone's speech model writes at most one of them.

## What it means

- **Overheard copies, 12 to 28 extra words in 100,** are the largest single cause that doesn't depend on the speech model. Each is a word two Phones heard and both kept, the work the Transcript's one-Phone-per-voice rule (ADR 120) is meant to prevent. Without them the Typical table's headline would be about 46%.
- **Wrong-person words, 9 to 13 in 100 missed and 6 to 9 in 100 extra,** come from crediting. With the copies, fixing them takes the Typical table under 40%.
- **The choice of Phone costs under 2.5 in 100.** Choosing better is not worth work now.
- **About 26 in 100 words never come out right on any Phone,** more than the Bench's own split suggests (its "misheard" counts only words tcpWER pairs, about 11). With Omnilingual fixed, what remains is how its guesses are decoded (word statistics, ADR 122), and nothing for two people at once.
- Nothing is invented in silence.

## Limits

- 3 clips per Scenario, about 1,000 words each. Shares move by a point or two with other clips.
- "Within 1 s, the same cleaned word" is this note's own matching. It is stricter than tcpWER's 5 s collar, so a word heard but timed more than 1 s off counts as misheard here.
- Decoding every Phone used the Transcript's decoder on each Phone's own window alone. That is what a transcribed Phone decodes, without the close-call choice.

## Appendix: the script

Run from a checkout, with the Bench's settings in the environment as `scripts/bench` hands them over, writing JSON to its argument. It reads the Transcript's and the scorer's private helpers, so it is a measurement, not kept code.

```python
"""Where the Quick look's lost words go: each Answer-key word put in one bucket of the funnel
said -> heard on some Phone -> heard on a transcribed Phone -> kept in the Transcript -> under the right voice,
and each extra Transcript word put in one bucket too. Replays each clip exactly as the Bench does, spying on the
Transcript's Phone choice and decoding, and decodes every Phone's kept guesses besides. Run from a checkout, with the
Bench's settings in the environment, as scripts/bench runs. Writes JSON to argv[1]."""

import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path

from meeteval.wer.wer.time_constrained import align

from voicewell.bench import PLAYED_SCENARIOS, SCENARIOS, TEST_CLIP_SET, AS_HEARD, HearingsShelf, open_test_clip_set
from voicewell.bench._shared.replay.replay import replay
from voicewell.bench.stage3_bench_run.scoring import COLLAR_SECONDS, _clean_up, _segments, _Spoken, _tcpwer
from voicewell.bench._shared.settings import HomeShelfSettings, MacBenchFolder
from voicewell.group_voices import GroupVoices
from voicewell.hearing.listener.adapter import GpuListener
from voicewell.hearing.timeline import Beat
from voicewell.home_shelf.adapter import TigrisHomeShelf
from voicewell.settings import read_settings
from voicewell.transcript import TODAYS_DIALS, Transcript

NEAR = 1.0  # seconds a heard word's middle may sit from the said word's middle and still be the same word
CLIPS = int(os.environ.get("CLIPS", "3"))

# Spy: what each transcribed Phone decoded, by clip.
spied: list[tuple[str, str, float, float]] = []
_words = Transcript._words


def spying_words(self, window, final, phone):
    words = _words(self, window, final, phone)
    beat_middle_to = final - (Beat(1).at - Beat(1).middle_to)
    middle_from = beat_middle_to - (Beat(1).middle_to - Beat(1).middle_from)
    for word, _ in words:
        if middle_from <= word.start < beat_middle_to:
            spied.append((phone, word.text, word.start, word.end))
    return words


Transcript._words = spying_words


def cleaned(text):
    return _clean_up(text)


def mid(start, end):
    return (start + end) / 2


def every_phone(hearing, decoder):
    """Every word any Phone's kept guesses decode to, in its beat's middle stretch: (phone, text, start, end)."""
    out = []
    for kept in hearing.beats:
        beat = Beat(kept.beat)
        if not kept.heard.guesses:
            continue
        for word, _ in _words(decoder, kept.heard.guesses, beat.at, kept.phone):
            if beat.middle_from <= word.start < beat.middle_to:
                out.append((kept.phone, word.text, word.start, word.end))
    return out


def index(words):
    """Cleaned word text -> list of middles."""
    by = defaultdict(list)
    for _, text, start, end in words:
        if c := cleaned(text):
            for part in c.split():
                by[part].append(mid(start, end))
    return by


def near(by, text, at):
    return any(abs(m - at) <= NEAR for m in by.get(text, ()))


def anything_near(words, start, end):
    return any(s < end + 0.3 and e > start - 0.3 for _, _, s, e in words)


def main():
    home, bench = read_settings(os.environ, HomeShelfSettings, MacBenchFolder)
    shelf = TigrisHomeShelf(home.tigris_home_bucket, home.tigris_home_key_id, home.tigris_home_secret)
    opened = open_test_clip_set(SCENARIOS, TEST_CLIP_SET, shelf, bench.local_copies())
    played_names = {r.scenario for r in PLAYED_SCENARIOS}
    hearings = HearingsShelf(shelf)
    builds = GpuListener.builds
    group = GroupVoices.kept_in_memory()
    decoder = Transcript(frozenset({"eng_Latn"}), TODAYS_DIALS, ())
    report = {}
    for scenario, clips in opened.first(CLIPS).items():
        if scenario not in played_names:
            continue
        lost = Counter()
        extra = Counter()
        for clip in clips:
            spied.clear()
            played_back = replay(clip, builds, hearings, AS_HEARD, group)
            played = played_back.played
            (kept,) = hearings.kept_of(hearings.way_needed(clip, builds))[:1]
            all_heard = every_phone(kept.read(), decoder)
            # tcpWER's alignment, as the Bench scores.
            said = _segments(
                _Spoken(line.speaker, w.text, w.start_s, w.end_s, turn=n)
                for n, line in enumerate(clip.answer_key)
                for w in line.words
            )
            heard = _segments(
                _Spoken(f"voice {line.voice}", w.text, w.start, w.end, (0.0, 0.0))
                for line in played.saved
                for w in line.words
            )
            pairs, _ = _tcpwer(said, heard or [{**said[0], "speaker": "nobody", "words": ""}])
            aligned = [
                pair
                for person, voice in pairs
                for pair in align(
                    [w for w in said if w["speaker"] == person],
                    [w for w in heard if w["speaker"] == voice],
                    collar=COLLAR_SECONDS,
                    style="seglst",
                )
            ]
            right_said = {
                (p["speaker"], p["said"], p["words"]) for p, h in aligned if p and h and p["words"] == h["words"]
            }
            right_heard = {
                (h["speaker"], h["said"], h["words"]) for p, h in aligned if p and h and p["words"] == h["words"]
            }
            saved_words = [(w.phone, w.text, w.start, w.end) for line in played.saved for w in line.words]
            in_transcript, on_transcribed, on_any = index(saved_words), index(spied), index(all_heard)
            said_by = index((line.speaker, w.text, w.start_s, w.end_s) for line in clip.answer_key for w in line.words)
            turns = [(line.speaker, line.start_s, line.end_s) for line in clip.answer_key]
            for w in said:
                start, end = w["said"]
                at = mid(start, end)
                overlap = any(s != w["speaker"] and ts < end and te > start for s, ts, te in turns)
                tag = "overlapped" if overlap else "alone"
                if (w["speaker"], w["said"], w["words"]) in right_said:
                    bucket = "right"
                elif near(in_transcript, w["words"], at):
                    bucket = "E kept, wrong person or late"
                elif near(on_transcribed, w["words"], at):
                    bucket = "D heard on a transcribed Phone, dropped"
                elif near(on_any, w["words"], at):
                    bucket = "C heard only on a Phone not chosen"
                elif anything_near(all_heard, start, end):
                    bucket = "B misheard on every Phone"
                else:
                    bucket = "A nothing heard on any Phone"
                lost[bucket, tag] += 1
                lost["said", tag] += 1
            for h in heard:
                if (h["speaker"], h["said"], h["words"]) in right_heard:
                    continue
                start, end = h["said"]
                at = mid(start, end)
                anyone = any(ts - 0.3 < end and te + 0.3 > start for _, ts, te in turns)
                if near(said_by, h["words"], at):
                    copies = sum(1 for x in heard if x["words"] == h["words"] and abs(mid(*x["said"]) - at) <= NEAR)
                    bucket = (
                        "X1 said then, shown twice (Overheard copy)" if copies > 1 else "X2 said then, wrong person"
                    )
                elif anyone:
                    bucket = "X3 not said, during speech (misheard or garbled)"
                else:
                    bucket = "X4 not said, during silence (invented)"
                extra[bucket] += 1
            print(clip.name, "done", file=sys.stderr, flush=True)
        report[scenario] = {
            "lost": {f"{b} | {t}": n for (b, t), n in sorted(lost.items())},
            "extra": dict(sorted(extra.items())),
        }
    Path(sys.argv[1]).write_text(json.dumps(report, indent=1))


main()
```
