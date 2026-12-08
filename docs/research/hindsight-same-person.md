# What tells one person on two Phones from two people, in hindsight

**Conclusion: with a clip's full hindsight, the best signal is plain voiceprint likeness after taking each Phone's average voiceprint away ("room removed"), joining two Temporary voices at 0.25 or more. Replayed on the Quick look, it is the only signal that helps every Scenario, alone and on top of the louder twin (#521): the Typical table goes from 50.1% to 46.6% alone and to 45.4% with the louder twin (perfect joining would reach 40.5%). It closes about a third of the gap to perfect joining. A better voiceprint model is not the bottleneck: five other WeSpeaker models separate one person's near and far voiceprints no better than today's ResNet34-LM. Comparing voices only on a Phone both were heard on, counting shared words, and moving words to their louder twin all hurt at least one Scenario. Reading the words with an LLM gains about a point at most in published work. The 40% milestone is not reached by joining alone; the rest is short replies and overlapped speech inside mostly-right voices (see `correction-pass.md`).**

Research for issue #529, for the map #514, 5 December 2026. Measured on main at `1038c28` by replay of the Quick look's Recorded hearings on the Mac; nothing rented, nothing spent. Builds on, and does not repeat, `correction-pass.md` (branch `research/correction-pass`) and `a-turn-heard-louder-on-another-phone.md` (branch `research/voice-joining-signal`).

Words used below:
- **Room removed**: each voiceprint has the average of all voiceprints taken on the same Phone subtracted before comparing. It takes away what a Phone's microphone and spot in the room add to every voice it hears. Published as "Sub-Mean"; no training needed.
- **Separation**: the chance that a pair of voices that are one person scores higher than a pair that are two people. 1.0 is perfect, 0.5 a coin toss.
- **Oracle**: what a perfect signal would score, using the Answer key. An upper bound, not a design.

## How it was measured

The Quick look's 12 clips (3 each of the Typical table, Talking over each other, the Big table and Short replies) were replayed as `scripts/bench` plays them, once with today's code and once with the live louder-twin rule added. Every credited turn, join and dropped Overheard copy was recorded. At each clip's end every pair of Temporary voices was labelled one person or two from the Answer key, each candidate signal was computed for it, and the Saved lines' words were relabelled by each candidate's joins and rescored with the Bench's tcpWER. Today's replay matches the Bench exactly (Typical table 577 of 1,151 words wrong, 50.1%); the louder twin's matches #521 in three Scenarios (Short replies here 55.2%, against 50.2% in #521's note, which used a slightly different run of the rule; not reconciled).

The whole 2-minute clip stands in for the correction pass's last-2-minutes window.

## Results: words wrong, Quick look

| Correction in hindsight | Typical | Talking over | Big table | Short replies |
|---|---|---|---|---|
| Today, as played | 50.1 | 81.1 | 61.5 | 55.8 |
| Oracle: perfect joining | 42.1 | 75.7 | 48.1 | 43.2 |
| **Join at room-removed likeness ≥ 0.25** | **46.6** | **79.3** | **58.9** | **49.9** |
| Join at room-removed likeness ≥ 0.30 | 47.3 | 79.7 | 60.1 | 49.8 |
| Join at same-Phone likeness ≥ 0.30 | 66.6 | 103.0 | 103.5 | 77.7 |
| Join at AS-norm ≥ 2.5 | 48.8 | 80.8 | 69.4 | 55.0 |
| Join at ≥ 3 louder twins, never both talking on one Phone | 47.2 | 80.9 | 65.1 | 55.8 |
| Join at ≥ 5 shared words, never both talking on one Phone | 47.6 | 80.8 | 74.0 | 55.4 |
| Move each word to its louder twin (bigger voice only, cover 0.5) | 48.5 | 80.1 | 62.5 | 55.4 |
| **Louder twin live, as played** | 47.8 | 77.3 | 60.6 | 55.2 |
| Louder twin + oracle perfect joining | 40.5 | 72.0 | 48.9 | 45.0 |
| **Louder twin + join at room-removed likeness ≥ 0.25** | **45.4** | **75.6** | **59.2** | **49.2** |
| Louder twin + ≥ 3 louder twins, no clash | 44.4 | 77.2 | 60.0 | 55.2 |

Every value tried is in the results files kept with this note's script (appendix); the table keeps the best of each kind.

## The pair signals, one person against two

Over the 12 clips there were 156 pairs of voices that were one person and 906 that were two. Separation over all pairs:

| Signal | Separation |
|---|---|
| Pooled voiceprint likeness (today's) | 0.80 |
| Room removed | 0.80 |
| AS-norm | 0.77 |
| Likeness on a Phone both were heard on | 0.77 |
| Shared words at the same moment | 0.56 |
| Count of louder twins | 0.56 |

Room removal doesn't separate better overall; it separates better **at the top**, which is where a join line sits: at 0.25 it passes 38 one-person pairs and 13 two-people pairs, where today's likeness would need a much higher line to pass as few strangers. That is why it joins without the swings that sank joining by shared words (#513).

## A better voiceprint model

Solo stretches were cut from the 12 clips' Phone audio, and each person's pooled voiceprint from their loudest Phone was compared with the same person's from their quietest Phone (different stretches), against two people's: 49 one-person pairs, 162 two-people pairs, on the Mac's CPU.

| Model (WeSpeaker, ONNX) | Separation, plain | Room removed | ms per s of speech on the Mac |
|---|---|---|---|
| ResNet34-LM (today's) | 0.83 | 0.87 | 30 |
| ResNet293-LM | 0.85 | 0.88 | 218 |
| CAM++-LM | 0.84 | 0.88 | 12 |
| DF-ResNet114 | 0.85 | 0.87 | 42 |
| ECAPA1024-LM | 0.84 | 0.89 | 17 |
| CN-Celeb ResNet34 | 0.88 | 0.89 | 28 |

None is meaningfully better than today's; room removal lifts all of them. These solo stretches flatter every model (one person's near and far pools average about 0.45 alike here, against about 0.22 for live split voices): the hard part live is short, overlapped turns, not the model.

Published (primary sources): no model closes the near-versus-far gap; far-field error rates run about 7× those on clean speech (FFSVC 2020, 2022). Sub-Mean cut a far-field error rate from 8.69% to 7.24% with no training, and AS-norm added nothing on top (SpeakIn, arXiv 2209.11625). Fine-tuning on labelled far-field data does help (3.19 against 6.69), but means training our own. Licences: WeSpeaker ResNet and ECAPA weights CC BY 4.0; anything trained on VoxBlink2 is non-commercial only.

## The words themselves

Not measured (no paid calls). Published: DiarizationLM moved AMI cpWER 40.32 → 39.57 only after special fine-tuning, made it worse zero-shot, and merges only tiny "ghost" speakers. GPT-4.1 refining identities improved AMI DER 28.59 → 25.34, but offline over the whole meeting. **[inferred]** An LLM is worth a point at most here and isn't the lever for joining split voices.

## What it means

- **Use room removal for joining.** In hindsight at 0.25 it is the one join that helps everywhere. It is free (a subtraction per Phone). Whether it should also replace today's likeness live, at the Same-voice and Joining lines, is a separate question worth a replay.
- **The louder twin and room-removed joining add up.** Together they take the Typical table to 45.4%: roughly 4.7 of the 9.6 points perfect joining would win.
- **Not the voiceprint model, not the words.** Neither a bigger model nor an LLM is where the rest is.
- **What remains is not joining.** Perfect joining alone stops at 40–42%; the rest of the 34.4% oracle in `correction-pass.md` is re-crediting short and overlapped turns inside mostly-right voices.

## Limits

- 3 clips a Scenario; a move of a point or two is a tie. The 0.25 line was the best of three tried on the same clips it is scored on, so it is tuned on them.
- The whole clip stands in for a 2-minute window; live, the pass would see less.
- The voiceprint-model test used solo stretches, which are easier than live turns.

## Appendix: the script

`hindsight.py`, run from a checkout with the Bench's settings in the environment as `scripts/bench` hands them over (`LOUDER=1` adds the louder twin; `ONLY` names the Scenarios), writing JSON to its argument. It patches the Transcript's private helpers, so it is a measurement, not kept code. The voiceprint-model test (`cut.py`, `embed.py`) is not kept.

```python
"""Which hindsight signal tells one person's two Temporary voices from two people's: replays the Quick look's clips as
the Bench does (optionally with the live louder-twin rule of #521), records every credited turn, every join and every
Overheard copy dropped, then at each clip's end scores pair signals against the Answer key and relabels the Saved lines'
words by each candidate correction, rescored by the Bench's tcpWER. Writes JSON to argv[1]. LOUDER=1 adds the live
louder-twin rule."""

import json
import math
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path

import voicewell.session_app as session_app
import voicewell.transcript as T
from voicewell.bench import AS_HEARD, PLAYED_SCENARIOS, SCENARIOS, TEST_CLIP_SET, HearingsShelf, open_test_clip_set
from voicewell.bench.replaying.replay import replay
from voicewell.bench.replaying.scoring import _segments, _Spoken, _tcpwer
from voicewell.bench.settings import HomeShelfSettings, MacBenchFolder
from voicewell.group_voices import GroupVoices
from voicewell.hearing.listener.adapter import GpuListener
from voicewell.settings import read_settings
from voicewell.transcript.voices import TemporaryVoices, _likeness

LOUDER = os.environ.get("LOUDER") == "1"
NEAR = 1.0

# ---- instrumentation -------------------------------------------------------------------------------------------
state = {}


def reset():
    state.update(turns={}, parent={}, shared=Counter(), transcript=None, pending_voices=[])


reset()

_take = T.Transcript.take


def take(self, chosen, heard_beat):
    state["transcript"] = self
    change = _take(self, chosen, heard_beat)
    for name, phone in self._phones.items():
        for turns in phone.turns.values():
            for turn in turns:
                if turn.voice is not None:
                    state["turns"][id(turn)] = (turn, name, phone.loudness.rise(turn.loudness))
    return change


T.Transcript.take = take

_joined = TemporaryVoices._joined


def joined(self, one, other):
    j, into = _joined(self, one, other)
    state["parent"][j] = into
    return j, into


TemporaryVoices._joined = joined

_pref = T.Transcript._copy_preference


def copy_preference(self, one, rise):
    state["pending_voices"].append(one)
    return _pref(self, one, rise)


T.Transcript._copy_preference = copy_preference

_copies = T.Transcript._overheard_copies


def overheard_copies(preferences):
    voices = state["pending_voices"]
    state["pending_voices"] = []
    copies = _copies(preferences)
    words = [w for w, _ in preferences]
    for i, w in enumerate(words):
        if w in copies:
            for k, o in enumerate(words):
                if o.phone != w.phone and o.text == w.text and o.start < w.end and w.start < o.end and o not in copies:
                    if isinstance(voices[i], int) and isinstance(voices[k], int) and voices[i] != voices[k]:
                        state["shared"][frozenset((voices[i], voices[k]))] += 1
                    break
    return copies


T.Transcript._overheard_copies = staticmethod(overheard_copies)

if LOUDER:
    _settle = T.Transcript._settle_close_calls

    def settle(self, chosen, beat, heard_words):
        _settle(self, chosen, beat, heard_words)
        for name in heard_words:
            phone = self._phones[name]
            for turn in phone.turns_between(beat.middle_from, beat.middle_to):
                if turn.voice is not None or self._voices.sounds_like(turn.voiceprint) is not None:
                    continue
                rise = phone.loudness.rise(turn.loudness)
                best = (0.5, None)
                for other_name, other_phone in self._phones.items():
                    if other_name == name:
                        continue
                    for other in other_phone.turns_between(turn.start, turn.end):
                        if other.voice is None or other.voice not in self._voices:
                            continue
                        overlap = min(turn.end, other.end) - max(turn.start, other.start)
                        cover = min(overlap / (turn.end - turn.start), overlap / (other.end - other.start))
                        if cover >= best[0] and other_phone.loudness.rise(other.loudness) > rise:
                            best = (cover, other.voice)
                if best[1] is not None:
                    turn.voice = best[1]  # credited, its voiceprint not pooled

    T.Transcript._settle_close_calls = settle

pooled_then = []
_saved = session_app.SessionApp.saved


def saved_and_pooled(self):
    transcript = self._transcript
    pooled_then.append(
        (
            {
                n: transcript._voices._pooled[v]
                for v, n in transcript._numbers.items()
                if v in transcript._voices._pooled
            },
            dict(transcript._numbers),
            {v: transcript._voices._turns[v] for v in transcript._voices._turns},
            dict(state["parent"]),
            # every credited turn's voice now, before the Bench names voices at the clip's end (which joins them)
            [(turn, phone, rise, turn.voice) for turn, phone, rise in state["turns"].values()]
            + [
                (turn, name, transcript._phones[name].loudness.rise(turn.loudness), turn.voice)
                for name, phone in transcript._phones.items()
                for turns in phone.turns.values()
                for turn in turns
                if turn.voice is not None and id(turn) not in state["turns"]
            ],
        )
    )
    return _saved(self)


session_app.SessionApp.saved = saved_and_pooled


# ---- helpers ---------------------------------------------------------------------------------------------------
def unit(v):
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


def add(a, b):
    return [x + y for x, y in zip(a, b, strict=True)]


def cos(a, b):
    return _likeness(a, b)


def mid(s):
    return (s["said"][0] + s["said"][1]) / 2


def auc(pos, neg):
    if not pos or not neg:
        return None
    wins = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg)
    return wins / (len(pos) * len(neg))


class Union:
    def __init__(self):
        self.p = {}

    def find(self, x):
        while self.p.get(x, x) != x:
            x = self.p[x]
        return x

    def join(self, a, b):
        a, b = self.find(a), self.find(b)
        if a != b:
            self.p[max(a, b)] = min(a, b)


def main():
    home, bench = read_settings(os.environ, HomeShelfSettings, MacBenchFolder)
    shelf = home.shelf()
    opened = open_test_clip_set(SCENARIOS, TEST_CLIP_SET, shelf, bench.local_copies())
    played_names = {recipe.scenario for recipe in PLAYED_SCENARIOS}
    hearings = HearingsShelf(shelf)
    group = GroupVoices.kept_in_memory()
    report = {}
    pairs_out = {}
    for scenario, clips in opened.first(3).items():
        if scenario not in played_names or scenario not in (os.environ.get("ONLY") or scenario):
            continue
        totals = defaultdict(Counter)
        pair_rows = []
        for clip in clips:
            reset()
            pooled_then.clear()
            played = replay(clip, GpuListener.builds, hearings, AS_HEARD, group).played
            pooled, numbers, nturns, parent, turns_then = pooled_then[-1]

            def alive(v, parent=parent):
                seen = set()
                while v in parent and v not in seen:  # a voice id can come round again: guard against a loop
                    seen.add(v)
                    v = parent[v]
                return v

            def number(v, numbers=numbers):
                return numbers.get(alive(v))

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
            # word phone, kept parallel to heard (same order as _segments gives, checked by text and time)
            flat = [
                (f"{line.voice}", w)
                for line in sorted(played.saved, key=lambda line: line.words[0].start)
                for w in line.words
            ]
            phone_of = {}
            for s in heard:
                for spk, w in flat:
                    if spk == s["speaker"] and w.text == s["words"] and abs(w.start - s["said"][0]) < 1e-6:
                        phone_of[id(s)] = w.phone
                        break
            turns_ak = [(line.speaker, line.start_s, line.end_s) for line in clip.answer_key]

            def talking(word, turns_ak=turns_ak):
                return {p for p, a, b in turns_ak if a - 0.3 <= mid(word) <= b + 0.3}

            alone = defaultdict(Counter)
            for word in heard:
                if len(people := talking(word)) == 1:
                    alone[word["speaker"]][next(iter(people))] += 1
            person_of_voice = {v: c.most_common(1)[0][0] for v, c in alone.items()}

            # turns, by number
            recs = []
            for turn, phone, rise, voice in turns_then:
                n = number(voice)
                if n is not None:
                    recs.append(
                        dict(
                            n=str(n),
                            phone=phone,
                            start=turn.start,
                            end=turn.end,
                            rise=rise,
                            vp=unit(turn.voiceprint.values),
                        )
                    )
            # per-phone mean of turn voiceprints (the room-and-microphone of each Phone)
            phone_sum = defaultdict(lambda: None)
            phone_count = Counter()
            for r in recs:
                phone_sum[r["phone"]] = (
                    r["vp"] if phone_sum[r["phone"]] is None else add(phone_sum[r["phone"]], r["vp"])
                )
                phone_count[r["phone"]] += 1
            phone_mean = {p: [x / phone_count[p] for x in s] for p, s in phone_sum.items()}
            by_voice = defaultdict(list)
            for r in recs:
                by_voice[r["n"]].append(r)
            # louder twin of each turn
            for r in recs:
                best = (0.0, None)
                for o in recs:
                    if o["phone"] == r["phone"] or o["rise"] <= r["rise"]:
                        continue
                    ov = min(r["end"], o["end"]) - max(r["start"], o["start"])
                    if ov <= 0:
                        continue
                    cover = min(ov / max(r["end"] - r["start"], 1e-3), ov / max(o["end"] - o["start"], 1e-3))
                    if cover > best[0]:
                        best = (cover, o)
                r["twin"] = best

            voices = sorted(v for v in person_of_voice if v in by_voice)
            pooled_n = {str(n): p for n, p in pooled.items()}
            prints = {}
            for v in voices:
                pp = defaultdict(lambda: None)
                cm = None
                for r in by_voice[v]:
                    pp[r["phone"]] = r["vp"] if pp[r["phone"]] is None else add(pp[r["phone"]], r["vp"])
                    c = [a - b for a, b in zip(r["vp"], phone_mean[r["phone"]], strict=True)]
                    cm = c if cm is None else add(cm, c)
                prints[v] = dict(per_phone=dict(pp), centred=cm, pooled=pooled_n.get(v) or [1e-9] * len(r["vp"]))
            numbers_inv = {str(n): v for v, n in numbers.items()}
            shared = Counter()
            for pair, c in state["shared"].items():
                a, b = (number(x) for x in pair)
                if a is not None and b is not None and a != b:
                    shared[frozenset((str(a), str(b)))] += c

            raw = {(a, b): cos(prints[a]["pooled"], prints[b]["pooled"]) for a in voices for b in voices if a != b}

            def snorm(a, b):
                ca = [raw[(a, x)] for x in voices if x not in (a, b)]
                cb = [raw[(b, x)] for x in voices if x not in (a, b)]
                if len(ca) < 3:
                    return raw[(a, b)]
                ma, sa = sum(ca) / len(ca), (sum((x - sum(ca) / len(ca)) ** 2 for x in ca) / len(ca)) ** 0.5 or 1
                mb, sb = sum(cb) / len(cb), (sum((x - sum(cb) / len(cb)) ** 2 for x in cb) / len(cb)) ** 0.5 or 1
                s = raw[(a, b)]
                return 0.5 * ((s - ma) / sa + (s - mb) / sb)

            rows = []
            for i, a in enumerate(voices):
                for b in voices[i + 1 :]:
                    pa, pb = prints[a], prints[b]
                    common = set(pa["per_phone"]) & set(pb["per_phone"])
                    same_phone = max((cos(pa["per_phone"][p], pb["per_phone"][p]) for p in common), default=None)
                    clash = sum(
                        max(0.0, min(x["end"], y["end"]) - max(x["start"], y["start"]))
                        for x in by_voice[a]
                        for y in by_voice[b]
                        if x["phone"] == y["phone"]
                    )
                    together = sum(
                        max(0.0, min(x["end"], y["end"]) - max(x["start"], y["start"]))
                        for x in by_voice[a]
                        for y in by_voice[b]
                        if x["phone"] != y["phone"]
                    )
                    talk = min(
                        sum(x["end"] - x["start"] for x in by_voice[a]), sum(y["end"] - y["start"] for y in by_voice[b])
                    )
                    twins = sum(
                        1
                        for x in by_voice[a]
                        if x["twin"][1] is not None and x["twin"][0] >= 0.5 and x["twin"][1]["n"] == b
                    )
                    twins += sum(
                        1
                        for y in by_voice[b]
                        if y["twin"][1] is not None and y["twin"][0] >= 0.5 and y["twin"][1]["n"] == a
                    )
                    rows.append(
                        dict(
                            a=a,
                            b=b,
                            one=person_of_voice[a] == person_of_voice[b],
                            pooled=raw[(a, b)],
                            snorm=snorm(a, b),
                            centred=cos(pa["centred"], pb["centred"]),
                            same_phone=same_phone,
                            shared=shared[frozenset((a, b))],
                            clash=clash,
                            together_share=together / talk if talk else 0.0,
                            twins=twins,
                            turns_a=len(by_voice[a]),
                            turns_b=len(by_voice[b]),
                        )
                    )
            pair_rows += [{**r, "clip": clip.name} for r in rows]

            # ---- corrections, relabelling words --------------------------------------------------------------
            def relabelled(who):
                return [{**w, "speaker": who(w)} for w in heard]

            def join_by(fires):
                u = Union()
                for r in sorted(rows, key=lambda r: -r["pooled"]):
                    if fires(r):
                        u.join(int(r["a"]), int(r["b"]))
                return relabelled(lambda w: str(u.find(int(w["speaker"]))))

            # hindsight louder twin, word by word
            def twin_of_word(w, cover, only_smaller):
                phone = phone_of.get(id(w))
                cands = [
                    r
                    for r in by_voice.get(w["speaker"], [])
                    if r["phone"] == phone and r["start"] - 0.3 <= mid(w) <= r["end"] + 0.3
                ]
                if not cands:
                    return w["speaker"]
                r = max(cands, key=lambda r: r["start"])
                c, o = r["twin"]
                if o is None or c < cover or o["n"] == w["speaker"]:
                    return w["speaker"]
                if only_smaller and len(by_voice[o["n"]]) <= len(by_voice[w["speaker"]]):
                    return w["speaker"]
                return o["n"]

            variants = {
                "as played": heard,
                "oracle: perfect joining": relabelled(lambda w: person_of_voice.get(w["speaker"], w["speaker"])),
            }
            for line in (0.20, 0.25, 0.30):
                variants[f"join: same-Phone likeness >= {line}"] = join_by(
                    lambda r, line=line: r["same_phone"] is not None and r["same_phone"] >= line
                )
            for line in (0.25, 0.30, 0.35):
                variants[f"join: room-removed likeness >= {line}"] = join_by(lambda r, line=line: r["centred"] >= line)
            for line in (1.5, 2.0, 2.5):
                variants[f"join: s-norm >= {line}"] = join_by(lambda r, line=line: r["snorm"] >= line)
            for k in (3, 5, 10):
                variants[f"join: louder twins >= {k}"] = join_by(lambda r, k=k: r["twins"] >= k)
                variants[f"join: louder twins >= {k}, no clash"] = join_by(
                    lambda r, k=k: r["twins"] >= k and r["clash"] < 0.5
                )
            for k in (2, 5):
                variants[f"join: shared words >= {k}, no clash"] = join_by(
                    lambda r, k=k: r["shared"] >= k and r["clash"] < 0.5
                )
            variants["join: twins >= 3 and pooled >= 0.25, no clash"] = join_by(
                lambda r: r["twins"] >= 3 and r["pooled"] >= 0.25 and r["clash"] < 0.5
            )
            variants["join: twins >= 3 and room-removed >= 0.2, no clash"] = join_by(
                lambda r: r["twins"] >= 3 and r["centred"] >= 0.2 and r["clash"] < 0.5
            )
            for cover in (0.5, 0.7):
                variants[f"re-credit word to louder twin, cover {cover}"] = relabelled(
                    lambda w, cover=cover: twin_of_word(w, cover, False)
                )
                variants[f"re-credit word to louder twin, cover {cover}, bigger voice only"] = relabelled(
                    lambda w, cover=cover: twin_of_word(w, cover, True)
                )
            for name, words in variants.items():
                _, errors = _tcpwer(said, words)
                totals[name].update(errors=errors.errors, said=errors.length)
                totals[name][f"clip:{clip.name}:errors"] += errors.errors
                totals[name][f"clip:{clip.name}:said"] += errors.length
            print(scenario, clip.name, "done", file=sys.stderr, flush=True)
            report[scenario] = {name: dict(c) for name, c in totals.items()}
            pairs_out[scenario] = pair_rows
            Path(sys.argv[1]).write_text(json.dumps({"scores": report, "pairs": pairs_out}, indent=1))
    Path(sys.argv[1]).write_text(json.dumps({"scores": report, "pairs": pairs_out}, indent=1))


main()
```
