import asyncio
import contextlib
import io
import json
import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import replace
from pathlib import Path

import httpx2
import numpy as np
import pytest

from voicewell.benchmark import Caption, MicOff, Played, Room, RoomPhone, ShownIn, Spoken, Stopped, StoredRoom
from voicewell.benchmark.command import Outside, bench_command
from voicewell.session.config import SHIPPED_CONFIG
from voicewell.session.hearing.listener.fake import FakeListener, Said, sound_at
from voicewell.session.phones.captions.writer.fake import FakeWriter
from voicewell.shared.anthropic import Anthropic
from voicewell.shared.clock.adapter import SystemClock
from voicewell.test_benchmark import never_asked

RECORDED_AT = 16_000
SOON_SECONDS = 3.0
JOINED_WITHIN_SECONDS = 0.3

type Answers = Mapping[str, Sequence[object] | Iterator[Sequence[object]] | None]

ENGLISH, KOREAN, KHMER = "eng_Latn", "kor_Hang", "khm_Khmr"
MORNING = Spoken("Bob", ENGLISH, "Good morning.", 0.0, 1.0)
QUESTION = Spoken("Ann", ENGLISH, "Do you want tea or coffee?", 2.0, 4.0)
TEA = Spoken("Bob", ENGLISH, "Tea.", 4.0, 4.5)
AND_YOU = Spoken("Ann", ENGLISH, "And you?", 4.5, 5.5)
TEA_TIME = (MORNING, QUESTION, TEA, AND_YOU)
MORNING_SHOWN = Caption(2, "Good morning.", ("good morning",), 0.0, 1.0, 1.5)


class TestReading:
    def test_one_persons_words_shown_under_another_fail_right_person_for_both(self, tmp_path: Path) -> None:
        mixed = Caption(1, "Do you want tea or coffee tea and you", ("do you want tea",), 2.0, 5.5, 7.5)
        haiku: Answers = {
            "You read only English": [
                {"line": 1, "voice": 2, "understood": "He says good morning."},
                {"line": 2, "voice": 1, "understood": "Do you want tea or coffee, tea, and you?"},
            ],
            "He says good morning.": [
                judged(0, lines=[1], grade=2),
                judged(1, lines=[2], grade=2),
                judged(2, lines=[2], grade=2),
                judged(3, lines=[2], grade=2),
            ],
        }

        said = reads(tmp_path, TEA_TIME, [MORNING_SHOWN, mixed], haiku=haiku)

        assert row_of_tea(said) == ["4", "0", "25%", "100%", "100%", "25%", "2.5 (most 3.5)"]
        (tea,) = worst(said, naming="Tea.")
        assert "Bob" in tea
        assert re.search(r"Ann.*Do you want tea or coffee tea and you", tea)

    def test_turns_each_shown_under_who_said_them_are_all_right(self, tmp_path: Path) -> None:
        captions = [
            MORNING_SHOWN,
            Caption(1, "Do you want tea or coffee?", (), 2.0, 4.0, 5.0),
            Caption(2, "Tea.", (), 4.0, 4.5, 6.5),
            Caption(1, "And you?", (), 4.5, 5.5, 8.5),
        ]
        haiku: Answers = {
            "You read only English": [
                {"line": number, "voice": voice, "understood": f"Line {number} as understood"}
                for number, voice in ((1, 2), (2, 1), (3, 2), (4, 1))
            ],
            "Line 1 as understood": [judged(turn, lines=[turn + 1], grade=2) for turn in range(4)],
        }

        said = reads(tmp_path, TEA_TIME, captions, haiku=haiku)

        assert row_of_tea(said) == ["4", "0", "100%", "100%", "100%", "100%", "1.5 (most 3.0)"]
        assert worst(said, naming="") == []

    def test_a_turn_shown_under_two_people_is_wrong_and_a_caption_nobody_said_counts_against_the_room(
        self, tmp_path: Path
    ) -> None:
        captions = [
            MORNING_SHOWN,
            Caption(1, "Do you want tea or coffee?", (), 2.0, 4.0, 5.0),
            Caption(2, "Tea or coffee?", (), 3.0, 4.0, 5.0),
            Caption(1, "Thanks for watching.", (), 1.2, 1.8, 3.0),
        ]
        haiku: Answers = {
            "You read only English": [
                {"line": number, "voice": each.voice, "understood": f"Retold: {each.text}"}
                for number, each in enumerate(captions, 1)
            ],
            "Retold: Good morning.": [judged(0, lines=[1], grade=2), judged(1, lines=[2, 3], grade=2)],
        }

        said = reads(tmp_path, (MORNING, QUESTION), captions, haiku=haiku)

        assert row_of_tea(said) == ["2", "1", "33%", "100%", "100%", "50%", "0.8 (most 1.0)"]
        assert len(worst(said, naming="Thanks for watching.")) == 1

    def test_a_turn_is_never_found_in_what_was_said_at_another_time(self, tmp_path: Path) -> None:
        later = Spoken("Bob", ENGLISH, "Good morning again.", 40.0, 41.0)
        captions = [Caption(2, "Good morning again.", (), 40.0, 41.0, 42.5)]
        haiku: Answers = {
            "You read only English": [{"line": 1, "voice": 2, "understood": "He says good morning again."}],
            "He says good morning again.": [judged(0, lines=[1], grade=2), judged(1, lines=[1], grade=2)],
        }

        said = reads(tmp_path, (MORNING, later), captions, haiku=haiku)

        assert row_of_tea(said) == ["2", "0", "50%", "50%", "50%", "50%", "1.5 (most 1.5)"]

    def test_a_room_that_showed_nothing_still_has_its_row_and_is_saved(self, tmp_path: Path) -> None:
        haiku: Answers = {"You read only English": [], '"retold": []': [judged(0, lines=[], grade=0)]}

        said = reads(tmp_path, (MORNING,), [], haiku=haiku)

        assert row_of_tea(said) == ["1", "0", "0%", "0%", "0%", "0%", "no caption"]
        assert len(worst(said, naming="Good morning.")) == 1
        assert "Good morning." in (tmp_path / "tea.read").read_text()

    @pytest.mark.parametrize(
        ("reader_says", "left_out"),
        [([], "line 1"), ([{"line": 1, "voice": 2, "understood": "He asks for tea."}], "turn 0"), (None, "no answer")],
    )
    def test_a_room_haiku_doesnt_wholly_answer_for_is_an_error_and_those_read_before_it_are_still_reported(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        *,
        reader_says: Sequence[object] | None,
        left_out: str,
    ) -> None:
        for name, said, caption in (
            ("first", MORNING, MORNING_SHOWN),
            ("second", TEA, Caption(2, "Tea.", (), 4.0, 4.5, 6.5)),
        ):
            StoredRoom(tmp_path / name).keep_played(Played(name, (said,), (ShownIn(ENGLISH, (caption,)),)))
        haiku: Answers = {
            "Voice 2: Good morning.": [{"line": 1, "voice": 2, "understood": "He says good morning."}],
            "He says good morning.": [judged(0, lines=[1], grade=2)],
            "Voice 2: Tea.": reader_says,
            "He asks for tea.": [],
        }

        with pytest.raises(Stopped, match=f"second.*{left_out}"):
            runs_bench(["read", str(tmp_path / "first"), str(tmp_path / "second")], FakeListener([]), haiku)

        assert "| first | English | English | 1 | 0 | 100% |" in capsys.readouterr().out

    def test_haiku_is_asked_again_for_what_it_left_out(self, tmp_path: Path) -> None:
        said = reads(
            tmp_path,
            (MORNING,),
            [MORNING_SHOWN],
            haiku={
                "Voice 2: Good morning.": iter([[], [{"line": 1, "voice": 2, "understood": "He says good morning."}]]),
                "He says good morning.": iter([[], [judged(0, lines=[1], grade=2)]]),
            },
        )

        assert row_of_tea(said)[:3] == ["1", "0", "100%"]


GREETINGS = (Said("Ann", 0.5, "good morning everyone", 0.1), Said("Bob", 3.0, "안녕하세요 시작할까요", 0.1))


class TestPlaying:
    def test_a_room_is_played_through_a_session_and_its_readers_scored(self, tmp_path: Path) -> None:
        room = recorded(tmp_path, GREETINGS, [RoomPhone(0.0, 0.0, ()), RoomPhone(0.05, 0.25, ())])
        haiku: Answers = {
            "You read only English": [
                {"line": 1, "voice": 1, "understood": "In English: good morning, everyone"},
                {"line": 2, "voice": 2, "understood": "In English: hello, shall we start?"},
            ],
            "You read only Korean": [
                {"line": 1, "voice": 1, "understood": "In Korean: good morning, everyone"},
                {"line": 2, "voice": 2, "understood": "In Korean: hello, shall we start?"},
            ],
            "You read only Khmer": [
                {"line": 1, "voice": 1, "understood": "In Khmer: good morning, someone"},
                {"line": 2, "voice": 1, "understood": "In Khmer: hello, shall we start?"},
            ],
            "In English: ": [judged(0, lines=[1], grade=2), judged(1, lines=[2], grade=2)],
            "In Korean: ": [judged(0, lines=[1], grade=2), judged(1, lines=[2], grade=2)],
            "In Khmer: ": [judged(0, lines=[1], grade=1), judged(1, lines=[2], grade=2)],
        }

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
        room = recorded(tmp_path, GREETINGS, [RoomPhone(0.05, 0.25, ())])
        listener = a_listener(GREETINGS)

        bench(["play", str(room)], listener, {})

        captions = shown_in(ENGLISH, room)
        assert [caption.text for caption in captions] == ["good morning everyone", "[eng_Latn] 안녕하세요 시작할까요"]
        assert [caption.start for caption in captions] == pytest.approx([0.5, 3.0], abs=0.5)
        assert all(caption.shown_at - caption.end < SOON_SECONDS for caption in captions)

    def test_nothing_said_while_a_phones_mic_is_off_is_heard(self, tmp_path: Path) -> None:
        script = (*GREETINGS, Said("Ann", 6.0, "shall we", 0.1))
        room = recorded(tmp_path, script, [RoomPhone(0.0, 0.0, (MicOff(2.5, 5.5),))])

        bench(["play", str(room)], a_listener(script), {})

        captions = shown_in(ENGLISH, room)
        assert [caption.text for caption in captions] == ["good morning everyone", "shall we"]
        assert [caption.start for caption in captions] == pytest.approx([0.5, 6.0], abs=0.5)

    def test_a_room_is_played_by_the_config_asked_for(self, tmp_path: Path) -> None:
        room = recorded(tmp_path, GREETINGS[:1], [RoomPhone(0.0, 0.0, ())])
        short = {"longest_seconds": 1.0, "carries_on_until_seconds": 0.0}
        short_turns = tmp_path / "short turns.toml"
        short_turns.write_text(
            re.sub(
                r"(?m)^(longest_seconds|carries_on_until_seconds) = .*$",
                lambda entry: f"{entry[1]} = {short[entry[1]]}",
                SHIPPED_CONFIG.read_text(),
            )
        )

        bench(["play", "--config", str(short_turns), str(room)], a_listener(GREETINGS), {})

        assert [caption.text for caption in shown_in(ENGLISH, room)] == ["good morning", "everyone"]


def a_listener(script: Sequence[Said]) -> FakeListener:
    return FakeListener([replace(said, at=said.at + JOINED_WITHIN_SECONDS) for said in script])


def judged(turn: int, *, lines: Sequence[int], grade: int) -> Mapping[str, object]:
    return {"turn": turn, "lines": lines, "why": "as written by hand", "grade": grade}


def reads(
    folder: Path,
    spoken: tuple[Spoken, ...],
    captions: Sequence[Caption],
    *,
    haiku: Answers,
) -> str:
    room = folder / "tea"
    StoredRoom(room).keep_played(Played("tea", spoken, (ShownIn(ENGLISH, tuple(captions)),)))
    return bench(["read", str(room)], FakeListener([]), haiku)


def bench(arguments: Sequence[str], listener: FakeListener, haiku: Answers) -> str:
    with contextlib.redirect_stdout(io.StringIO()) as said:
        runs_bench(arguments, listener, haiku)
    return said.getvalue()


def runs_bench(arguments: Sequence[str], listener: FakeListener, haiku: Answers) -> None:
    clock = SystemClock()

    def answer(request: httpx2.Request) -> httpx2.Response:
        asked = json.loads(request.content)
        (items,) = (each for about, each in haiku.items() if about in asked["system"] + asked["messages"][0]["content"])
        if items is None:
            return httpx2.Response(400)
        if isinstance(items, Iterator):
            items = next(items)
        return httpx2.Response(
            200,
            json={
                "content": [{"type": "text", "text": json.dumps({"items": items})}],
                "stop_reason": "end_turn",
                "usage": {"input_tokens": 1, "output_tokens": 1},
            },
        )

    outside = Outside(
        lambda: listener,
        lambda _entries: FakeWriter(clock, 0.1),
        lambda: Anthropic("key", clock, model="the fake", made=lambda: httpx2.MockTransport(answer)),
        never_asked,
        never_asked,
        clock,
        Path("no rooms are made"),
    )
    asyncio.run(bench_command(arguments, outside))


def recorded(folder: Path, script: Sequence[Said], phones: Sequence[RoomPhone]) -> Path:
    room = folder / "greetings"
    moments = np.arange(round(script[-1].end * RECORDED_AT)) / RECORDED_AT
    sound = np.stack([sound_at(script, f"phone {number}")(moments) for number in range(len(phones))], axis=1)
    languages = {"Ann": ENGLISH, "Bob": KOREAN}
    spoken = tuple(Spoken(said.speaker, languages[said.speaker], said.words, said.at, said.end) for said in script)
    StoredRoom(room).keep(Room(tuple(phones), spoken), sound / 32768, RECORDED_AT)
    return room


def row_of_tea(said: str) -> list[str]:
    (row,) = (line for line in said.splitlines() if line.startswith("| tea | English | English |"))
    return [cell.strip() for cell in row.split("|")[4:-1]]


def worst(said: str, *, naming: str) -> list[str]:
    _table, *paragraphs = said.strip().split("\n\n")
    return [each for each in paragraphs[1:] if naming in each]


def shown_in(language: str, room: Path) -> Sequence[Caption]:
    return next(shown.captions for shown in StoredRoom(room).played().shown if shown.language == language)
