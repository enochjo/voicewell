import asyncio
import contextlib
import io
import math
import re
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from voicewell.benchmark import RATE, Caption, MicOff, Played, Room, RoomPhone, ShownIn, Spoken, Stopped, StoredRoom
from voicewell.benchmark.command import Outside, bench_command
from voicewell.session.ids import VoiceNumber
from voicewell.session.listener.fake import FakeListener, Said, sound_at
from voicewell.session.writer.fake import FakeWriter
from voicewell.shared.anthropic.fake import FakeAnthropic
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.languages import Language
from voicewell.test_benchmark import never_asked

SOON_SECONDS = 3.0
JOINED_WITHIN_SECONDS = 0.3

type Items = Sequence[object] | Iterator[Sequence[object]] | None

ENGLISH, KOREAN, KHMER = Language("eng_Latn"), Language("kor_Hang"), Language("khm_Khmr")
MORNING = Spoken("Bob", ENGLISH, "Good morning.", 0.0, 1.0)
QUESTION = Spoken("Ann", ENGLISH, "Do you want tea or coffee?", 2.0, 4.0)
TEA = Spoken("Bob", ENGLISH, "Tea.", 4.0, 4.5)
AND_YOU = Spoken("Ann", ENGLISH, "And you?", 4.5, 5.5)
TEA_TIME = (MORNING, QUESTION, TEA, AND_YOU)
MORNING_SHOWN = Caption(VoiceNumber(2), "Good morning.", 0.0, 1.0, 1.5)


class TestReading:
    def test_one_persons_words_shown_under_another_fail_right_person_for_both(self, tmp_path: Path) -> None:
        mixed = Caption(VoiceNumber(1), "Do you want tea or coffee tea and you", 2.0, 5.5, 7.5)
        reader = [
            {"line": 1, "voice": 2, "understood": "He says good morning."},
            {"line": 2, "voice": 1, "understood": "Do you want tea or coffee, tea, and you?"},
        ]
        judge = [
            judged(0, lines=[1], grade=2),
            judged(1, lines=[2], grade=2),
            judged(2, lines=[2], grade=2),
            judged(3, lines=[2], grade=2),
        ]

        said = reads(tmp_path, TEA_TIME, [MORNING_SHOWN, mixed], reader=reader, judge=judge)

        assert row_of_tea(said) == ["4", "0", "25%", "100%", "100%", "25%", "2.5 (most 3.5)"]
        (tea,) = worst(said, naming="Tea.")
        assert "Bob" in tea
        assert re.search(r"Ann.*Do you want tea or coffee tea and you", tea) is not None

    def test_turns_each_shown_under_who_said_them_are_all_right(self, tmp_path: Path) -> None:
        captions = [
            MORNING_SHOWN,
            Caption(VoiceNumber(1), "Do you want tea or coffee?", 2.0, 4.0, 5.0),
            Caption(VoiceNumber(2), "Tea.", 4.0, 4.5, 6.5),
            Caption(VoiceNumber(1), "And you?", 4.5, 5.5, 8.5),
        ]
        reader = [
            {"line": number, "voice": voice, "understood": f"Line {number} as understood"}
            for number, voice in ((1, 2), (2, 1), (3, 2), (4, 1))
        ]
        judge = [judged(turn, lines=[turn + 1], grade=2) for turn in range(4)]

        said = reads(tmp_path, TEA_TIME, captions, reader=reader, judge=judge)

        assert row_of_tea(said) == ["4", "0", "100%", "100%", "100%", "100%", "1.5 (most 3.0)"]
        assert worst(said, naming="") == []

    def test_a_turn_shown_under_two_people_and_a_caption_nobody_said_both_count_against_the_room(
        self, tmp_path: Path
    ) -> None:
        captions = [
            Caption(VoiceNumber(1), "Thanks for watching.", 0.0, 0.4, 3.0),
            MORNING_SHOWN,
            Caption(VoiceNumber(1), "Do you want tea or coffee?", 2.0, 4.0, 5.0),
            Caption(VoiceNumber(2), "Tea or coffee?", 3.0, 4.0, 5.5),
        ]
        reader = [
            {"line": number, "voice": each.voice, "understood": f"Retold: {each.text}"}
            for number, each in enumerate(captions, 1)
        ]
        judge = [judged(0, lines=[2], grade=2), judged(1, lines=[3, 4], grade=2)]

        said = reads(tmp_path, (MORNING, QUESTION), captions, reader=reader, judge=judge)

        assert row_of_tea(said) == ["2", "1", "33%", "100%", "100%", "50%", "1.0 (most 1.5)"]
        assert len(worst(said, naming="Thanks for watching.")) == 1

    def test_a_turn_is_never_found_in_what_was_said_at_another_time(self, tmp_path: Path) -> None:
        later = Spoken("Bob", ENGLISH, "Good morning again.", 40.0, 41.0)
        captions = [Caption(VoiceNumber(2), "Good morning again.", 40.0, 41.0, 42.5)]
        reader = [{"line": 1, "voice": 2, "understood": "He says good morning again."}]
        judge = [judged(0, lines=[1], grade=2), judged(1, lines=[1], grade=2)]

        said = reads(tmp_path, (MORNING, later), captions, reader=reader, judge=judge)

        assert row_of_tea(said) == ["2", "0", "50%", "50%", "50%", "50%", "1.5 (most 1.5)"]

    def test_a_room_that_showed_nothing_still_has_its_row_and_is_saved(self, tmp_path: Path) -> None:
        said = reads(tmp_path, (MORNING,), [], reader=[], judge=[judged(0, lines=[], grade=0)])

        assert row_of_tea(said) == ["1", "0", "0%", "0%", "0%", "0%", "no caption"]
        assert len(worst(said, naming="Good morning.")) == 1
        assert "Good morning." in (tmp_path / "tea.read").read_text()

    @pytest.mark.parametrize(
        ("reader_says", "left_out"),
        [([], "line 1"), ([{"line": 1, "voice": 2, "understood": "He asks for tea."}], "turn 0"), (None, "no answer")],
    )
    def test_a_room_haiku_doesnt_wholly_answer_for_stops_the_reading_and_those_before_it_are_reported(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        *,
        reader_says: Sequence[object] | None,
        left_out: str,
    ) -> None:
        for name, said, caption in (
            ("first", MORNING, MORNING_SHOWN),
            ("second", TEA, Caption(VoiceNumber(2), "Tea.", 4.0, 4.5, 6.5)),
        ):
            StoredRoom(tmp_path / name).keep_played(Played(name, (said,), (ShownIn(ENGLISH, (caption,)),)))
        haiku = a_haiku(
            reader={
                "Good morning.": [{"line": 1, "voice": 2, "understood": "He says good morning."}],
                "Tea.": reader_says,
            },
            judge={"He says good morning.": [judged(0, lines=[1], grade=2)], "He asks for tea.": []},
        )

        with pytest.raises(Stopped, match=f"second.*{left_out}"):
            runs_bench(["read", str(tmp_path / "first"), str(tmp_path / "second")], FakeListener([]), haiku)

        assert "| first | English | English | 1 | 0 | 100% |" in capsys.readouterr().out

    def test_haiku_is_asked_again_for_what_it_left_out(self, tmp_path: Path) -> None:
        said = reads(
            tmp_path,
            (MORNING,),
            [MORNING_SHOWN],
            reader=iter([[], [{"line": 1, "voice": 2, "understood": "He says good morning."}]]),
            judge=iter([[], [judged(0, lines=[1], grade=2)]]),
        )

        assert row_of_tea(said)[:3] == ["1", "0", "100%"]


GREETINGS = (Said("Ann", 0.5, "good morning everyone", 0.1), Said("Bob", 3.0, "안녕하세요 시작할까요", 0.1))


class TestPlaying:
    def test_a_room_is_played_through_a_session_and_its_readers_scored(self, tmp_path: Path) -> None:
        room = recorded(tmp_path, GREETINGS, [RoomPhone(0.0, 0.0, ()), RoomPhone(0.05, 0.25, ())])
        haiku = a_haiku(
            reader={
                "[eng_Latn]": [
                    {"line": 1, "voice": 1, "understood": "In English: good morning, everyone"},
                    {"line": 2, "voice": 2, "understood": "In English: hello, shall we start?"},
                ],
                "[kor_Hang]": [
                    {"line": 1, "voice": 1, "understood": "In Korean: good morning, everyone"},
                    {"line": 2, "voice": 2, "understood": "In Korean: hello, shall we start?"},
                ],
                "[khm_Khmr]": [
                    {"line": 1, "voice": 1, "understood": "In Khmer: good morning, someone"},
                    {"line": 2, "voice": 1, "understood": "In Khmer: hello, shall we start?"},
                ],
            },
            judge={
                "In English: ": [judged(0, lines=[1], grade=2), judged(1, lines=[2], grade=2)],
                "In Korean: ": [judged(0, lines=[1], grade=2), judged(1, lines=[2], grade=2)],
                "In Khmer: ": [judged(0, lines=[1], grade=1), judged(1, lines=[2], grade=2)],
            },
        )

        bench(["play", str(room)], a_listener(GREETINGS), haiku)
        said = bench(["read", str(room)], a_listener(GREETINGS), haiku)

        table = [line.split(" | ") for line in said.splitlines() if line.startswith("| greetings")]
        assert [" | ".join(cells[1:-1]) for cells in table] == [
            "all translated |  | 4 | 0 | 50% | 75% | 100% | 75%",
            "English | English | 1 | 0 | 100% | 100% | 100% | 100%",
            "English | Korean | 1 | 0 | 100% | 100% | 100% | 100%",
            "Khmer | English | 1 | 0 | 0% | 0% | 100% | 100%",
            "Khmer | Korean | 1 | 0 | 0% | 100% | 100% | 0%",
            "Korean | English | 1 | 0 | 100% | 100% | 100% | 100%",
            "Korean | Korean | 1 | 0 | 100% | 100% | 100% | 100%",
        ]

    def test_a_phone_on_a_shaky_link_is_heard_in_order_and_without_falling_behind(self, tmp_path: Path) -> None:
        room = recorded(tmp_path, GREETINGS, [RoomPhone(2.0, 0.25, ())])
        listener = a_listener([replace(said, at=said.at + 2.0) for said in GREETINGS])

        bench(["play", str(room)], listener, FakeAnthropic({}))

        captions = shown_in(ENGLISH, room)
        assert [caption.text for caption in captions] == ["good morning everyone", "[eng_Latn] 안녕하세요 시작할까요"]
        assert [caption.start for caption in captions] == pytest.approx([2.5, 5.0], abs=0.5)
        assert [caption.shown_at - caption.end < SOON_SECONDS for caption in captions] == [True, True]

    def test_nothing_said_while_a_phones_mic_is_off_is_heard(self, tmp_path: Path) -> None:
        script = (*GREETINGS, Said("Ann", 6.0, "shall we", 0.1))
        room = recorded(tmp_path, script, [RoomPhone(0.0, 0.0, (MicOff(2.5, 5.5),))])

        bench(["play", str(room)], a_listener(script), FakeAnthropic({}))

        captions = shown_in(ENGLISH, room)
        assert [caption.text for caption in captions] == ["good morning everyone", "shall we"]
        assert [caption.start for caption in captions] == pytest.approx([0.5, 6.0], abs=0.5)

    def test_a_room_whose_session_breaks_down_is_never_kept_as_played(self, tmp_path: Path) -> None:
        room = recorded(tmp_path, GREETINGS, [RoomPhone(0.0, 0.0, ())])

        with pytest.raises(Stopped, match="greetings"):
            bench(["play", str(room)], a_listener(GREETINGS, fails_from=2.5), FakeAnthropic({}))

        assert not StoredRoom(room).played_file.exists()


def a_listener(script: Sequence[Said], *, fails_from: float = math.inf) -> FakeListener:
    heard = [replace(said, at=said.at + JOINED_WITHIN_SECONDS) for said in script]
    return FakeListener(heard, fails_from=fails_from)


def a_haiku(*, reader: Mapping[str, Items], judge: Mapping[str, Items]) -> FakeAnthropic:
    def answering(about: Mapping[str, Items]) -> Callable[[str], Mapping[str, object] | None]:
        def answer(given: str) -> Mapping[str, object] | None:
            (items,) = (each for words, each in about.items() if words in given)
            items = next(items) if isinstance(items, Iterator) else items
            return None if items is None else {"items": items}

        return answer

    return FakeAnthropic({"understood": answering(reader), "grade": answering(judge)})


def judged(turn: int, *, lines: Sequence[int], grade: int) -> Mapping[str, object]:
    return {"turn": turn, "lines": lines, "why": "as written by hand", "grade": grade}


def reads(
    folder: Path,
    spoken: tuple[Spoken, ...],
    captions: Sequence[Caption],
    *,
    reader: Items,
    judge: Items,
) -> str:
    room = folder / "tea"
    StoredRoom(room).keep_played(Played("tea", spoken, (ShownIn(ENGLISH, tuple(captions)),)))
    return bench(["read", str(room)], FakeListener([]), a_haiku(reader={"": reader}, judge={"": judge}))


def bench(arguments: Sequence[str], listener: FakeListener, haiku: FakeAnthropic) -> str:
    with contextlib.redirect_stdout(io.StringIO()) as said:
        runs_bench(arguments, listener, haiku)
    return said.getvalue()


def runs_bench(arguments: Sequence[str], listener: FakeListener, haiku: FakeAnthropic) -> None:
    clock = SystemClock()

    outside = Outside(
        lambda: listener,
        lambda: FakeWriter(clock, 0.1),
        lambda: haiku,
        never_asked,
        never_asked,
        clock,
        Path("no rooms are made"),
    )
    asyncio.run(bench_command(arguments, outside))


def recorded(folder: Path, script: Sequence[Said], phones: Sequence[RoomPhone]) -> Path:
    room = folder / "greetings"
    moments = np.arange(round(script[-1].end * RATE)) / RATE
    sound = np.stack([sound_at(script, f"phone {number}")(moments) for number in range(len(phones))], axis=1)
    languages = {"Ann": ENGLISH, "Bob": KOREAN}
    spoken = tuple(Spoken(said.speaker, languages[said.speaker], said.words, said.at, said.end) for said in script)
    StoredRoom(room).keep(Room(tuple(phones), spoken), sound / 32768)
    return room


def row_of_tea(said: str) -> list[str]:
    (row,) = (line for line in said.splitlines() if line.startswith("| tea | English | English |"))
    return [cell.strip() for cell in row.split("|")[4:-1]]


def worst(said: str, *, naming: str) -> list[str]:
    _table, *paragraphs = said.strip().split("\n\n")
    return [each for each in paragraphs[1:] if naming in each]


def shown_in(language: Language, room: Path) -> Sequence[Caption]:
    return next(shown.captions for shown in StoredRoom(room).played().shown if shown.language == language)
