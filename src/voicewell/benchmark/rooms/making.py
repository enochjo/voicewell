import math
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path

import numpy as np
import numpy.typing as npt
import pyroomacoustics
import soundfile

from voicewell.benchmark import Room, Spoken
from voicewell.benchmark.rooms import Stopped
from voicewell.benchmark.rooms.cloner import RATE, Cloner
from voicewell.benchmark.rooms.script import Line, Person, Script
from voicewell.session.config import shipped_config
from voicewell.shared.wire import written

__all__ = ["make"]

_LISTENED_TO_AT_ONCE = RATE // 50
_QUIETER_THAN_SPEECH_DECIBELS = 25
_LONGER_THAN_A_CLICK = 5
_GOES_ON_SECONDS = 1.5

_ROOM_METRES = (6.0, 5.0, 2.7)
_ECHO_SECONDS = 0.4
_MOST_ECHOES = 17
_PHONES_FROM_THE_MIDDLE = 1.4
_PERSON_FROM_PHONE = 0.6
_BETWEEN_PEOPLE = math.radians(40)
_MIDDLE_OF_THE_TABLE = (3.0, 2.5, 0.78)
_MOUTH_ABOVE_THE_TABLE = (0.0, 0.0, 0.42)

_QUIETER_PHONES_DECIBELS = (0, 9, 3, 12, 6)
_NOISE_BELOW_SPEECH_DECIBELS = 15
_LOUDEST_ON_A_PHONE = 0.5

type _Numbers = npt.NDArray[np.float64]


@dataclass(frozen=True)
class _Turn:
    line: Line
    speech: _Numbers
    start: float

    @property
    def end(self) -> float:
        return self.start + len(self.speech) / RATE


def make(script: Script, cloner: Cloner, folder: Path) -> Room:
    _refuse_one_voice_for_two_people(script.people, cloner)
    turns = _in_turn(script.lines, cloner)
    folder.mkdir(parents=True, exist_ok=True)
    soundfile.write(folder / f"{script.name}.flac", _heard(script, turns), RATE, subtype="PCM_16")
    room = Room(
        tuple(phone.link for phone in script.phones),
        tuple(
            Spoken(turn.line.person.name, turn.line.person.language, turn.line.text, turn.start, turn.end)
            for turn in turns
        ),
    )
    (folder / f"{script.name}.json").write_text(written(room))
    return room


def _refuse_one_voice_for_two_people(people: Sequence[Person], cloner: Cloner) -> None:
    voices = {person: np.array(cloner.voiceprint(person.sounds_like)) for person in people}
    one_person = shipped_config().voices.one_person
    for one, other in combinations(people, 2):
        alike = voices[one] @ voices[other] / (np.linalg.norm(voices[one]) * np.linalg.norm(voices[other]))
        if alike >= one_person:
            raise Stopped(
                f"{one.name} and {other.name} would sound like one person: {one.sounds_like} and {other.sounds_like} "
                f"are {alike:.0%} alike. Give one of them another recording."
            )


def _in_turn(lines: Sequence[Line], cloner: Cloner) -> list[_Turn]:
    turns: list[_Turn] = []
    start = quiet_from = 0.0
    for line in lines:
        start = max(start, quiet_from + line.after)
        turn = _Turn(line, _only_speech(cloner.says(line.text, like=line.person.sounds_like)), start)
        quiet_from = max(quiet_from, turn.end)
        turns.append(turn)
    return turns


def _only_speech(clip: npt.NDArray[np.float32]) -> _Numbers:
    frames = (
        clip[: len(clip) // _LISTENED_TO_AT_ONCE * _LISTENED_TO_AT_ONCE]
        .reshape(-1, _LISTENED_TO_AT_ONCE)
        .astype(np.float64)
    )
    loudness = np.sqrt((frames**2).mean(axis=1))
    loud = loudness > np.percentile(loudness, 95) * _ratio(-_QUIETER_THAN_SPEECH_DECIBELS)
    speaking = np.flatnonzero(np.lib.stride_tricks.sliding_window_view(loud, _LONGER_THAN_A_CLICK).all(axis=1))
    speech = frames[speaking[0] : speaking[-1] + _LONGER_THAN_A_CLICK]
    even: _Numbers = speech.ravel() / np.sqrt((speech**2).mean())
    return even


def _heard(script: Script, turns: Sequence[_Turn]) -> _Numbers:
    samples = round((max(turn.end for turn in turns) + _GOES_ON_SECONDS) * RATE)
    speech = _speech_at_phones(script, turns, samples)
    speech *= _LOUDEST_ON_A_PHONE / np.abs(speech).max()
    noise = _hum(speech.shape) * np.sqrt((speech**2).mean()) * _ratio(-_NOISE_BELOW_SPEECH_DECIBELS)
    heard: _Numbers = (speech + noise) * _ratio(-np.resize(_QUIETER_PHONES_DECIBELS, len(script.phones)))
    for number, phone in enumerate(script.phones):
        for start, end in phone.muted:
            heard[round(start * RATE) : round(end * RATE), number] = 0
    return heard


def _speech_at_phones(script: Script, turns: Sequence[_Turn], samples: int) -> _Numbers:
    absorption, echoes = pyroomacoustics.inverse_sabine(_ECHO_SECONDS, _ROOM_METRES)
    room = pyroomacoustics.ShoeBox(
        _ROOM_METRES,
        fs=RATE,
        materials=pyroomacoustics.Material(absorption),
        max_order=min(echoes, _MOST_ECHOES),
    )
    microphones = []
    for number in range(len(script.phones)):
        way = 2 * math.pi * number / len(script.phones)
        phone = _MIDDLE_OF_THE_TABLE + _PHONES_FROM_THE_MIDDLE * _towards(way)
        microphones.append(phone)
        beside = [person for person in script.people if person.by_phone == number]
        for seat, person in enumerate(beside):
            turned = way + (seat - (len(beside) - 1) / 2) * _BETWEEN_PEOPLE
            mouth = phone + _PERSON_FROM_PHONE * _towards(turned) + _MOUTH_ABOVE_THE_TABLE
            room.add_source(mouth, signal=_all_said_by(person, turns, samples))
    room.add_microphone_array(np.array(microphones).T)
    room.simulate()
    heard: _Numbers = room.mic_array.signals.T[:samples]
    return heard


def _towards(way: float) -> _Numbers:
    return np.array([math.cos(way), math.sin(way), 0.0])


def _all_said_by(person: Person, turns: Sequence[_Turn], samples: int) -> _Numbers:
    said = np.zeros(samples)
    for turn in turns:
        if turn.line.person == person:
            start = round(turn.start * RATE)
            said[start : start + len(turn.speech)] += turn.speech
    return said


def _hum(shape: tuple[int, ...]) -> _Numbers:
    hiss = np.fft.rfft(np.random.default_rng(0).standard_normal(shape), axis=0)
    pitches = np.fft.rfftfreq(shape[0], 1 / RATE)[:, None]
    hum = np.fft.irfft(hiss / np.sqrt(np.maximum(pitches, 50)), shape[0], axis=0)
    even: _Numbers = hum / hum.std()
    return even


def _ratio(decibels: npt.ArrayLike) -> _Numbers:
    ratio: _Numbers = 10 ** (np.asarray(decibels) / 20)
    return ratio
