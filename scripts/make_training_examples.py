"""Makes the scorers' training examples for scripts/fit-scorers from English's Training set's Stored model outputs,
labelled from the Reference alone: every Turn as each beat left it, and every Reference word, as the first
examples were made (#699, unmerged commit 7bb2b27e, research/training_examples/make.py). Run by hand as
scripts/make-training-examples; it rents nothing."""

import collections
import csv
import gzip
import json
import math
import os
import pickle
import sys
import zlib
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np
import soundfile
from chime_utils.text_norm.whisper_like import EnglishTextNormalizer

from voicewell import languages
from voicewell.benchmark.clips import MATERIAL, PHONE_RATE, BenchmarkMaterial, Clip, kept_clips
from voicewell.benchmark.stored_outputs import HomeShelfSettings, StoredModelOutputsOnShelf
from voicewell.candidates import TODAY
from voicewell.hearing import StoredModelOutputs
from voicewell.hearing.listener import RATE
from voicewell.hearing.listener.adapter import GpuModels
from voicewell.hearing.timeline import WINDOW_SECONDS
from voicewell.home_shelf.adapter import BENCHMARK_FOLDER, TigrisHomeShelf
from voicewell.settings import read_settings
from voicewell.transcript.word_statistics import BEAM, KEPT_GUESSES, WEIGHT, WORD_BONUS, WordStatistics

SOURCE_LANGUAGE = "eng_Latn"
# The training examples' version, the folder scripts/fit-scorers reads: v1 held the Training set's first 60 Clips; v2
# added Clips where 2 to 4 Speakers talk (#945); v3 is v2 in the glossary's words (#953).
VERSION = "v3"
EXAMPLES = "training-examples"
# Each Clip's words as heard, decoded once, by the Clip's name.
HEARD_WORDS = "training-set-heard-words"
# Split by the Source meeting of the person an example is about, as every Clip of the Training set mixes people of
# several meetings: one of the two women is in each group (#699).
VALIDATION_MEETINGS = ("IB4003", "TS3009b", "TS3012b")
# The Hearing grid's spacing, each moment heard by TODAY.times_heard Grid runs.
SPACING = WINDOW_SECONDS / TODAY.times_heard
_clean_up = EnglishTextNormalizer()


def key(text: str) -> str:
    """A word as compared with the Reference: the Benchmark's spelling cleaner, spaces dropped ("L_C_D_" = "lcd")."""
    cleaned: str = _clean_up(text)
    return cleaned.replace(" ", "")


class ClipExamples:
    """One Training set Clip's Reference, layout, Stored model outputs and Phones' loudness, and who talked when."""

    def __init__(self, kept: Clip, outputs: StoredModelOutputs, layout: dict[str, Any]) -> None:
        self.name = kept.name
        self.meeting_of = {person["speaker"]: person["meeting"] for person in layout["people"]}
        self.phones = [phone.name for phone in kept.phones]
        self.beats = outputs.beats
        # Reference words, fillers kept apart: the Benchmark ignores them.
        self.words: list[tuple[str, str, str, float, float]] = []
        fillers: list[tuple[str, str, str, float, float]] = []
        for line in kept.reference:
            for word in line.words:
                said = (line.speaker, word.text, key(word.text), word.start_s, word.end_s)
                (self.words if said[2] else fillers).append(said)
        self.words.sort(key=lambda word: word[3])
        people = sorted({word[0] for word in self.words + fillers})
        # Each person's talk in 10 ms frames (fillers count as talk), for who talked over a stretch.
        frames = math.ceil(
            max([word[4] for word in self.words + fillers] + [b.beat * SPACING for b in self.beats]) * 100
        )
        self.talk = {person: np.zeros(frames + 1, bool) for person in people}
        for speaker, _, _, start, end in self.words + fillers:
            self.talk[speaker][int(start * 100) : max(int(end * 100), int(start * 100) + 1)] = True
        self.talkers: np.ndarray = np.sum([talk.astype(int) for talk in self.talk.values()], axis=0)
        self._sample_line = {}
        for phone in self.phones:
            points = [(b.beat * SPACING, b.place) for b in self.beats if b.phone == phone]
            times, places = np.array(points).T
            pace, start = np.polyfit(times, places, 1)
            self._sample_line[phone] = (start, pace)
        self.levels: dict[str, tuple[np.ndarray, float]] = {}
        for kept_phone in kept.phones:
            audio, rate = soundfile.read(kept.recording_of(kept_phone), dtype="float32")
            assert rate == PHONE_RATE
            frame = PHONE_RATE // 50
            usable = len(audio) // frame * frame
            power = (audio[:usable].reshape(-1, frame).astype(np.float64) ** 2).mean(axis=1)
            heard = power[power > 0]
            self.levels[kept_phone.name] = (power, 10 * math.log10(np.percentile(heard, 10)) if len(heard) else 0.0)
        self._chances: dict[str, tuple[np.ndarray, np.ndarray]] = {}
        for phone in self.phones:
            times, seconds = [], []
            for b in self.beats:
                if b.phone != phone:
                    continue
                for chances in b.heard.chances:
                    if not chances.frames:
                        continue
                    step = (chances.end - chances.start) / len(chances.frames)
                    for place, frame_chances in enumerate(chances.frames):
                        times.append(chances.start + (place + 0.5) * step)
                        seconds.append(([*sorted(frame_chances, reverse=True), 0.0, 0.0])[1])
            order = np.argsort(times)
            self._chances[phone] = (np.array(times)[order], np.array(seconds)[order])

    def group(self, person: str | None) -> str:
        if person is None:
            return ""
        return "validation" if self.meeting_of[person] in VALIDATION_MEETINGS else "training"

    def majority(self, start: float, end: float) -> tuple[str | None, float, float]:
        """Who talked most from `start` to `end`, their share of the talk, and the share with two or more talking."""
        a, b = int(start * 100), max(int(end * 100), int(start * 100) + 1)
        said = {person: talk[a:b].sum() / 100 for person, talk in self.talk.items() if talk[a:b].any()}
        two = float((self.talkers[a:b] >= 2).mean()) if b > a else 0.0
        if not said:
            return None, 0.0, two
        person = max(said, key=lambda one: said[one])
        return person, said[person] / sum(said.values()), two

    def rise(self, phone: str, start: float, end: float) -> float:
        """dB above the Phone's 10th-percentile level, as Loudness judges a rise."""
        power, background = self.levels[phone]
        first, pace = self._sample_line[phone]
        frame = PHONE_RATE // 50
        a = int((first + pace * start) * PHONE_RATE / RATE // frame)
        b = int((first + pace * end) * PHONE_RATE / RATE // frame) + 1
        piece = power[max(a, 0) : max(b, 0)]
        if not len(piece) or piece.mean() <= 0:
            return float("nan")
        return float(10 * math.log10(piece.mean()) - background)

    def chances(self, phone: str, start: float, end: float) -> tuple[float, float]:
        """Over a stretch on one Phone, from the Diarizer's raw chances: the mean of the second-likeliest speaker's
        chance, and the share of frames with two speakers over 0.5."""
        times, seconds = self._chances[phone]
        a, b = np.searchsorted(times, start), np.searchsorted(times, end)
        if b <= a:
            return float("nan"), float("nan")
        piece = seconds[a:b]
        return float(piece.mean()), float((piece > 0.5).mean())


def turn_snapshots(clip: ClipExamples) -> list[dict[str, Any]]:
    """Each Phone's Diarizer pieces joined into turns, one speaker's pieces that follow on, snapshotted at every beat
    that grew them."""
    snapshots: list[dict[str, Any]] = []
    by_phone: dict[str, list[Any]] = collections.defaultdict(list)
    for b in clip.beats:
        by_phone[b.phone].append(b)
    next_turn = 0
    for phone, beats in by_phone.items():
        going: dict[int, list[Any]] = {}
        for b in sorted(beats, key=lambda b: b.beat):
            grown = {}
            for piece in b.heard.turns:
                last = going.get(piece.speaker)
                if last is not None and last[2] >= piece.start:
                    last[2] = max(last[2], piece.end)
                    last[3] = piece.voiceprint.values
                else:
                    last = going[piece.speaker] = [next_turn, piece.start, piece.end, piece.voiceprint.values]
                    next_turn += 1
                grown[last[0]] = last
            for turn in grown.values():
                snapshots.append(
                    {"turn": turn[0], "phone": phone, "beat": b.beat, "start": turn[1], "end": turn[2], "vp": turn[3]}
                )
    last_of = {snapshot["turn"]: place for place, snapshot in enumerate(snapshots)}
    for place, snapshot in enumerate(snapshots):
        snapshot["final"] = last_of[snapshot["turn"]] == place
    return snapshots


def made(clip: ClipExamples) -> tuple[list[dict[str, Any]], list[np.ndarray], list[dict[str, Any]]]:
    """One clip's turn snapshots, their voiceprints row for row, and its Reference words."""
    turns, voiceprints = [], []
    for place, snapshot in enumerate(turn_snapshots(clip)):
        person, share, two = clip.majority(snapshot["start"], snapshot["end"])
        second, two_chance = clip.chances(snapshot["phone"], snapshot["start"], snapshot["end"])
        others = [clip.rise(phone, snapshot["start"], snapshot["end"]) for phone in clip.phones]
        others = [
            rise
            for phone, rise in zip(clip.phones, others, strict=True)
            if phone != snapshot["phone"] and not math.isnan(rise)
        ]
        turns.append(
            {
                "clip": clip.name,
                "snapshot": place,
                "turn": snapshot["turn"],
                "phone": snapshot["phone"],
                "beat": snapshot["beat"],
                "start": round(snapshot["start"], 3),
                "end": round(snapshot["end"], 3),
                "final": int(snapshot["final"]),
                "person": person or "",
                "share": round(share, 3),
                "overlap": round(two, 3),
                "second_chance": round(second, 4),
                "two_chance": round(two_chance, 4),
                "rise": round(clip.rise(snapshot["phone"], snapshot["start"], snapshot["end"]), 2),
                "loudest_other": round(max(others), 2) if others else float("nan"),
                "group": clip.group(person),
            }
        )
        voiceprints.append(np.array(snapshot["vp"], dtype=np.float32))
    reference_words = [
        {
            "clip": clip.name,
            "person": speaker,
            "group": clip.group(speaker),
            "text": cleaned,
            "start": start,
            "end": end,
        }
        for speaker, _, cleaned, start, end in clip.words
    ]
    return turns, voiceprints, reference_words


def heard_words(clip: ClipExamples, statistics: WordStatistics) -> list[dict[str, Any]]:
    """Every word each Phone's Grid run heard at each beat, its top text's and the runner-ups', as the app decodes them
    with English its one Source language."""
    source = frozenset({SOURCE_LANGUAGE})
    return [
        {
            "phone": b.phone,
            "beat": b.beat,
            "text": word.text,
            "start": word.start,
            "end": word.end,
            "rank": 0 if word.top else 1,
            "word_sureness": word.sureness,
        }
        for b in clip.beats
        for word in statistics.words(
            b.heard.guesses,
            lambda spelling: languages.in_their_scripts(spelling, source),
            languages.word_list(SOURCE_LANGUAGE),
        )
    ]


def write(folder: Path, name: str, rows: Sequence[dict[str, Any]]) -> None:
    with gzip.open(folder / f"{name}.csv.gz", "wt", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main(benchmark_folder: Path) -> None:
    home = read_settings(os.environ, HomeShelfSettings)
    shelf = TigrisHomeShelf(home.tigris_home_bucket, BENCHMARK_FOLDER, home.tigris_home_key_id, home.tigris_home_secret)
    training = BenchmarkMaterial(MATERIAL).training_set(SOURCE_LANGUAGE)
    assert training is not None, "English has a Training set"
    copies = benchmark_folder / "test-sets"
    clips = kept_clips(training, shelf, copies)
    layouts = {
        clip["name"]: clip["layout"] for clip in json.loads((copies / training / "set.json").read_text())["clips"]
    }
    stored_outputs = StoredModelOutputsOnShelf(shelf, GpuModels.builds_of(TODAY.speech_model))
    on_the_mac = benchmark_folder / "stored-model-outputs"
    copied = stored_outputs.copied(clips, on_the_mac)
    unheard = [clip.name for clip in clips if clip.name not in copied]
    if unheard:
        sys.exit(
            f"{len(unheard)} Clips of the Training set have no Stored model outputs, {', '.join(unheard)}: make them "
            "first with scripts/bench make-stored-model-outputs eng_Latn training."
        )
    statistics = WordStatistics(WEIGHT, WORD_BONUS, KEPT_GUESSES, BEAM)
    turns: list[dict[str, Any]] = []
    voiceprints: list[np.ndarray] = []
    reference_words: list[dict[str, Any]] = []
    for number, kept in enumerate(clips, start=1):
        kept.seconds()
        outputs = stored_outputs.replaying_outputs(kept, on_the_mac)
        if outputs is None:
            sys.exit(
                f"{kept.name} has no Stored model outputs that replay for today's models: make them again first with "
                "scripts/bench make-stored-model-outputs eng_Latn training."
            )
        clip = ClipExamples(kept, outputs, layouts[kept.name])
        heard = benchmark_folder / HEARD_WORDS / f"{kept.name}.pickle"
        if not heard.exists():
            heard.parent.mkdir(parents=True, exist_ok=True)
            heard.write_bytes(pickle.dumps(heard_words(clip, statistics)))
        clip_turns, clip_voiceprints, clip_words = made(clip)
        turns += clip_turns
        voiceprints += clip_voiceprints
        reference_words += clip_words
        print(f"{number}/{len(clips)} {kept.name}: {len(clip_turns)} turn snapshots", flush=True)
    folder = benchmark_folder / EXAMPLES / VERSION
    folder.mkdir(parents=True, exist_ok=True)
    write(folder, "turns", turns)
    write(folder, "reference_words", reference_words)
    np.savez_compressed(folder / "voiceprints.npz", voiceprints=np.array(voiceprints))
    (folder / "summary.json").write_text(
        json.dumps(
            {
                "training_set": training,
                "clips": len(clips),
                "turn_snapshots": len(turns),
                "validation_meetings": list(VALIDATION_MEETINGS),
                # Each group's noise examples, about nobody, go by a stable hash of the clip's name.
                "noise_in_validation": sum(zlib.crc32(clip.name.encode()) % 4 == 0 for clip in clips),
            },
            indent=1,
        )
        + "\n"
    )
    print(f"Kept {len(turns)} turn snapshots of the Training set's {len(clips)} Clips in {folder}.")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
