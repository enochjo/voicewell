# Does the Diarizer notice when two people talk at once?

**Conclusion: when a Phone's Diarizer says two people are talking, it is nearly always right: 87–93% of those moments really are overlap, and it flags only about 1% of one-person speech. But it misses many overlaps. Each Phone flags about half to 60% of overlapped seconds, and any of a table's Phones flags 64–75%. A farther second voice is noticed a little less often: about 50–70% within 1.5 m of the Phone, 44–58% beyond 2 m. Per overlapped word, the speaker's nearest Phone flags 52–61% and some Phone flags 65–76%. So a gate of "separate only where the Diarizer hears two" would rarely touch one-person speech, which is what sank TIGER, but it would reach only about two thirds of overlapped words, even listening to every Phone. The prize of about 12 right words in 100 in the Typical table shrinks to about 8, before counting how well separation itself works.**

For [Does the Diarizer notice when two people talk at once?](https://github.com/enochjo/voicewell/issues/526), on the map [#514](https://github.com/enochjo/voicewell/issues/514), 5 December 2026. Measured on main at `1038c28` on the Mac from the Quick look's Recorded hearings. Nothing was rented and nothing was spent.

## How it was measured

- **Clips:** the Quick look's 12 (the first 3 of the Typical table, Talking over each other, the Big table and Short replies), each from the Recorded hearing the Bench plays: the first that replays.
- **Truth:** each person talks over their Answer key words, with gaps under 0.3 s joined. **Overlap** is two or more people talking at once.
- **Flag:** on one Phone, two or more of its Diarizer speakers have a turn covering that moment. A speaker counts as talking when the Diarizer's chance for it passes 0.5 (`TALKING`, the Diarizer's own default). Compared every 10 ms.
- Each Phone is scored only over the stretches it was heard: its kept beats, placed about 1 s behind each beat for the Diarizer's look-ahead. That covers 92–98% of Phone-seconds of speech; the rest is Phones that tap late.
- **Distance:** taken from the room layout the clip was composed with. For an overlap it is the distance from the Phone to the *second-nearest* talker, the voice that has to be noticed. For one person talking, it is that person's distance.
- **Sanity check:** the Diarizer's turns line up with the Answer key with no shift (of shifts up to ±2 s, the best was 0). On a heard Phone, the Diarizer marks someone talking in 75–81% of speech.

## Results

Per Phone, over its heard stretches:

| Scenario | Overlap share of speech | Overlap flagged | One-person speech flagged | Flags that are real overlap |
|---|---|---|---|---|
| Typical table | 12% | 61% | 0.6% | 93% |
| Talking over each other | 35% | 50% | 1.9% | 93% |
| Big table | 13% | 51% | 1.1% | 87% |
| Short replies | 13% | 53% | 0.8% | 91% |

Any Phone at the table:

| Scenario | Overlap flagged | One-person speech flagged |
|---|---|---|
| Typical table | 74% | 1.8% |
| Talking over each other | 64% | 5.0% |
| Big table | 75% | 3.3% |
| Short replies | 70% | 3.2% |

Overlap flagged per Phone, by how far the second voice is from it. Phone-seconds of overlap are in brackets. Under 1 m is too rare to read.

| Scenario | 1–1.5 m | 1.5–2 m | over 2 m |
|---|---|---|---|
| Typical table | 64% (85) | 60% (49) | 58% (93) |
| Talking over each other | 51% (191) | 57% (193) | 46% (342) |
| Big table | 65% (40) | 44% (48) | 48% (139) |
| Short replies | 71% (61) | 50% (108) | 44% (95) |

One-person speech is flagged less than 2.5% of the time at every distance.

Overlapped words (someone else talking during the word), counted as flagged when at least half the word is:

| Scenario | Overlapped words | On the speaker's nearest Phone | On some Phone |
|---|---|---|---|
| Typical table | 250 | 61% | 73% |
| Talking over each other | 680 | 52% | 66% |
| Big table | 229 | 54% | 76% |
| Short replies | 282 | 54% | 65% |

## What it means for the two methods

- **Separating only where two people talk** (method 3 of `hearing-both-voices-at-once.md`): the gate is safe, firing wrongly on only 1–5% of one-person speech, but it misses a third or more of overlaps. Gating on any Phone's flag, not only the transcribed Phone's, catches about 13–25 points more of the overlap for a few points more false flags. **[inferred]** The method's ceiling is about two thirds of the 12-in-100 prize, about 8 right words in 100 in the Typical table, before the separator's own losses.
- **A speech model told which voice to write** (method 4): it would be steered by the same turns, so at a missed overlap it would only be asked for one voice. The same two-thirds ceiling applies, unless it is given voiceprints and run for every nearby voice whatever the Diarizer says.
- **Can more be caught?** Setting the Diarizer's line below 0.5 would likely catch more overlaps, at the cost of more false flags. The Recorded hearings keep only the turns, not the Diarizer's chances, so trying this needs a GPU remake that keeps the chances. It fits with the Bench rentals already planned.

## A problem found on the way: the first hearing kept isn't the one the Bench plays

Each Quick look clip has two or three Recorded hearings, all kept on 2 December. The Bench plays the first that *replays*, which for every clip is the second or third. The first kept is often partial:

- Talking over each other 1's stops at 6 s, Big table 3's at 10 s, Typical table 3's at 30 s, Talking over each other 2's at 34 s, and Short replies 3's at 52 s.
- Typical table 1's, Big table 1's and Short replies 1's lack the Phones that tapped late.

The script in `where-lost-words-go.md` reads the first hearing kept (`kept_of(...)[:1]`), and so did its rerun for `hearing-both-voices-at-once.md`. So their "heard on any Phone" buckets (A, B and C) were partly counted over stretches where no Phone's guesses were read. Their Transcript buckets come from the real replay and are unaffected. **[inferred]** "Nothing heard on any Phone" is overstated, most of all in Talking over each other, and the 2–3 in 100 "right only on a Phone not chosen" may be understated. The script below follows the Bench's rule instead.

## Limits

- 3 clips a Scenario, in simulated rooms with talkers who don't move (`composing.py`).
- The Answer key's word times are its own, and comparing every 10 ms counts the edges of each stretch strictly.
- Each distance bin holds tens to a few hundred Phone-seconds, so a gap of under about 10 points between bins is a tie.

## Appendix: the script

Run from a checkout with the Bench's settings in the environment, as `scripts/bench` hands them over. It writes JSON to its argument. It is a measurement, not kept code.

```python
"""Does each Phone's Diarizer flag the moments two people talk at once? Reads the Quick look's Recorded hearings'
Diarizer turns (no replay, no GPU) and compares them at 10 ms steps with the Answer key. Writes JSON to argv[1].

Truth: a person talks over their words' spans, gaps under GAP s joined. Overlap: two or more people talk.
Flag: on one Phone, two or more of its Diarizer speakers have a turn covering the moment."""

import json
import os
import sys
from collections import defaultdict

import numpy as np

from voicewell.bench import PLAYED_SCENARIOS, SCENARIOS, TEST_CLIP_SET, HearingsShelf, open_test_clip_set
from voicewell.bench.settings import HomeShelfSettings, MacBenchFolder
from voicewell.hearing.listener.adapter import GpuListener
from voicewell.settings import read_settings
import asyncio
from voicewell.bench import AS_HEARD
from voicewell.bench.replaying.translating import ClipReading
from voicewell.group_voices import GroupVoices
from voicewell.hearing import Replay, Replayed


def bench_hearing(clip, hearings, builds):
    """The hearing the Bench plays: the first kept that replays (replaying.replay), and how many were tried."""
    for tried, kept in enumerate(hearings.kept_of(hearings.way_needed(clip, builds)), start=1):
        hearing = kept.read()
        replaying = Replay(hearing)
        asyncio.run(clip.play(replaying, ClipReading(AS_HEARD), GroupVoices.kept_in_memory()))
        if isinstance(replaying.outcome(), Replayed):
            return hearing, tried
    return None, 0


from voicewell.hearing.timeline import Beat, SPACING_SECONDS

STEP = 0.01
LOOK_AHEAD = 1.0
GAP = float(os.environ.get("GAP", "0.3"))
CLIPS = int(os.environ.get("CLIPS", "3"))
BINS = [(0, 1.0, "under 1 m"), (1.0, 1.5, "1-1.5 m"), (1.5, 2.0, "1.5-2 m"), (2.0, 99, "over 2 m")]


def spans_of(words):
    words = sorted(words)
    out = []
    for s, e in words:
        if out and s - out[-1][1] < GAP:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return out


def mask(spans, n):
    m = np.zeros(n, bool)
    for s, e in spans:
        m[max(int(round(s / STEP)), 0) : max(int(round(e / STEP)), 0)] = True
    return m


def bin_of(d):
    return next(name for lo, hi, name in BINS if lo <= d < hi)


def main():
    home, bench = read_settings(os.environ, HomeShelfSettings, MacBenchFolder)
    shelf = home.shelf()
    opened = open_test_clip_set(SCENARIOS, TEST_CLIP_SET, shelf, bench.local_copies())
    layouts = {
        c["name"]: c["layout"]
        for c in json.loads((bench.local_copies() / TEST_CLIP_SET / "set.json").read_text())["test_clips"]
    }
    played = {r.scenario for r in PLAYED_SCENARIOS}
    hearings = HearingsShelf(shelf)
    builds = GpuListener.builds
    report = {}
    for scenario, clips in opened.first(CLIPS).items():
        if scenario not in played:
            continue
        c = defaultdict(float)  # counters, seconds or words
        for clip in clips:
            hearing, tried = bench_hearing(clip, hearings, builds)
            if hearing is None:
                print("no hearing replays for", clip.name, file=sys.stderr)
                continue
            print(clip.name, "plays hearing number", tried, file=sys.stderr)
            layout = layouts[clip.name]
            seat = {p["person"]: np.array(p["seat"]) for p in layout["people"]}
            spot = {f"phone-{n}": np.array(xyz) for n, xyz in enumerate(layout["phones"], start=1)}
            people = sorted({line.speaker for line in clip.answer_key})
            end = max(w.end_s for line in clip.answer_key for w in line.words) + 1
            n = int(end / STEP) + 1
            words_of = defaultdict(list)
            for line in clip.answer_key:
                for w in line.words:
                    words_of[line.speaker].append((w.start_s, w.end_s))
            talk = {p: mask(spans_of(words_of[p]), n) for p in people}
            stack = np.array([talk[p] for p in people])
            count = stack.sum(0)
            overlap, single, silent = count >= 2, count == 1, count == 0
            # Each Phone's speakers' turns -> how many of its speakers talk at each step.
            turns = defaultdict(lambda: defaultdict(list))
            covered_spans = defaultdict(list)
            for beat in hearing.beats:
                # The Diarizer answers ~1 s behind the beat, for its look-ahead.
                at = Beat(beat.beat).at - LOOK_AHEAD
                covered_spans[beat.phone].append((at - SPACING_SECONDS, at))
                for t in beat.heard.turns:
                    turns[beat.phone][t.speaker].append((t.start, t.end))
            flag, heard = {}, {}
            for phone in spot:
                per = np.array([mask(s, n) for s in turns[phone].values()]) if turns[phone] else np.zeros((1, n), bool)
                flag[phone] = per.sum(0) >= 2
                heard[phone] = per.any(0)
            dist = {(ph, p): float(np.linalg.norm(spot[ph] - seat[p])) for ph in spot for p in people}
            c["clips"] += 1
            c["overlap s"] += overlap.sum() * STEP
            c["single s"] += single.sum() * STEP
            c["speech s"] += (count >= 1).sum() * STEP
            any_cov = np.any([mask(covered_spans[ph], n) for ph in spot], axis=0)
            any_flag = np.any([flag[ph] for ph in spot], axis=0) & any_cov
            overlap_any, single_any = overlap & any_cov, single & any_cov
            c["overlap s covered"] += overlap_any.sum() * STEP
            c["single s covered"] += single_any.sum() * STEP
            c["any phone: overlap flagged s"] += (overlap_any & any_flag).sum() * STEP
            c["any phone: single flagged s"] += (single_any & any_flag).sum() * STEP
            c["any phone: silence flagged s"] += (silent & any_flag).sum() * STEP
            c["silence s"] += silent.sum() * STEP
            covered = {ph: mask(covered_spans[ph], n) for ph in spot}
            c["all phone speech s"] += len(spot) * (count >= 1).sum() * STEP
            for ph in spot:
                cov = covered[ph]
                f = flag[ph] & cov
                overlap_, single_, silent_, count_ = overlap & cov, single & cov, silent & cov, np.where(cov, count, 0)
                c["phone s"] += cov.sum() * STEP
                c["phone speech s"] += (count_ >= 1).sum() * STEP
                c["phone speech heard s"] += ((count_ >= 1) & heard[ph]).sum() * STEP
                c["phone overlap s"] += overlap_.sum() * STEP
                c["phone overlap flagged s"] += (overlap_ & f).sum() * STEP
                c["phone single s"] += single_.sum() * STEP
                c["phone single flagged s"] += (single_ & f).sum() * STEP
                c["phone silence flagged s"] += (silent_ & f).sum() * STEP
                c["phone flagged s"] += f.sum() * STEP
                # By distance: for overlap, the second-nearest talker (the voice to be noticed); for one talker, theirs.
                idx = np.nonzero(overlap_)[0]
                for i in idx:
                    ds = sorted(dist[ph, p] for p, t in zip(people, stack[:, i]) if t)
                    b = bin_of(ds[1])
                    c[f"overlap s | {b}"] += STEP
                    c[f"overlap flagged s | {b}"] += STEP * f[i]
                for p in people:
                    alone = single_ & talk[p]
                    b = bin_of(dist[ph, p])
                    c[f"single s | {b}"] += alone.sum() * STEP
                    c[f"single flagged s | {b}"] += (alone & f).sum() * STEP
            # Word view: an overlapped word (another person talks during it), flagged when half its steps are.
            for p in people:
                others = np.any([talk[q] for q in people if q != p], axis=0) if len(people) > 1 else np.zeros(n, bool)
                near = min(spot, key=lambda ph: dist[ph, p])
                for s, e in words_of[p]:
                    a, b = int(round(s / STEP)), max(int(round(e / STEP)), int(round(s / STEP)) + 1)
                    if not others[a:b].any() or not covered[near][a:b].all():
                        continue
                    c["overlapped words"] += 1
                    on = [flag[ph][a:b].mean() >= 0.5 for ph in spot]
                    c["overlapped words flagged on some Phone"] += any(on)
                    c["overlapped words flagged on speaker's nearest Phone"] += flag[near][a:b].mean() >= 0.5
        report[scenario] = dict(c)
    json.dump(report, open(sys.argv[1], "w"), indent=1)
    for scenario, c in report.items():
        print(f"\n== {scenario} ({int(c['clips'])} clips)")
        pct = lambda a, b: f"{100 * c.get(a, 0) / c[b]:.1f}%" if c.get(b) else "-"
        print("overlap share of speech", pct("overlap s", "speech s"))
        print("Phone-seconds of speech the hearings cover", pct("phone speech s", "all phone speech s"))
        print("per Phone: speech heard as someone", pct("phone speech heard s", "phone speech s"))
        print("per Phone: overlap flagged", pct("phone overlap flagged s", "phone overlap s"))
        print("per Phone: one-talker flagged", pct("phone single flagged s", "phone single s"))
        print("per Phone: flags that are real overlap", pct("phone overlap flagged s", "phone flagged s"))
        print("any Phone: overlap flagged", pct("any phone: overlap flagged s", "overlap s covered"))
        print("any Phone: one-talker flagged", pct("any phone: single flagged s", "single s covered"))
        for _, _, b in BINS:
            print(
                f"  {b}: overlap flagged {pct(f'overlap flagged s | {b}', f'overlap s | {b}')}"
                f" ({c.get(f'overlap s | {b}', 0):.0f} Phone-s), one-talker flagged"
                f" {pct(f'single flagged s | {b}', f'single s | {b}')}"
            )
        print(
            "overlapped words (speaker's nearest Phone heard)",
            int(c["overlapped words"]),
            "flagged on some Phone",
            pct("overlapped words flagged on some Phone", "overlapped words"),
            "on speaker's nearest Phone",
            pct("overlapped words flagged on speaker's nearest Phone", "overlapped words"),
        )


main()
```
