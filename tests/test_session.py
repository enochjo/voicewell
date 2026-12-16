"""A session, from the outside, entered two ways. Joining and the Front desk asks enter by its startup, put together
with the Listener's fake and the stepped clock: the asks are made as the Front desk makes them, and Stand-in Phones join
as Phones join. Everything heard enters by playing a table of Simulated Phones."""

import asyncio
import logging
from datetime import datetime, timedelta
from collections.abc import Awaitable, Callable, Mapping, Sequence

import httpx2
import pytest
from starlette.applications import Starlette

from voicewell.bubbles.translator.fake import FakeTranslator, said_in
from voicewell.clock.stepped import SteppedClock
from voicewell.group_voices import GroupVoices, RememberedVoice
from voicewell.home_shelf.fake import FakeHomeShelf
from voicewell.hearing.listener.fake import FakeListener, Said, sound_at
from voicewell.phone_link import (
    Arrival,
    ArrivalWithHostPass,
    ArrivalWithInvite,
    Close,
    GuestsPhone,
    HostsPhone,
    SessionEnded,
    SessionLanguages,
    ShownWord,
    VoiceNamed,
    VoicesNotRead,
)
from voicewell.played_table import (
    TODAYS_BUBBLE_DIALS,
    Bubble,
    TODAYS_DIALS,
    Dials,
    ClosedAs,
    ClosedBySession,
    LineSaved,
    PlayedTable,
    Received,
    SimulatedPhone,
    StandInPhones,
    play_table,
)
from voicewell.renting import HOST_PASS_ASK, INVITE_ASK, HostPassAnswer
from voicewell.startups.session_gpu import SessionGpu, session_gpu

SHARED_SECRET = "shared-secret-1"
ENGLISH = frozenset({"eng_Latn"})
KOREAN = frozenset({"kor_Hang"})
# The models' builds the Listener's fake gives, which a session never asks for.
BUILDS = ("the Listener's fake",)


async def ask_host_pass(session: Starlette, shared_secret: str) -> HostPassAnswer | None:
    """The Host pass ask, carrying `shared_secret`, made of `session` once, as the Front desk makes it."""
    return await HOST_PASS_ASK.make("https://session.voicewell.test", shared_secret, httpx2.ASGITransport(app=session))


async def a_host_pass(session: Starlette) -> str:
    """A Host pass from `session`, asked for with its Shared secret, as the Front desk asks."""
    answer = await ask_host_pass(session, SHARED_SECRET)
    assert answer is not None
    return answer.host_pass


def play(
    script: Sequence[Said],
    phones: Mapping[str, SimulatedPhone],
    seconds: float,
    fails_at_beat: int | None = None,
    voices: GroupVoices | None = None,
    speakable: frozenset[str] = ENGLISH,
    names_at_the_end: Callable[[PlayedTable], Mapping[int, str]] = lambda _: {},
) -> PlayedTable:
    """A session that may hear spoken the languages `speakable`, English alone unless given, with Stand-in Phones
    playing each of `phones` at the table, by name, the first being the Host's Phone and the rest Guests' Phones, from
    the session's start until `seconds` after it, the Listener's fake hearing as `script` says, failing at the beat
    `fails_at_beat` if given; of the Group whose voices are `voices`, or of a Group that remembers nobody; the
    translator's fake answering each translation at once; its Transcript made by today's Dials. Once all is heard,
    the Host's Phone gives the Voice names `names_at_the_end` gives, none unless given."""
    played, _ = play_translating(
        script,
        phones,
        seconds,
        fails_at_beat=fails_at_beat,
        voices=voices,
        speakable=speakable,
        names_at_the_end=names_at_the_end,
    )
    return played


def play_translating(
    script: Sequence[Said],
    phones: Mapping[str, SimulatedPhone],
    seconds: float,
    translator_delay: float = 0.0,
    translator_fails: bool = False,
    fails_at_beat: int | None = None,
    voices: GroupVoices | None = None,
    dials: Dials = TODAYS_DIALS,
    speakable: frozenset[str] = ENGLISH,
    names_at_the_end: Callable[[PlayedTable], Mapping[int, str]] = lambda _: {},
) -> tuple[PlayedTable, FakeTranslator]:
    """A session played as `play` plays it, that may hear `speakable` spoken, its Transcript made by `dials`, today's
    unless given, and its Bubbles by today's Bubble dials, with the translator's fake answering each translation
    and each guess `translator_delay` seconds after it is asked for, failing each if `translator_fails`; and that fake,
    as the session left it."""
    listener = FakeListener(script, BUILDS, fails_at_beat=fails_at_beat)
    group = voices if voices is not None else GroupVoices.on_the_home_shelf(FakeHomeShelf(SteppedClock()), "a group")
    made: list[FakeTranslator] = []

    def translator(clock: SteppedClock) -> FakeTranslator:
        made.append(FakeTranslator(clock, translator_delay))
        made[0].fails = translator_fails
        return made[0]

    played = asyncio.run(
        play_table(
            listener,
            phones,
            seconds,
            group,
            translator,
            names_at_the_end,
            speakable,
            dials,
            bubble_dials=TODAYS_BUBBLE_DIALS,
        )
    )
    return played, made[0]


def shown_by(played: PlayedTable, phone: str, at: float | None = None) -> list[tuple[int, str]]:
    """Each line the Phone named `phone` showed at `at` seconds on the session's clock, by default at the end, or
    when it left, its Temporary voice and words, in the order shown."""
    showing = [shown for shown in played.shown[phone] if at is None or shown.at <= at][-1]
    return [(line.voice, text(line.words)) for line in showing.lines if isinstance(line, LineSaved)]


def the_hosts_phone_alone(
    script: Sequence[Said],
    phone: SimulatedPhone,
    seconds: float,
) -> list[tuple[int, str]]:
    """Each line shown at the end of a session played as `play` plays it, with `phone`, named "host", alone at the
    table, as the Host's Phone: its Temporary voice and words, in the order shown."""
    played = play(script, {"host": phone}, seconds)
    return shown_by(played, "host")


async def closed_with(phones: StandInPhones, arrival: Arrival) -> ClosedAs:
    """How the session closes the text connection of a Phone arriving with `arrival`, before telling it anything."""
    try:
        phone = await phones.arrive(arrival)
    except ClosedBySession as closed:
        return closed.close
    raise AssertionError(f"the Phone was told {phone.told} rather than closed")


def showings(played: PlayedTable) -> list[list[tuple[int | str, ...]]]:
    """Everything the Host's Phone showed, in turn, from when it was let in: each line it showed, in the order shown,
    a Saved line as its Temporary voice and words, and a Live line, which shows no voice, as "live" with its final
    words and then those that may still change."""
    return [
        [
            (line.voice, text(line.words))
            if isinstance(line, LineSaved)
            else ("live", text(line.final), text(line.provisional))
            for line in shown.lines
        ]
        for shown in played.shown["host"]
    ]


def reader_showings(played: PlayedTable, phone: str) -> list[list[str]]:
    """Every Bubble the Phone named `phone` showed, in turn, from when it was let in, as a reader in translation sees
    it: its translated words, then "• • •" while it shows the Speaking cue; only changes to its Bubbles count."""
    showings = [
        [
            " ".join(filter(None, (text(bubble.translated), "• • •" if bubble.speaking else "")))
            for bubble in shown.bubbles
        ]
        for shown in played.shown[phone]
    ]
    return [showing for before, showing in zip([None, *showings], showings, strict=False) if showing != before]


def asks_said(played: PlayedTable, label: str = "asked") -> list[str]:
    """What the Translation lane said of each ask labelled `label`, by default each Translation ask, in the order
    asked."""
    return [
        moment.explanation for moment in played.intestines if moment.lane == "Translation" and moment.label == label
    ]


def asked_about(played: PlayedTable) -> list[str]:
    """The words of each Translation ask, in the order asked, as the Translation lane says them."""
    return [said.split('"')[1] for said in asks_said(played)]


def text(words: Sequence[ShownWord]) -> str:
    """`words` as one line of text, each followed by one space but the last, a Guessed word in square brackets."""
    return " ".join(f"[{word.text}]" if word.kind == "guessed" else word.text for word in words)


def a_session(clock: SteppedClock, stop_at: datetime | None = None) -> SessionGpu:
    """A session, as its startup puts it together, hearing through the Listener's fake, which hears
    nothing, on the stepped clock `clock`, its GPU stopped by RunPod at `stop_at`, unless given a while off."""
    return session_gpu(
        SHARED_SECRET,
        FakeListener([], BUILDS),
        clock,
        GroupVoices.on_the_home_shelf(FakeHomeShelf(SteppedClock()), "a group"),
        FakeTranslator(clock, delay=0),
        stop_at or a_while_off(clock),
    )


def a_while_off(clock: SteppedClock) -> datetime:
    """A time long after `clock`'s now, past any test's end."""
    return clock.now() + timedelta(days=1)


class TestJoining:
    def test_the_hosts_phone_and_the_front_desk_are_told_the_invite_and_a_guests_phone_that_arrives_with_it_is_let_in(
        self,
    ) -> None:
        async def joining() -> None:
            clock = SteppedClock()
            session = a_session(clock).web_interface
            async with StandInPhones(session, clock, clock.now()) as phones:
                hosts_phone = await phones.arrive(ArrivalWithHostPass(await a_host_pass(session)))
                assert isinstance(hosts_phone.told, HostsPhone)
                assert hosts_phone.told == HostsPhone(hosts_phone.told.invite, hosts_phone.told.audio_path)
                front_desks = await INVITE_ASK.make(
                    "https://session.voicewell.test", SHARED_SECRET, httpx2.ASGITransport(app=session)
                )
                assert front_desks is not None
                assert front_desks.invite == hosts_phone.told.invite

                guests_phone = await phones.arrive(ArrivalWithInvite(hosts_phone.told.invite))
                assert guests_phone.told == GuestsPhone(guests_phone.told.audio_path)

        asyncio.run(joining())

    def test_a_phone_without_this_sessions_invite_or_a_host_pass_it_gave_is_refused(self) -> None:
        async def joining() -> None:
            clock = SteppedClock()
            earlier = a_session(clock).web_interface
            async with StandInPhones(earlier, clock, clock.now()) as phones:
                earlier_host = await phones.arrive(ArrivalWithHostPass(await a_host_pass(earlier)))
                assert isinstance(earlier_host.told, HostsPhone)
                earlier_invite = earlier_host.told.invite
            session = a_session(clock).web_interface
            async with StandInPhones(session, clock, clock.now()) as phones:
                assert await closed_with(phones, ArrivalWithInvite(earlier_invite)) is Close.NOT_LET_IN
                assert await closed_with(phones, ArrivalWithHostPass("a-made-up-host-pass")) is Close.NOT_LET_IN

        asyncio.run(joining())


# Word scorer numbers that show a word only where the speech model is all but sure of it, at least 99%, and "…"
# wherever it is not, never "nothing said here": whatever the learned numbers are, a misheard word is surely "…".
SURE_WORDS_OR_DROWNED = Dials.trusting_the_speech_model(0.99)
# Ann sits by the Host's Phone and Bob by the Guest's, each Phone hearing the other faintly. Bob talks over Ann's first
# three words of her last line: the Host's Phone, hearing two at once, mishears them, unsure, and the Guest's writes
# Bob's. Her last word, once Bob has stopped, the Guest's Phone hears right. So her last line shows as "… … … hall".
ANNS_WORDS_DROWNED_BY_BOB = [
    Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1, "guest": 0.05}),
    Said("Bob", 3.0, "and to you", heard_by={"host": 0.05, "guest": 0.1}),
    Said("Bob", 5.0, "well no wait stop now", heard_by={"host": 0.05, "guest": 0.1}),
    Said(
        "Ann",
        6.0,
        "we book the hall",
        heard_by={"host": 0.1, "guest": 0.05},
        misheard_by={"host": "wa bak tha hell"},
    ),
]


class TestTheTranscript:
    def test_a_phones_spoken_words_are_saved_lines_each_credited_to_a_temporary_voice_per_person(self) -> None:
        # Ann and Bob take turns on one Phone.
        script = [
            Said("Ann", 1.0, "shall we start", heard_by={"host": 0.1}),
            Said("Bob", 4.0, "yes please", heard_by={"host": 0.1}),
            Said("Ann", 7.0, "first the hall", heard_by={"host": 0.1}),
            Said("Bob", 10.0, "it is booked", heard_by={"host": 0.1}),
        ]

        transcript = the_hosts_phone_alone(script, SimulatedPhone(sound_at(script, "host")), seconds=15)

        assert transcript == [(1, "shall we start"), (2, "yes please"), (1, "first the hall"), (2, "it is booked")]

    def test_a_word_misheard_by_one_phone_but_heard_right_by_the_others_shows_right(self) -> None:
        # Ann sits by the Host's Phone, which hears her loudest but mishears "simple"; the two Guests' Phones hear her
        # less loudly, and right.
        script = [
            Said(
                "Ann",
                1.0,
                PLAN,
                heard_by={"host": 0.1, "guest": 0.05, "another guest": 0.05},
                misheard_by={"host": "so the plan for today is sample"},
            )
        ]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host")),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
            "another guest": SimulatedPhone(sound_at(script, "another guest"), clock_offset=-0.2, stamps_late_by=0.1),
        }

        played = play(script, phones, seconds=12)

        assert shown_by(played, "host") == [(1, PLAN)]


class TestPhonesShowSavedLines:
    def test_every_phone_in_a_session_is_sent_each_saved_line_and_one_let_in_late_every_saved_line_so_far(
        self,
    ) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1, "guest": 0.1}),
            Said("Ann", 6.0, "shall we start", heard_by={"host": 0.1, "guest": 0.1}),
        ]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host")),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
            # Let in at 12 s, and never taps to record.
            "late guest": SimulatedPhone(sound_at(script, "late guest"), arrives_at=12.0, taps_at_own_clock=30.0),
        }

        played = play(script, phones, seconds=16)

        assert {name: shown_by(played, name) for name in phones} == {
            "host": [(1, "good morning everyone"), (1, "shall we start")],
            "guest": [(1, "good morning everyone"), (1, "shall we start")],
            "late guest": [(1, "good morning everyone"), (1, "shall we start")],
        }


class TestPhonesShowLiveLines:
    def test_a_live_line_shows_words_as_they_are_heard_with_no_voice_until_its_saved_line_replaces_it(self) -> None:
        # The Hearing grid hears a 4 s window every 2 s, and a word is final once the Grid run that heard it in the
        # middle of its window, from 3 s to 1 s before the beat, has heard it. Each word lasts half a second.
        script = [
            Said("Ann", 1.0, "good morning everyone shall we start", heard_by={"host": 0.1}),
            Said("Ann", 7.0, "first the hall", heard_by={"host": 0.1}),
        ]

        played = play(script, {"host": SimulatedPhone(sound_at(script, "host"))}, seconds=13)

        ann = (1, "good morning everyone shall we start")
        assert showings(played) == [
            [],
            # At the beat at 2 s, "good morning", said from 1 s, is heard past the run's middle, so may still change.
            [("live", "", "good morning")],
            # At the beat at 4 s, the words said from 1 s to 3 s are final.
            [("live", "good morning everyone shall", "we start")],
            # At the beat at 6 s, the rest are final, and the pause after them is certain.
            [ann],
            [ann, ("live", "", "first the")],
            [ann, ("live", "first the hall", "")],
            # Saved with the words its Live line showed as final.
            [ann, (1, "first the hall")],
        ]


def reading_in(script: Sequence[Said], reads: Mapping[str, str]) -> dict[str, SimulatedPhone]:
    """A Phone for each of `reads`, by name, the first the Host's, hearing `script` and reading in its Reading language
    there; each Guest's clock a little off, as a real one's is."""
    return {
        name: SimulatedPhone(sound_at(script, name), reads_in=language)
        if number == 0
        else SimulatedPhone(sound_at(script, name), clock_offset=0.1 * number, stamps_late_by=0.1, reads_in=language)
        for number, (name, language) in enumerate(reads.items())
    }


def beside_a_listener(phones: Mapping[str, SimulatedPhone], speaking: str = "eng_Latn") -> dict[str, SimulatedPhone]:
    """`phones` with a Guest's Phone that hears none of the script but says it speaks `speaking`, English unless given,
    so that is a Spoken language and their readers have it translated."""
    listener = SimulatedPhone(sound_at([], "listener"), clock_offset=0.1, stamps_late_by=0.1, reads_in=speaking)
    return {**phones, "listener": listener}


def last_bubbles_sent(played: PlayedTable, phone: str) -> list[tuple[str, bool]]:
    """Each Bubble the Phone named `phone` was last sent, by id, as its words and whether it was marked not
    translated."""
    sent = {
        received.message.id: received.message
        for received in played.received[phone]
        if isinstance(received.message, Bubble)
    }
    return [(text(bubble.translated + bubble.spoken), bubble.not_translated) for bubble in sent.values()]


def last_bubbles(played: PlayedTable, phone: str) -> list[str]:
    """Each Bubble the Phone named `phone` showed last, as `reader_showings` gives it."""
    return reader_showings(played, phone)[-1]


class TestReadingLanguages:
    def test_each_reader_sees_their_own_language_as_heard_and_the_other_spoken_language_translated(self) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone.", heard_by={"host": 0.1, "guest": 0.05}),
            Said("Minji", 5.0, "안녕하세요 여러분 반갑습니다.", heard_by={"host": 0.05, "guest": 0.1}),
        ]
        phones = reading_in(script, {"host": "eng_Latn", "guest": "kor_Hang"})

        played, translator = play_translating(script, phones, seconds=12, speakable=frozenset({"eng_Latn", "kor_Hang"}))

        assert last_bubbles(played, "host") == ["good morning everyone.", "[eng_Latn] 안녕하세요 여러분 반갑습니다."]
        assert last_bubbles(played, "guest") == ["[kor_Hang] GOOD MORNING EVERYONE.", "안녕하세요 여러분 반갑습니다."]
        # Each Translation ask names the language spoken and the one it is read in.
        assert {(asked.spoken_language, asked.reading_language) for asked in translator.asked} == {
            ("kor_Hang", "eng_Latn"),
            ("eng_Latn", "kor_Hang"),
        }

    def test_a_reader_whose_language_nobody_speaks_sees_every_bubble_translated_the_heard_words_beneath(self) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone.", heard_by={"host": 0.1, "guest": 0.05}),
            Said("Minji", 5.0, "안녕하세요 여러분.", heard_by={"host": 0.05, "guest": 0.1}),
        ]
        phones = reading_in(script, {"host": "eng_Latn", "guest": "kor_Hang", "reader": "spa_Latn"})

        played, _ = play_translating(script, phones, seconds=12, speakable=frozenset({"eng_Latn", "kor_Hang"}))

        assert last_bubbles(played, "reader") == ["[spa_Latn] GOOD MORNING EVERYONE.", "[spa_Latn] 안녕하세요 여러분."]
        assert [text(bubble.heard) for bubble in played.shown["reader"][-1].bubbles] == [
            "good morning everyone.",
            "안녕하세요 여러분.",
        ]

    def test_korean_with_english_words_dropped_in_is_told_korean_and_translated_whole(self) -> None:
        script = [Said("Minji", 1.0, "이번 quarter의 budget은 작년보다", heard_by={"host": 0.05, "guest": 0.1})]
        phones = reading_in(script, {"host": "eng_Latn", "guest": "kor_Hang", "another guest": "spa_Latn"})

        played, translator = play_translating(
            script, phones, seconds=10, speakable=frozenset({"eng_Latn", "kor_Hang", "spa_Latn"})
        )

        assert last_bubbles(played, "host") == ["[eng_Latn] 이번 QUARTER의 BUDGET은 작년보다"]
        assert last_bubbles(played, "another guest") == ["[spa_Latn] 이번 QUARTER의 BUDGET은 작년보다"]
        assert last_bubbles(played, "guest") == ["이번 quarter의 budget은 작년보다"]
        assert {(said_in(asked.speech), asked.spoken_language) for asked in translator.asked} == {
            ("이번 quarter의 budget은 작년보다", "kor_Hang")
        }

    def test_speech_in_a_language_no_phone_speaks_is_shown_as_heard_to_every_reader_marked_not_translated(self) -> None:
        script = [
            Said("Minji", 1.0, "안녕하세요 여러분.", heard_by={"host": 0.1, "guest": 0.05}),
            Said("Ann", 5.0, "good morning everyone.", heard_by={"host": 0.05, "guest": 0.1}),
        ]
        phones = reading_in(script, {"host": "kor_Hang", "guest": "zho_Hans"})

        played, translator = play_translating(script, phones, seconds=12, speakable=frozenset({"kor_Hang", "zho_Hans"}))

        assert last_bubbles(played, "host") == ["안녕하세요 여러분.", "good morning everyone."]
        assert last_bubbles(played, "guest") == ["[zho_Hans] 안녕하세요 여러분.", "good morning everyone."]
        assert [said_in(asked.speech) for asked in translator.asked] == ["안녕하세요 여러분."]
        # What the Phones are sent marks Ann's Bubble, and only hers, not translated.
        assert last_bubbles_sent(played, "host") == [("안녕하세요 여러분.", False), ("good morning everyone.", True)]
        assert last_bubbles_sent(played, "guest") == [
            ("[zho_Hans] 안녕하세요 여러분.", False),
            ("good morning everyone.", True),
        ]


class TestHearingLanguages:
    def test_a_korean_session_keeps_the_latin_letter_words_a_korean_speaker_says(self) -> None:
        script = [Said("Minji", 1.0, "내일 AI 회의 PPT 준비해요", heard_by={"host": 0.1})]
        phones = reading_in(script, {"host": "kor_Hang"})

        played = play(script, phones, seconds=10, speakable=KOREAN)

        assert shown_by(played, "host") == [(1, "내일 AI 회의 PPT 준비해요")]


KOREAN_AND_ENGLISH = frozenset({"eng_Latn", "kor_Hang"})


class TestSpokenLanguagesFollowEachPhone:
    def test_changing_i_speak_mid_session_changes_the_spoken_languages_from_then_on_keeping_bubbles_shown(self) -> None:
        # Both Phones speak English until the Guest's says "I speak 한국어" at 6 s.
        script = [
            Said("Ann", 1.0, "good morning everyone.", heard_by={"host": 0.1, "guest": 0.05}),
            Said("Minji", 9.0, "안녕하세요 여러분.", heard_by={"host": 0.05, "guest": 0.1}),
            Said("Ann", 13.0, "shall we begin.", heard_by={"host": 0.1, "guest": 0.05}),
        ]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host"), reads_in="eng_Latn"),
            "guest": SimulatedPhone(
                sound_at(script, "guest"),
                clock_offset=0.1,
                stamps_late_by=0.1,
                reads_in="eng_Latn",
                speaks_from=((6.0, "kor_Hang"),),
            ),
        }

        played, translator = play_translating(script, phones, seconds=19, speakable=KOREAN_AND_ENGLISH)

        assert spoken_languages_told(played, "host") == [
            ((), 1),
            (("eng_Latn",), 1),
            # The Guest's Phone is let in, then says it speaks English.
            (("eng_Latn",), 2),
            (("eng_Latn",), 2),
            (("eng_Latn", "kor_Hang"), 2),
        ]
        assert last_bubbles(played, "host") == [
            "good morning everyone.",
            "[eng_Latn] 안녕하세요 여러분.",
            "shall we begin.",
        ]
        # The Guest's Phone reads in Korean from then on: Ann's Bubble it showed before stays as it was, and only speech
        # after its change follows Korean.
        assert last_bubbles(played, "guest") == [
            "good morning everyone.",
            "안녕하세요 여러분.",
            "[kor_Hang] SHALL WE BEGIN.",
        ]
        assert {(said_in(asked.speech), asked.reading_language) for asked in translator.asked} == {
            ("안녕하세요 여러분.", "eng_Latn"),
            ("shall we begin.", "kor_Hang"),
        }


def spoken_languages_told(played: PlayedTable, phone: str) -> list[tuple[tuple[str, ...], int]]:
    """Each time the Phone named `phone` was told the session's Spoken languages, in order: them, and how many Phones
    were here."""
    return [
        (received.message.spoken, received.message.here)
        for received in played.received[phone]
        if isinstance(received.message, SessionLanguages)
    ]


class TestBubbles:
    def test_a_reader_in_korean_sees_the_speaking_cue_until_each_clause_shows_finished_never_grey_words(
        self,
    ) -> None:
        # The Guest's Phone hasn't chosen a Reading language. Ann's words are final about 2 s after she says them.
        script = [
            Said(
                "Ann",
                1.0,
                "good morning everyone, shall we begin the meeting now.",
                heard_by={"host": 0.1, "guest": 0.1},
            )
        ]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang"),
            "guest": SimulatedPhone(sound_at(script, "guest")),
        }

        played, _ = play_translating(script, phones, seconds=10, translator_delay=1.0)

        # The translator's fake answers clause by clause, one per comma or sentence end, each in capitals tagged with the
        # Reading language. While Ann is mid-clause the Bubble shows only the Speaking cue. Her first clause shows once
        # she has started her second, which shows once her sentence ends; neither ever changes once shown.
        assert reader_showings(played, "host") == [
            [],
            ["• • •"],
            ["[kor_Hang] GOOD MORNING EVERYONE, • • •"],
            ["[kor_Hang] GOOD MORNING EVERYONE, [kor_Hang] SHALL WE BEGIN THE MEETING NOW."],
        ]
        # No spoken word ever shows in grey, and beneath it, in small text, only the words behind its shown clauses.
        assert {text(bubble.spoken) for shown in played.shown["host"] for bubble in shown.bubbles} == {""}
        heard = [tuple(text(bubble.heard) for bubble in shown.bubbles) for shown in played.shown["host"]]
        assert list(dict.fromkeys(heard)) == [
            (),
            ("",),
            ("good morning everyone,",),
            ("good morning everyone, shall we begin the meeting now.",),
        ]
        # Only final words are asked about: once 2.5 s of them have arrived, then once the sentence ends, with her shown
        # clause.
        assert asks_said(played) == [
            'Asked the translator for kor_Hang of "good morning everyone, shall we begin the meeting".',
            'Asked the translator for kor_Hang of "shall we begin the meeting now.", its Bubble already showing '
            '"[kor_Hang] GOOD MORNING EVERYONE,".',
        ]
        # The Guest's Phone, reading as heard, sees no cue.
        assert {bubble.speaking for shown in played.shown["guest"] for bubble in shown.bubbles} == {False}

    def test_a_speakers_last_clause_shows_once_they_pause_and_their_words_are_all_saved(self) -> None:
        script = [Said("Ann", 1.0, ANNS_UNPUNCTUATED, heard_by={"host": 0.1})]
        phones = beside_a_listener({"host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang")})

        played, _ = play_translating(script, phones, seconds=12)

        # Her words end no clause, so the answer to her first 2.5 s asked about shows nothing; once she has paused and
        # her words are saved, all of them are asked about, and their one clause shows.
        assert reader_showings(played, "host") == [
            [],
            ["• • •"],
            ["[kor_Hang] GOOD MORNING EVERYONE SHALL WE BEGIN THE MEETING NOW"],
        ]
        assert asked_about(played) == ["good morning everyone shall we begin the meeting", ANNS_UNPUNCTUATED]


class TestEveryLanguagePair:
    def test_korean_speech_read_in_english_shows_finished_english_clauses_under_the_same_ready_rule(self) -> None:
        # As a reader in Korean of English speech, the other way round: the session hears Korean, the Host reads English.
        script = [
            Said("Minji", 1.0, "좋은 아침입니다 여러분, 이제 우리 회의를 바로 시작해 볼까요.", heard_by={"host": 0.1})
        ]
        phones = beside_a_listener(
            {"host": SimulatedPhone(sound_at(script, "host"), reads_in="eng_Latn")}, speaking="kor_Hang"
        )

        played, translator = play_translating(
            script, phones, seconds=10, translator_delay=1.0, speakable=frozenset({"kor_Hang"})
        )

        # Her first clause shows once she has started her second, which shows once her sentence ends; the Speaking cue
        # meanwhile; neither changes once shown.
        assert reader_showings(played, "host") == [
            [],
            ["• • •"],
            ["[eng_Latn] 좋은 아침입니다 여러분, • • •"],
            ["[eng_Latn] 좋은 아침입니다 여러분, [eng_Latn] 이제 우리 회의를 바로 시작해 볼까요."],
        ]
        # Each Translation ask carries both codes: the language said and the Reading language.
        assert {(asked.spoken_language, asked.reading_language) for asked in translator.asked} == {
            ("kor_Hang", "eng_Latn")
        }


class TestSlowTranslations:
    @pytest.mark.parametrize(("delay", "fails"), [(30.0, False), (0.0, True)], ids=["past the time limit", "failing"])
    def test_a_translation_past_the_time_limit_or_failed_shows_nothing_and_is_given_up_unretried(
        self, delay: float, fails: bool
    ) -> None:
        script = [Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1})]

        played, _ = play_translating(
            script,
            beside_a_listener({"host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang")}),
            seconds=12,
            translator_delay=delay,
            translator_fails=fails,
        )

        # Nothing half-done ever shows: the Speaking cue, until her Bubble's one ask, once it is done, gives no answer.
        assert reader_showings(played, "host") == [[], ["• • •"], [""]]
        assert asked_about(played) == ["good morning everyone"]
        said = [
            moment.label for moment in played.intestines if moment.lane == "Translation" and not moment.bubble_language
        ]
        assert said == ["asked", "no answer"]


# Ann's words, said with no comma or sentence end, from 1 s to 6 s.
ANNS_UNPUNCTUATED = "good morning everyone shall we begin the meeting now"


# Ann's last line, "… … … hall", ends at 8 s; her Bubble ends once the 1.5 s pause after it has been heard, and its
# guess is asked for once the 10 s after it have been heard too: by the beat at 18 s.
BEFORE_ANNS_GUESS = 17.0


class TestGuessedWords:
    def test_each_drowned_word_is_replaced_by_its_guess_marked_guessed_in_the_bubble_and_the_saved_line(self) -> None:
        script = ANNS_WORDS_DROWNED_BY_BOB
        phones = {
            "host": SimulatedPhone(sound_at(script, "host")),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
        }

        played, translator = play_translating(script, phones, seconds=25, dials=SURE_WORDS_OR_DROWNED)

        # The translator's fake guesses each "…" as the likeliest word heard there; each guess shows in square
        # brackets, as guessed, in its place, once Ann's Bubble and the 10 s after it have been heard.
        for phone in phones:
            assert shown_by(played, phone, at=BEFORE_ANNS_GUESS)[-1][1] == "… … … hall"
            assert shown_by(played, phone)[-1][1] == "[wa] [bak] [tha] hall"
            bubbles = [text(bubble.translated) for bubble in played.shown[phone][-1].bubbles]
            assert bubbles[-1] == "[wa] [bak] [tha] hall"
        # The Saved line keeps each guess as a word, marked guessed.
        assert [(word.text, word.kind) for word in played.saved[-1].words] == [
            ("wa", "guessed"),
            ("bak", "guessed"),
            ("tha", "guessed"),
            ("hall", "heard"),
        ]
        # One guess is asked for, of Ann's Bubble, the only one with a "…", with what was said before it.
        (asked,) = translator.guessed
        assert [said_in(line.spoken) for line in asked.meeting] == [
            "good morning everyone",
            "and to you well no wait stop now",
        ]


class TestEveryPhoneOnOneSessionClock:
    def test_a_phone_with_its_own_clock_and_varied_round_trips_has_its_words_heard_at_the_right_session_time(
        self,
    ) -> None:
        # Ann, heard by both Phones, gives the Clock match shared sound; Bob is heard by the Guest's Phone alone, and
        # is heard at all only where its audio is placed within a few milliseconds of the session's clock. Each Phone
        # answers its timing checks over round trips of anything from 20 ms to 200 ms, as a busy network carries them.
        script = [
            *(Said("Ann", at, "good morning everyone", heard_by={"host": 0.1, "guest": 0.1}) for at in (1, 21, 41)),
            Said("Bob", 55.0, "hello from the far end", heard_by={"guest": 0.1}),
        ]
        hosts_phone = SimulatedPhone(sound_at(script, "host"), round_trips=(0.02, 0.2), seed=1)
        guest = SimulatedPhone(
            sound_at(script, "guest"),
            clock_offset=0.21,
            drift_ppm=300,
            stamps_late_by=0.12,
            round_trips=(0.02, 0.2),
            seed=2,
        )

        played = play(script, {"host": hosts_phone, "guest": guest}, seconds=62)

        assert [words for _, words in shown_by(played, "host")] == [
            *(["good morning everyone"] * 3),
            "hello from the far end",
        ]


class TestWhoIsTalking:
    def test_one_person_heard_by_three_phones_is_one_temporary_voice(self) -> None:
        # Bob, heard by every Phone, lets the Clock match place them. Then Ann walks round the table, heard by one Phone
        # at a time, and sits down by the third, where all three hear her at once.
        script = [
            Said("Bob", 1.0, "good morning everyone", heard_by={"host": 0.1, "guest": 0.1, "another guest": 0.1}),
            Said("Ann", 6.0, "hello from here", heard_by={"host": 0.1}),
            Said("Ann", 11.0, "and from here", heard_by={"guest": 0.1}),
            Said("Ann", 16.0, "and here too", heard_by={"another guest": 0.1}),
            Said("Ann", 21.0, "now you all hear me", heard_by={"host": 0.03, "guest": 0.05, "another guest": 0.1}),
        ]
        guests = {
            name: SimulatedPhone(sound_at(script, name), clock_offset=offset, stamps_late_by=0.1)
            for name, offset in (("guest", 0.1), ("another guest", -0.2))
        }

        played = play(script, {"host": SimulatedPhone(sound_at(script, "host")), **guests}, seconds=27)

        assert shown_by(played, "host") == [
            (1, "good morning everyone"),
            (2, "hello from here"),
            (2, "and from here"),
            (2, "and here too"),
            (2, "now you all hear me"),
        ]

    def test_one_person_talking_alone_heard_by_two_phones_is_one_temporary_voice_throughout(self) -> None:
        # Ann tests the app at home, her Phone by her and a Guest's further off, in long lines and short phrases, one
        # word some of them. Once, after her fourth line, someone passing by says hello. Her every line shows one voice.
        script: list[Said] = []
        for who, words in ANN_ALONE:
            at = script[-1].end + 1.5 if script else 1.0
            heard_by = {"host": 0.1, "guest": 0.05} if who == "Ann" else {"host": 0.05, "guest": 0.1}
            script.append(Said(who, at, words, heard_by=heard_by))

        played = play(script, at_anns_table(script), seconds=script[-1].end + 6)

        assert shown_by(played, "host") == [(1 if who == "Ann" else 2, words) for who, words in ANN_ALONE]


# What Ann says alone at home, testing the app, and the one hello of someone passing by.
ANN_ALONE = (
    ("Ann", "okay let me see if this works"),
    ("Ann", "recognized"),
    ("Ann", "that's"),
    ("Ann", "so I am talking to the app now"),
    ("Bob", "hello there"),
    ("Ann", "and"),
    ("Ann", "my voice should stay the same"),
    ("Ann", "yes"),
    ("Ann", "one more short one"),
    ("Ann", "right"),
    ("Ann", "and that is the end of it"),
)


PLAN, HALL, TIME, FOOD = (
    "so the plan for today is simple",
    "first we book the hall",
    "then we tell everyone the time",
    "and then we bring the food",
)


def ann_unsure_then_sure(first_lines: int = 3, full_lines: tuple[str, ...] = (PLAN, HALL, TIME, FOOD)) -> list[Said]:
    """Ann's script at a table of four, each line heard by the Host's Phone and a Guest's, the Guest's fainter: her
    `first_lines` of ANNS_UNSURE, which the voiceprint is unsure of, between the others' short replies; then the others
    talk a while; and then, from 27 s, her `full_lines`, one after another, a
    second apart, murmured over, which sound so unlike her first that they start a voice of their own."""
    heard_by = {"host": 0.1, "guest": 0.05}
    unsure = [
        Said("Ann", at, words, heard_by=heard_by, voice_unsure=True)
        for at, words in list(zip((1.0, 5.0, 10.0), ANNS_UNSURE, strict=True))[:first_lines]
    ]
    others = [Said(who, at, words, heard_by=heard_by) for who, at, words in OTHERS]
    full: list[Said] = []
    for words in full_lines:
        at = full[-1].end + 1.0 if full else 27.0
        full.append(Said("Ann", at, words, heard_by=heard_by, murmured_over=0.4))
    return sorted([*unsure, *others, *full], key=lambda said: said.at)


def at_anns_table(script: Sequence[Said]) -> dict[str, SimulatedPhone]:
    """The Host's Phone and a Guest's at Ann's table, hearing `script`."""
    return {
        "host": SimulatedPhone(sound_at(script, "host")),
        "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
    }


ANNS_UNSURE = ("yes I think so too", "mm right I agree with all that", "and I like the idea a lot")
# The others' lines at Ann's table: who, when and what.
OTHERS = (
    ("Bob", 4.0, "okay"),
    ("Cat", 9.0, "sure thing"),
    ("Dan", 14.5, "good idea"),
    ("Bob", 16.0, "lets begin"),
    ("Cat", 17.5, "go on then"),
    ("Dan", 19.5, "yes please"),
    ("Bob", 21.0, "we are ready"),
    ("Cat", 22.5, "me too"),
    ("Dan", 24.0, "great"),
    ("Bob", 25.5, "off you go"),
)
OTHERS_WORDS = {words for _, _, words in OTHERS}
# How long a session at Ann's table is played for: until all her lines are heard.
ANNS_SECONDS = 50


class TestTalkingAtOnce:
    def test_someone_talking_over_the_first_speaker_gets_a_saved_line_of_their_own_and_each_keeps_their_words(
        self,
    ) -> None:
        # Ann sits by the Host's Phone and Bob by the Guest's, and each Phone hears the other person faintly. Bob cuts
        # in while Ann is still talking. Each Phone's speech model writes the voice it hears loudest, and each word is
        # shown once, under whoever said it.
        ann = "so I think we should book the hall for friday"
        bob = "no wait the hall is taken"
        script = [
            Said("Ann", 1.0, ann, heard_by={"host": 0.1, "guest": 0.03}),
            Said("Bob", 4.0, bob, heard_by={"host": 0.03, "guest": 0.1}),
        ]
        by_ann = SimulatedPhone(sound_at(script, "host"))
        by_bob = SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1)

        played = play(script, {"host": by_ann, "guest": by_bob}, seconds=11)

        assert shown_by(played, "host") == [(1, ann), (2, bob)]


class TestAListenerFailure:
    def test_a_listener_failure_ends_the_session_for_every_phone(self) -> None:
        # The Listener fails at the beat at 10 s. The Host's and the Guest's Phones are recording by then; another
        # Guest's Phone has its connections open but hasn't yet tapped to record.
        script = [Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1, "guest": 0.1})]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host")),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
            "another guest": SimulatedPhone(sound_at(script, "another guest"), taps_at_own_clock=30.0),
        }

        played = play(script, phones, seconds=16, fails_at_beat=5)

        assert played.closed == {
            "host": ("DROPPED", "DROPPED"),
            "guest": ("DROPPED", "DROPPED"),
            "another guest": ("DROPPED", "DROPPED"),
        }


def warnings_naming(caplog: pytest.LogCaptureFixture, phone: str) -> list[str]:
    """Each App log entry of a warning or worse that names the Phone named `phone`, in the order written."""
    return [
        record.getMessage()
        for record in caplog.records
        if record.levelno >= logging.WARNING and phone in record.getMessage()
    ]


class TestOnePhoneCantBreakASession:
    @pytest.mark.parametrize("rate", [44_100.5])
    def test_a_phone_that_states_an_impossible_rate_has_its_audio_refused_and_every_other_phone_is_heard(
        self, rate: float, caplog: pytest.LogCaptureFixture
    ) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1, "guest": 0.1, "bad": 0.1}),
            Said("Ann", 6.0, "shall we start", heard_by={"host": 0.1, "guest": 0.1, "bad": 0.1}),
        ]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host")),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1),
            "bad": SimulatedPhone(sound_at(script, "bad"), states_rate=rate),
        }

        played = play(script, phones, seconds=11)

        assert played.closed == {"host": (), "guest": (), "bad": (Close.NOT_LET_IN,)}
        expected = [(1, "good morning everyone"), (1, "shall we start")]
        assert shown_by(played, "host") == shown_by(played, "guest") == expected
        (refused,) = warnings_naming(caplog, "bad")
        assert f"{rate:,}" in refused


class TestNamingVoices:
    def test_a_voice_a_guest_names_shows_its_name_on_every_phone_and_is_kept_for_the_group_at_once(self) -> None:
        script = [
            Said("Ann", 1.0, "shall we start", heard_by={"host": 0.1, "guest": 0.1}),
            Said("Bob", 4.0, "yes please", heard_by={"host": 0.1, "guest": 0.1}),
        ]
        # The Guest's Phone names Ann's voice once her line is shown, and the Listener fails at the beat at 10 s, so a
        # session that fails loses nothing.
        phones = {
            "host": SimulatedPhone(sound_at(script, "host")),
            "guest": SimulatedPhone(
                sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1, names_voices=((8.0, 1, "Ann"),)
            ),
        }
        shelf = FakeHomeShelf(SteppedClock())

        played = play(
            script, phones, seconds=16, fails_at_beat=5, voices=GroupVoices.on_the_home_shelf(shelf, "our group")
        )

        assert {name: played.shown[name][-1].names for name in phones} == {"host": {1: "Ann"}, "guest": {1: "Ann"}}
        assert names_remembered(shelf) == ["Ann"]

    def test_renaming_a_voice_leaves_one_remembered_voice_under_the_new_name(self) -> None:
        script = [
            Said("Ann", 1.0, "shall we start", heard_by={"host": 0.1}),
            Said("Bob", 4.0, "yes please", heard_by={"host": 0.1}),
        ]
        # Ann's name is mistyped, then put right.
        phone = SimulatedPhone(sound_at(script, "host"), names_voices=((8.0, 1, "Anm"), (10.0, 1, "Ann")))
        shelf = FakeHomeShelf(SteppedClock())

        play(script, {"host": phone}, seconds=14, voices=GroupVoices.on_the_home_shelf(shelf, "our group"))

        assert names_remembered(shelf) == ["Ann"]

    def test_renaming_a_voice_recognised_from_an_earlier_session_leaves_one_remembered_voice_under_the_new_name(
        self,
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        a_group_that_named_ann(shelf, typed="Anm")
        script = ann_unsure_then_sure()

        def put_right(played: PlayedTable) -> dict[int, str]:
            # Ann's voice, recognised under the name mistyped last session, is renamed.
            return {voice: "Ann" for voice, name in played.shown["host"][-1].names.items() if name == "Anm"}

        played = play(
            script,
            at_anns_table(script),
            ANNS_SECONDS,
            voices=GroupVoices.on_the_home_shelf(shelf, "our group"),
            names_at_the_end=put_right,
        )

        assert "Anm" in played.shown["host"][-1].names.values()
        assert names_remembered(shelf) == ["Ann"]

    def test_a_voice_forgotten_on_the_shelf_during_a_session_isnt_brought_back_by_naming_someone_after_it(
        self,
    ) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        a_group_that_named_ann(shelf)
        script = [Said("Bob", 1.0, "shall we start", heard_by={"host": 0.1})]

        def forgotten_then_named(_: PlayedTable) -> dict[int, str]:
            # While the session runs, Ann is forgotten on the shelf; then Bob's voice is named after her.
            shelf.files.clear()
            return {1: "Ann"}

        played = play(
            script,
            {"host": SimulatedPhone(sound_at(script, "host"))},
            seconds=6,
            voices=GroupVoices.on_the_home_shelf(shelf, "our group"),
            names_at_the_end=forgotten_then_named,
        )

        assert played.received["host"][-1].message == VoiceNamed(1, "Ann")
        assert names_remembered(shelf) == []

    def test_a_voice_renamed_on_the_shelf_during_a_session_takes_its_new_name_there_too(self) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        a_group_that_named_ann(shelf)
        script = ann_unsure_then_sure()

        async def renamed() -> None:
            # While the session runs, someone else renames Ann's voice.
            others = GroupVoices.on_the_home_shelf(shelf, "our group")
            (ann,) = others.read(lambda *_: None) or ()
            others.keep(RememberedVoice(ann.id, "Anne", ann.voiceprint))
            await others.saved()

        received, _ = played_to(script, at_anns_table(script), ANNS_SECONDS, shelf, elsewhere=(2.0, renamed))

        names = {each.voice: each.name for each in told(received["host"]) if isinstance(each, VoiceNamed)}
        assert set(names.values()) == {"Anne"}
        assert names_remembered(shelf) == ["Anne"]

    def test_a_voice_forgotten_on_the_shelf_during_a_session_stays_forgotten_while_its_speaker_talks_on(self) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        a_group_that_named_ann(shelf)
        script = ann_unsure_then_sure()

        async def forgotten() -> None:
            # While the session runs, someone else forgets Ann's voice.
            shelf.files.clear()

        played_to(script, at_anns_table(script), ANNS_SECONDS, shelf, elsewhere=(2.0, forgotten))

        assert names_remembered(shelf) == []

    def test_when_the_groups_voices_cant_be_read_the_session_runs_and_the_host_is_told(self) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        shelf.unreachable = True
        script = [Said("Ann", 1.0, "shall we start", heard_by={"host": 0.1, "guest": 0.1})]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host"), names_voices=((5.0, 1, "Ann"),)),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
        }

        played = play(script, phones, seconds=8, voices=GroupVoices.on_the_home_shelf(shelf, "our group"))

        told = {name: [each.message for each in played.received[name]] for name in phones}
        assert VoicesNotRead() in told["host"]
        assert VoicesNotRead() not in told["guest"]
        assert {name: played.shown[name][-1].names for name in phones} == {"host": {1: "Ann"}, "guest": {1: "Ann"}}
        assert shown_by(played, "guest") == [(1, "shall we start")]


def played_to(
    script: Sequence[Said],
    phones: Mapping[str, SimulatedPhone],
    seconds: float,
    shelf: FakeHomeShelf,
    elsewhere: tuple[float, Callable[[], Awaitable[None]]] | None = None,
) -> tuple[dict[str, tuple[Received, ...]], bool]:
    """A session put together by its startup, of the Group "our group" whose voices are on `shelf`, with Stand-in Phones
    playing each of `phones` at the table, by name, the first being the Host's Phone, for `seconds` from its start, the
    Listener's fake hearing as `script` says, and at the time `elsewhere` gives, what it gives done meanwhile: every
    message each Phone was sent, by name, and whether it had ended."""

    async def playing() -> tuple[dict[str, tuple[Received, ...]], bool]:
        clock = SteppedClock.moved_only_by_steps()
        voices = GroupVoices.on_the_home_shelf(shelf, "our group")
        session = session_gpu(
            SHARED_SECRET, FakeListener(script, BUILDS), clock, voices, FakeTranslator(clock, 0), a_while_off(clock)
        )
        ended = asyncio.ensure_future(session.ended())
        async with StandInPhones(session.web_interface, clock, clock.now()) as stand_ins:
            table = await stand_ins.seat_simulated(await a_host_pass(session.web_interface), phones)
            if elsewhere is not None:
                at, done_meanwhile = elsewhere
                await table.play_until(at)
                await done_meanwhile()
            await table.play_until(seconds)
            await voices.saved()
            received = dict(zip(phones, table.received, strict=True))
        done = ended.done()
        ended.cancel()
        return received, done

    return asyncio.run(playing())


def told(received: Sequence[Received]) -> list[object]:
    """Each message in `received`, in the order it arrived."""
    return [each.message for each in received]


class TestEndingASession:
    def test_the_hosts_end_tells_every_phone_the_session_has_ended_and_ends_it_once_the_last_name_given_is_saved(
        self,
    ) -> None:
        script = [Said("Ann", 1.0, "shall we start", heard_by={"host": 0.1, "guest": 0.1})]
        # The Host names Ann's voice, then at once ends the session, while the Home shelf is slow to save.
        phones = {
            "host": SimulatedPhone(sound_at(script, "host"), names_voices=((8.0, 1, "Ann"),), ends_session_at=8.0),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
        }
        shelf = FakeHomeShelf(SteppedClock())
        shelf.hold()

        async def ending() -> tuple[bool, dict[str, tuple[Received, ...]]]:
            clock = SteppedClock.moved_only_by_steps()
            voices = GroupVoices.on_the_home_shelf(shelf, "our group")
            session = session_gpu(
                SHARED_SECRET, FakeListener(script, BUILDS), clock, voices, FakeTranslator(clock, 0), a_while_off(clock)
            )
            ended = asyncio.ensure_future(session.ended())
            async with StandInPhones(session.web_interface, clock, clock.now()) as stand_ins:
                table = await stand_ins.seat_simulated(await a_host_pass(session.web_interface), phones)
                try:
                    await table.play_until(10)
                    ended_while_saving = ended.done()
                finally:
                    shelf.release()
                await ended
                return ended_while_saving, dict(zip(phones, table.received, strict=True))

        ended_while_saving, received = asyncio.run(ending())

        assert not ended_while_saving
        assert {name: told(each).count(SessionEnded()) for name, each in received.items()} == {"host": 1, "guest": 1}
        assert names_remembered(shelf) == ["Ann"]

    def test_a_guest_cant_end_a_session(self) -> None:
        script = [Said("Ann", 1.0, "shall we start", heard_by={"host": 0.1, "guest": 0.1})]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host")),
            "guest": SimulatedPhone(sound_at(script, "guest"), ends_session_at=4.0),
        }

        received, ended = played_to(script, phones, 8, FakeHomeShelf(SteppedClock()))

        assert not ended
        assert all(SessionEnded() not in told(each) for each in received.values())

    def test_a_session_ends_itself_at_1_h_55_min_from_its_gpus_rental_5_min_before_runpod_stops_it(self) -> None:
        async def running() -> tuple[bool, list[object], list[object]]:
            clock = SteppedClock.moved_only_by_steps()
            # Its GPU was rented 3 minutes before the session started, so RunPod stops it 1 h 57 min from the start.
            session = a_session(clock, stop_at=clock.now() + timedelta(hours=1, minutes=57))
            ended = asyncio.ensure_future(session.ended())
            async with StandInPhones(session.web_interface, clock, clock.now()) as phones:
                host = await phones.arrive(ArrivalWithHostPass(await a_host_pass(session.web_interface)))
                assert isinstance(host.told, HostsPhone)
                guest = await phones.arrive(ArrivalWithInvite(host.told.invite))
                await clock.step(1 * 60 * 60 + 51 * 60 + 59)
                ended_early = ended.done() or SessionEnded() in told(host.received)
                await clock.step(1)
                await ended
                return ended_early, told(host.received), told(guest.received)

        ended_early, hosts, guests = asyncio.run(running())

        assert not ended_early
        assert hosts[-1] == guests[-1] == SessionEnded()


def names_remembered(shelf: FakeHomeShelf, group: str = "our group") -> list[str]:
    """The Voice name of each Remembered voice the Group named `group` has on `shelf`, in alphabetical order."""
    voices = GroupVoices.on_the_home_shelf(shelf, group).read(lambda *_: None)
    assert voices is not None
    return sorted(voice.name for voice in voices)


def a_group_that_named_ann(shelf: FakeHomeShelf | None = None, typed: str = "Ann") -> GroupVoices:
    """A Group, its voices on `shelf` or on a shelf of its own, whose last session, where Ann talked and then Bob,
    named Ann's voice `typed`, "Ann" unless given, and left Bob's unnamed."""
    script = [
        Said("Ann", 1.0, "shall we start", heard_by={"host": 0.1}),
        Said("Bob", 4.0, "yes please", heard_by={"host": 0.1}),
        Said("Ann", 7.0, "first we book the hall", heard_by={"host": 0.1}),
    ]
    voices = GroupVoices.on_the_home_shelf(shelf or FakeHomeShelf(SteppedClock()), "our group")
    phone = SimulatedPhone(sound_at(script, "host"), names_voices=((12.0, 1, typed),))
    play(script, {"host": phone}, seconds=16, voices=voices)
    return voices


class TestRememberedVoices:
    def test_a_voice_named_in_one_session_is_recognised_by_sound_in_the_next_and_its_lines_shown_take_its_name(
        self,
    ) -> None:
        script = ann_unsure_then_sure()

        played = play(script, at_anns_table(script), ANNS_SECONDS, voices=a_group_that_named_ann())

        # Her first lines, which sound partly unlike her, and her full lines are shown in two voices, until they are
        # joined whole; then every line she said shows one voice, with her name.
        before = {words: voice for voice, words in shown_by(played, "host", at=36.0)}
        assert before[PLAN] != before[ANNS_UNSURE[0]]
        hers = [(voice, words) for voice, words in shown_by(played, "host") if words not in OTHERS_WORDS]
        assert " ".join(words for _, words in hers) == " ".join([*ANNS_UNSURE, PLAN, HALL, TIME, FOOD])
        (voice,) = {voice for voice, _ in hers}
        assert played.shown["host"][-1].names[voice] == "Ann"
        assert set(played.shown["host"][-1].names.values()) == {"Ann"}

    def test_a_voice_named_in_one_session_shows_its_name_on_every_line_its_speaker_says_in_the_next_from_the_first(
        self,
    ) -> None:
        # Ann, named last session, sits by the Host's Phone and Bob by the Guest's. She says good morning, Bob talks a
        # while, then she talks most: short phrases, a word some of them, which the voiceprint is unsure of; lines so
        # soft only the Guest's Phone, the far one, hears them; and long lines murmured over.
        script: list[Said] = []
        for who, words, heard_by, unsure, murmured_over in ANN_NEXT_SESSION:
            at = script[-1].end + 1.5 if script else 1.0
            script.append(Said(who, at, words, heard_by, voice_unsure=unsure, murmured_over=murmured_over))

        played = play(script, at_anns_table(script), script[-1].end + 6, voices=a_group_that_named_ann())

        for phone in ("host", "guest"):
            for shown in played.shown[phone]:
                for line in shown.lines:
                    # At every moment each Phone showed, each line of hers it showed had her name, and no other did.
                    if isinstance(line, LineSaved):
                        hers = text(line.words) in {said.words for said in script if said.speaker == "Ann"}
                        assert (shown.names.get(line.voice) == "Ann") == hers, (phone, shown.at, text(line.words))
            assert [words for _, words in shown_by(played, phone)] == [said.words for said in script]

    def test_at_a_table_of_two_with_one_remembered_voice_the_other_person_never_takes_its_name(self) -> None:
        # Bob, never named, talks first and most, by both Phones, in long lines and short ones the voiceprint is unsure
        # of, some only the far Phone hears; Ann, named last session, says a little.
        script: list[Said] = []
        for who, words, heard_by, unsure in BOB_TALKS_MOST:
            at = script[-1].end + 1.5 if script else 1.0
            script.append(Said(who, at, words, heard_by, voice_unsure=unsure))

        played = play(script, at_anns_table(script), script[-1].end + 6, voices=a_group_that_named_ann())

        bobs = {said.words for said in script if said.speaker == "Bob"}
        for phone in ("host", "guest"):
            for shown in played.shown[phone]:
                for line in shown.lines:
                    # At every moment each Phone showed, no line of Bob's it showed had a name.
                    if isinstance(line, LineSaved) and text(line.words) in bobs:
                        assert shown.names.get(line.voice) is None, (phone, shown.at, text(line.words))
        assert set(played.shown["host"][-1].names.values()) == {"Ann"}

    def test_a_remembered_voice_whose_speaker_doesnt_speak_never_appears(self) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        a_group_that_named_ann(shelf)
        remembered = GroupVoices.on_the_home_shelf(shelf, "our group").read(lambda *_: None)
        # Bob and Cat meet without Ann.
        script = [
            Said("Bob", 1.0, "shall we start", heard_by={"host": 0.1, "guest": 0.05}),
            Said("Cat", 4.0, "yes", heard_by={"host": 0.05, "guest": 0.1}, voice_unsure=True),
            Said("Bob", 6.0, "first we book the hall", heard_by={"guest": 0.05}),
        ]

        played = play(script, at_anns_table(script), 14, voices=GroupVoices.on_the_home_shelf(shelf, "our group"))

        for phone in ("host", "guest"):
            assert all(not shown.names for shown in played.shown[phone])
            assert shown_by(played, phone) == [(1, "shall we start"), (2, "yes"), (1, "first we book the hall")]
        assert names_remembered(shelf) == ["Ann"]
        assert GroupVoices.on_the_home_shelf(shelf, "our group").read(lambda *_: None) == remembered


# What Ann and Bob say in the Group's session after Ann was named: who, what, which Phones hear it how loud, whether
# the voiceprint is unsure of it, and the chance the Diarizer gives of someone else talking over it.
NEAR_ANN = {"host": 0.1, "guest": 0.05}
NEAR_BOB = {"host": 0.05, "guest": 0.1}
ONLY_FAR = {"guest": 0.05}
ANN_NEXT_SESSION = (
    ("Ann", "good morning", NEAR_ANN, False, 0.0),
    ("Bob", "morning to you and now I will talk a long while about the weather and the news", NEAR_BOB, False, 0.0),
    ("Bob", "and more about the hall and the food and the time", NEAR_BOB, False, 0.0),
    ("Ann", "yes", ONLY_FAR, True, 0.0),
    ("Ann", "right", NEAR_ANN, True, 0.0),
    ("Ann", "so the plan for today is simple", NEAR_ANN, False, 0.4),
    ("Ann", "first we book the hall", NEAR_ANN, False, 0.4),
    ("Bob", "fine by me", NEAR_BOB, False, 0.0),
    ("Ann", "and", NEAR_ANN, True, 0.0),
    ("Ann", "that is all for now", ONLY_FAR, False, 0.0),
)


# What Bob and Ann say at a table of two where only Ann is remembered: who, what, which Phones hear it how loud, and
# whether the voiceprint is unsure of it.
BOB_TALKS_MOST = (
    ("Bob", "hello there", NEAR_BOB, False),
    ("Bob", "yes", NEAR_BOB, True),
    ("Bob", "so I was thinking about the hall for friday", NEAR_BOB, False),
    ("Bob", "right", {"host": 0.05}, True),
    ("Ann", "good morning", NEAR_ANN, False),
    ("Bob", "and the food is ready too", NEAR_BOB, False),
    ("Bob", "okay", NEAR_BOB, True),
    ("Ann", "fine by me", NEAR_ANN, False),
    ("Bob", "then that is settled", {"host": 0.05}, False),
)
