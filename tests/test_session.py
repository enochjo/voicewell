"""A session, from the outside, entered two ways. Joining and the Front desk asks enter by its startup, put together
with the Listener's fake and the stepped clock: the asks are made as the Front desk makes them, and Stand-in Phones join
as Phones join. Everything heard enters by playing a table of Simulated Phones."""

import asyncio
import dataclasses
import logging
from collections.abc import Mapping, Sequence

import httpx2
import pytest
from starlette.applications import Starlette

from voicewell.bubbles.translator.fake import FakeTranslator, said_in
from voicewell.clock.stepped import SteppedClock
from voicewell.group_voices import GroupVoices
from voicewell.home_shelf.fake import FakeHomeShelf
from voicewell.hearing.listener.fake import FakeListener, Said, sound_at
from voicewell.phone_link import (
    Arrival,
    ArrivalWithHostPass,
    ArrivalWithInvite,
    Close,
    GuestsPhone,
    HostsPhone,
    SessionLanguages,
    ShownWord,
)
from voicewell.played_table import (
    TODAYS_BUBBLE_DIALS,
    Bubble,
    TODAYS_DIALS,
    BubbleDials,
    Dials,
    ClosedAs,
    ClosedBySession,
    LineSaved,
    PlayedTable,
    SimulatedPhone,
    StandInPhones,
    play_table,
)
from voicewell.renting import HOST_PASS_ASK, HostPassAnswer
from voicewell.startups.session_gpu import session_gpu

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
    rooms: Mapping[str, float] | None = None,
    dials: Dials = TODAYS_DIALS,
    speakable: frozenset[str] = ENGLISH,
) -> PlayedTable:
    """A session that may hear spoken the languages `speakable`, English alone unless given, with Stand-in Phones playing each of `phones` at the table, by name, the
    first being the Host's Phone and the rest Guests' Phones, from the session's start until `seconds` after it, the
    Listener's fake hearing as `script` says, failing at the beat `fails_at_beat` if given; of the Group whose voices
    are `voices`, or of a Group that remembers nobody; the translator's fake answering each translation at once; its
    Listener colouring each Phone's voiceprints with its room's share in `rooms`, by its name; its Transcript made by
    `dials`, today's unless given."""
    played, _ = play_translating(
        script,
        phones,
        seconds,
        fails_at_beat=fails_at_beat,
        voices=voices,
        rooms=rooms,
        dials=dials,
        speakable=speakable,
    )
    return played


def play_translating(
    script: Sequence[Said],
    phones: Mapping[str, SimulatedPhone],
    seconds: float,
    translator_delay: float = 0.0,
    translator_fails: bool = False,
    bubble_dials: BubbleDials = TODAYS_BUBBLE_DIALS,
    fails_at_beat: int | None = None,
    voices: GroupVoices | None = None,
    rooms: Mapping[str, float] | None = None,
    guesses_nothing: bool = False,
    dials: Dials = TODAYS_DIALS,
    each_drowned_word_written: int = 1,
    drowned_words_unspaced: bool = False,
    guesses_translated: bool = True,
    translator_repeats: bool = False,
    untagged: bool = False,
    speakable: frozenset[str] = ENGLISH,
) -> tuple[PlayedTable, FakeTranslator]:
    """A session played as `play` plays it, that may hear `speakable` spoken, its Transcript made by `dials` and its Bubbles by `bubble_dials`, each
    today's unless given, with the
    translator's fake answering each translation and each guess `translator_delay` seconds after it is asked for,
    failing each if `translator_fails`, guessing nothing was said at every "…" if `guesses_nothing`, each clause saying
    again those before it in its answer if `translator_repeats`, writing each "…" `each_drowned_word_written` times in a
    translation, with no spaces around them if `drowned_words_unspaced`, failing to put a guess into a Reading language
    unless `guesses_translated`, its clauses `untagged` if so; and that fake, as the session left it."""
    listener = FakeListener(script, BUILDS, fails_at_beat=fails_at_beat, rooms=rooms)
    group = voices if voices is not None else GroupVoices.on_the_home_shelf(FakeHomeShelf(SteppedClock()), "a group")
    made: list[FakeTranslator] = []

    def translator(clock: SteppedClock) -> FakeTranslator:
        made.append(FakeTranslator(clock, translator_delay))
        made[0].fails = translator_fails
        made[0].guesses_nothing = guesses_nothing
        made[0].each_drowned_word_written = each_drowned_word_written
        made[0].drowned_words_unspaced = drowned_words_unspaced
        made[0].translates_guesses = guesses_translated
        made[0].repeats = translator_repeats
        made[0].untagged = untagged
        return made[0]

    played = asyncio.run(
        play_table(
            listener,
            phones,
            seconds,
            group,
            translator,
            lambda _: {},
            speakable,
            dials,
            bubble_dials=bubble_dials,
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


def a_session(clock: SteppedClock) -> Starlette:
    """A session's web interface, as its startup puts it together, hearing through the Listener's fake, which hears
    nothing, on the stepped clock `clock`."""
    return session_gpu(
        SHARED_SECRET,
        FakeListener([], BUILDS),
        clock,
        GroupVoices.on_the_home_shelf(FakeHomeShelf(SteppedClock()), "a group"),
        FakeTranslator(clock, delay=0),
    )


class TestJoining:
    def test_the_hosts_phone_is_told_the_invite_and_a_guests_phone_that_arrives_with_it_is_let_in(self) -> None:
        async def joining() -> None:
            clock = SteppedClock()
            session = a_session(clock)
            async with StandInPhones(session, clock, clock.now()) as phones:
                hosts_phone = await phones.arrive(ArrivalWithHostPass(await a_host_pass(session)))
                assert isinstance(hosts_phone.told, HostsPhone)
                assert hosts_phone.told == HostsPhone(hosts_phone.told.invite, hosts_phone.told.audio_path)

                guests_phone = await phones.arrive(ArrivalWithInvite(hosts_phone.told.invite))
                assert guests_phone.told == GuestsPhone(guests_phone.told.audio_path)

        asyncio.run(joining())

    def test_a_phone_that_arrives_with_another_invite_is_refused(self) -> None:
        async def joining() -> None:
            clock = SteppedClock()
            session = a_session(clock)
            async with StandInPhones(session, clock, clock.now()) as phones:
                assert await closed_with(phones, ArrivalWithInvite("another-invite")) is Close.NOT_LET_IN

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

    def test_who_said_it_says_each_credit_with_its_turns_span_and_voice_as_data_none_for_a_new_voice(self) -> None:
        script = [
            Said("Ann", 1.0, "shall we start", heard_by={"host": 0.1}),
            Said("Bob", 4.0, "yes please", heard_by={"host": 0.1}),
            Said("Ann", 7.0, "first the hall", heard_by={"host": 0.1}),
        ]

        played = play(script, {"host": SimulatedPhone(sound_at(script, "host"))}, seconds=12)

        # Ann's and Bob's first turns each start a new voice; Ann's second is credited to hers, numbered by then.
        credits = [
            (moment.credited.start, moment.credited.end, moment.credited.voice)
            for moment in played.intestines
            if moment.lane == "Who said it" and moment.credited is not None
        ]
        assert credits == [(1.0, 1.44, None), (4.0, 5.0, None), (7.0, 7.2, "Voice 1")]
        # Every other moment, of Who said it or any lane, carries no credit.
        assert sum(moment.credited is not None for moment in played.intestines) == len(credits)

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

    def test_in_three_spoken_languages_each_reader_sees_only_their_own_as_heard(self) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone.", heard_by={"host": 0.1, "guest": 0.05, "another guest": 0.05}),
            Said("Minji", 5.0, "안녕하세요 여러분.", heard_by={"host": 0.05, "guest": 0.1, "another guest": 0.05}),
            Said("Wei", 9.0, "大家 早上好。", heard_by={"host": 0.05, "guest": 0.05, "another guest": 0.1}),
        ]
        phones = reading_in(script, {"host": "eng_Latn", "guest": "kor_Hang", "another guest": "zho_Hans"})

        played, _ = play_translating(
            script, phones, seconds=16, speakable=frozenset({"eng_Latn", "kor_Hang", "zho_Hans"})
        )

        assert last_bubbles(played, "host") == [
            "good morning everyone.",
            "[eng_Latn] 안녕하세요 여러분.",
            "[eng_Latn] 大家 早上好。",
        ]
        assert last_bubbles(played, "guest") == [
            "[kor_Hang] GOOD MORNING EVERYONE.",
            "안녕하세요 여러분.",
            "[kor_Hang] 大家 早上好。",
        ]
        assert last_bubbles(played, "another guest") == [
            "[zho_Hans] GOOD MORNING EVERYONE.",
            "[zho_Hans] 안녕하세요 여러분.",
            "大家 早上好。",
        ]

    def test_in_english_and_spanish_which_share_a_script_each_bubble_is_told_by_its_words(self) -> None:
        # Lucía speaks first, so no last language, which would be English, the first the Phone offers, tells hers.
        script = [
            Said("Lucía", 1.0, "buenos días a todos y bienvenidos.", heard_by={"host": 0.05, "guest": 0.1}),
            Said("Ann", 6.0, "good morning everyone and welcome.", heard_by={"host": 0.1, "guest": 0.05}),
        ]
        phones = reading_in(script, {"host": "eng_Latn", "guest": "spa_Latn"})

        played, translator = play_translating(script, phones, seconds=14, speakable=frozenset({"eng_Latn", "spa_Latn"}))

        assert last_bubbles(played, "host") == [
            "[eng_Latn] BUENOS DÍAS A TODOS Y BIENVENIDOS.",
            "good morning everyone and welcome.",
        ]
        assert last_bubbles(played, "guest") == [
            "buenos días a todos y bienvenidos.",
            "[spa_Latn] GOOD MORNING EVERYONE AND WELCOME.",
        ]
        assert {(asked.spoken_language, asked.reading_language) for asked in translator.asked} == {
            ("spa_Latn", "eng_Latn"),
            ("eng_Latn", "spa_Latn"),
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

    def test_a_word_whose_only_guesses_are_in_a_script_no_spoken_language_writes_is_kept_with_its_top_guess(
        self,
    ) -> None:
        # Minji speaks Korean in a session that hears only English.
        script = [
            Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1}),
            Said("Minji", 4.0, "안녕하세요 여러분", heard_by={"host": 0.1}),
        ]
        phones = reading_in(script, {"host": "eng_Latn"})

        played = play(script, phones, seconds=10)

        assert shown_by(played, "host") == [(1, "good morning everyone"), (2, "안녕하세요 여러분")]

    def test_a_korean_session_decodes_with_no_word_list_while_english_still_leans_on_librispeechs(self) -> None:
        # The speech model is unsure of one word, a little likelier to be "budjet" than "budget".
        script = [
            Said(
                "Minji",
                1.0,
                "the budget is ready",
                heard_by={"host": 0.1},
                misheard_by={"host": "the budjet is ready"},
                unsure=True,
            )
        ]

        # Each session shows what the decoder made likeliest: a word wherever most Grid runs' top texts have it, and
        # nothing said elsewhere, never "…".
        trusting = Dials.trusting_the_speech_model(0.5).word_scorer
        dials = Dials(
            word_scorer=dataclasses.replace(
                trusting,
                word_sureness=0.0,
                word_top_guess_share=10.0,
                word_start=-5.0,
                nothing_start=0.0,
                drowned_start=-100.0,
            )
        )

        in_english = play(script, reading_in(script, {"host": "eng_Latn"}), seconds=10, dials=dials)
        in_korean = play(script, reading_in(script, {"host": "kor_Hang"}), seconds=10, dials=dials, speakable=KOREAN)

        # English's word list knows "budget"; a Korean session has no word list to prefer it, so it keeps the speech
        # model's own likelier spelling (the fake's letters, j and g in turn).
        assert shown_by(in_english, "host") == [(1, "the budget is ready")]
        assert shown_by(in_korean, "host") == [(1, "the budjgjet is ready")]

    def test_more_than_about_2_s_in_another_language_starts_a_new_bubble_of_the_same_voice(self) -> None:
        # Minji says a Korean sentence, takes a breath of 1 s, too short to end her Bubble, then says 4 s of English.
        script = [
            Said("Minji", 1.0, "이번 분기 예산은 작년보다 많아요", heard_by={"host": 0.05, "guest": 0.1}),
            Said("Minji", 4.5, "let me share the numbers on screen now", heard_by={"host": 0.05, "guest": 0.1}),
        ]
        phones = reading_in(script, {"host": "eng_Latn", "guest": "kor_Hang"})

        played, _ = play_translating(script, phones, seconds=14, speakable=frozenset({"eng_Latn", "kor_Hang"}))

        assert last_bubbles(played, "host") == [
            "[eng_Latn] 이번 분기 예산은 작년보다 많아요",
            "let me share the numbers on screen now",
        ]
        assert last_bubbles(played, "guest") == [
            "이번 분기 예산은 작년보다 많아요",
            "[kor_Hang] LET ME SHARE THE NUMBERS ON SCREEN NOW",
        ]
        # Both are her voice's, and her Korean Bubble never showed an English word.
        assert len({bubble.voice for bubble in played.shown["guest"][-1].bubbles}) == 1
        first = played.shown["guest"][-1].bubbles[0].id
        shown_first = {
            text(bubble.translated + bubble.spoken)
            for shown in played.shown["guest"]
            for bubble in shown.bubbles
            if bubble.id == first
        }
        assert not any("let" in shown for shown in shown_first)

    def test_every_reader_takes_a_bubble_in_one_language_kept_once_any_reader_asked_for_its_translation(self) -> None:
        # Minji's Bubble starts in English, and its translation into Korean is asked for after her first English words;
        # her Korean after them can't change the language the Bubble is in for anyone, not even for the reader in
        # English, who never asked for a translation of it.
        script = [
            Said(
                "Minji",
                1.0,
                "okay team, thanks for coming today. 이번 분기 예산은 작년보다 정말 많이 늘었어요",
                heard_by={"host": 0.05, "guest": 0.1},
            )
        ]
        phones = reading_in(script, {"host": "eng_Latn", "guest": "kor_Hang"})

        played, translator = play_translating(script, phones, seconds=14, speakable=KOREAN_AND_ENGLISH)

        assert {asked.spoken_language for asked in translator.asked} == {"eng_Latn"}
        assert {asked.reading_language for asked in translator.asked} == {"kor_Hang"}
        # The reader in English saw it as heard throughout, never taken back to the Speaking cue.
        assert reader_showings(played, "host")[2:] == [
            ["okay team, thanks for"],
            ["okay team, thanks for coming today. 이번 분기"],
            ["okay team, thanks for coming today. 이번 분기 예산은 작년보다 정말 많이"],
            ["okay team, thanks for coming today. 이번 분기 예산은 작년보다 정말 많이 늘었어요"],
        ]

    def test_a_few_words_in_another_language_after_a_breath_stay_inside_their_bubble(self) -> None:
        script = [
            Said("Minji", 1.0, "이번 분기 예산은 작년보다 많아요", heard_by={"host": 0.05, "guest": 0.1}),
            Said("Minji", 4.5, "you know", heard_by={"host": 0.05, "guest": 0.1}),
        ]
        phones = reading_in(script, {"host": "eng_Latn", "guest": "kor_Hang"})

        played, _ = play_translating(script, phones, seconds=12, speakable=frozenset({"eng_Latn", "kor_Hang"}))

        assert last_bubbles(played, "guest") == ["이번 분기 예산은 작년보다 많아요 you know"]
        assert last_bubbles(played, "host") == ["[eng_Latn] 이번 분기 예산은 작년보다 많아요 YOU KNOW"]


KOREAN_AND_ENGLISH = frozenset({"eng_Latn", "kor_Hang"})


class TestSpokenLanguagesFollowEachPhone:
    def test_a_guest_joining_speaking_korean_has_only_speech_after_the_join_translated(self) -> None:
        # Ann talks before the Guest's Phone arrives at 6 s, saying it speaks Korean; Minji and Ann talk after.
        script = [
            Said("Ann", 1.0, "good morning everyone.", heard_by={"host": 0.1}),
            Said("Minji", 8.0, "안녕하세요 여러분.", heard_by={"host": 0.05, "guest": 0.1}),
            Said("Ann", 12.0, "shall we begin.", heard_by={"host": 0.1, "guest": 0.05}),
        ]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host"), reads_in="eng_Latn"),
            "guest": SimulatedPhone(
                sound_at(script, "guest"),
                clock_offset=0.1,
                stamps_late_by=0.1,
                arrives_at=6.0,
                taps_at_own_clock=6.1,
                reads_in="kor_Hang",
            ),
        }

        played, translator = play_translating(script, phones, seconds=18, speakable=KOREAN_AND_ENGLISH)

        # Ann's first Bubble, said while English alone was spoken, stays as heard and is never asked about.
        assert last_bubbles(played, "host") == [
            "good morning everyone.",
            "[eng_Latn] 안녕하세요 여러분.",
            "shall we begin.",
        ]
        assert last_bubbles(played, "guest") == ["안녕하세요 여러분.", "[kor_Hang] SHALL WE BEGIN."]
        assert {
            (said_in(asked.speech), asked.spoken_language, asked.reading_language) for asked in translator.asked
        } == {
            ("안녕하세요 여러분.", "kor_Hang", "eng_Latn"),
            ("shall we begin.", "eng_Latn", "kor_Hang"),
        }

    def test_a_bubble_said_before_a_language_joined_stays_as_shown_marked_not_translated(self) -> None:
        # The Host's Phone speaks Korean alone; Ann's English, which no Phone speaks yet, shows as heard. A Guest's
        # Phone then arrives speaking English, and Ann's next words are translated.
        script = [
            Said("Ann", 1.0, "good morning everyone.", heard_by={"host": 0.1}),
            Said("Ann", 10.0, "shall we begin.", heard_by={"host": 0.1, "guest": 0.05}),
        ]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang"),
            "guest": SimulatedPhone(
                sound_at(script, "guest"),
                clock_offset=0.1,
                stamps_late_by=0.1,
                arrives_at=3.0,
                taps_at_own_clock=3.1,
                reads_in="eng_Latn",
            ),
        }

        played, _ = play_translating(script, phones, seconds=16, speakable=KOREAN_AND_ENGLISH)

        assert last_bubbles_sent(played, "host") == [
            ("good morning everyone.", True),
            ("[kor_Hang] SHALL WE BEGIN.", False),
        ]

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

    def test_changing_i_speak_to_a_language_already_read_keeps_the_bubbles_shown_never_sending_its_earlier_ones(
        self,
    ) -> None:
        # The Host's Phone reads Korean from the start, and an English listener's keeps English spoken; the Guest's
        # Phone reads English until it says "I speak 한국어" at 6 s.
        script = [
            Said("Ann", 1.0, "good morning everyone.", heard_by={"host": 0.1, "guest": 0.05}),
            Said("Ann", 10.0, "shall we begin.", heard_by={"host": 0.1, "guest": 0.05}),
        ]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang"),
            "guest": SimulatedPhone(
                sound_at(script, "guest"),
                clock_offset=0.1,
                stamps_late_by=0.1,
                reads_in="eng_Latn",
                speaks_from=((6.0, "kor_Hang"),),
            ),
        }

        played, _ = play_translating(script, beside_a_listener(phones), seconds=16, speakable=KOREAN_AND_ENGLISH)

        assert last_bubbles(played, "host") == ["[kor_Hang] GOOD MORNING EVERYONE.", "[kor_Hang] SHALL WE BEGIN."]
        # Its English Bubble stays as it was, and the Korean one of the same speech is never sent it.
        assert last_bubbles(played, "guest") == ["good morning everyone.", "[kor_Hang] SHALL WE BEGIN."]
        assert "[kor_Hang] GOOD MORNING EVERYONE." not in {said for said, _ in last_bubbles_sent(played, "guest")}

    def test_a_phone_choosing_a_language_the_session_cant_hear_reads_in_it_without_it_being_spoken(self) -> None:
        script = [Said("Ann", 1.0, "good morning everyone.", heard_by={"host": 0.1, "guest": 0.05})]
        phones = reading_in(script, {"host": "eng_Latn", "guest": "kor_Hang"})

        # The session may hear English alone.
        played, translator = play_translating(script, phones, seconds=10)

        assert spoken_languages_told(played, "guest")[-1] == (("eng_Latn",), 2)
        assert last_bubbles(played, "guest") == ["[kor_Hang] GOOD MORNING EVERYONE."]
        assert last_bubbles(played, "host") == ["good morning everyone."]
        assert {(asked.spoken_language, asked.reading_language) for asked in translator.asked} == {
            ("eng_Latn", "kor_Hang")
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

    def test_the_first_translation_ask_mid_sentence_comes_after_about_2_5_s_of_final_speech_however_many_words(
        self,
    ) -> None:
        # Each of the Listener's fake's words lasts 0.5 s. Ann takes a breath of 1 s after her third word, too short to
        # end her Bubble, so her first four words take 3 s to say.
        script = [
            Said("Ann", 2.0, "good morning everyone", heard_by={"host": 0.1}),
            Said("Ann", 4.5, "shall we begin the meeting now", heard_by={"host": 0.1}),
        ]
        phones = beside_a_listener({"host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang")})

        played, _ = play_translating(script, phones, seconds=14)
        # Given a dial of 3.5 s instead, those 3 s are too few, and the first ask waits for more.
        slower, _ = play_translating(script, phones, seconds=14, bubble_dials=BubbleDials(ask_after=3.5))

        # Her four words are asked about once final, though six words were once needed; all her words are one Bubble.
        assert asked_about(played)[0] == "good morning everyone shall"
        assert asked_about(slower)[0] == "good morning everyone shall we begin the meeting"
        assert len(played.shown["host"][-1].bubbles) == 1

    def test_each_translation_ask_is_said_and_an_answer_that_showed_no_clause_is_said_unseen(self) -> None:
        script = [Said("Ann", 1.0, ANNS_UNPUNCTUATED, heard_by={"host": 0.1})]
        phones = beside_a_listener({"host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang")})

        played, _ = play_translating(script, phones, seconds=12)

        # The first answer's one clause ends no sentence while Ann may still be talking, so no reader ever sees it.
        said = [
            moment.label for moment in played.intestines if moment.lane == "Translation" and not moment.bubble_language
        ]
        assert said == ["asked", "answered", "answer unseen", "asked", "answered"]

    def test_a_waiting_clause_is_not_released_by_someone_else_starting_to_talk(self) -> None:
        # Bob cuts in while Ann is mid-clause, as in TestTalkingAtOnce; each has a Bubble of their own.
        ann = "so I think we should book the hall for friday"
        bob = "no wait the hall is taken."
        script = [
            Said("Ann", 1.0, ann, heard_by={"host": 0.1, "guest": 0.03}),
            Said("Bob", 4.0, bob, heard_by={"host": 0.03, "guest": 0.1}),
        ]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang"),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
        }

        played, _ = play_translating(script, phones, seconds=12)

        # Ann's clause waits, with the Speaking cue, until her own words are all saved, however much Bob says.
        anns = [showing[0] for showing in reader_showings(played, "host") if showing]
        assert list(dict.fromkeys(anns)) == ["• • •", "[kor_Hang] SO I THINK WE SHOULD BOOK THE HALL FOR FRIDAY"]
        assert reader_showings(played, "host")[-1] == [
            "[kor_Hang] SO I THINK WE SHOULD BOOK THE HALL FOR FRIDAY",
            "[kor_Hang] NO WAIT THE HALL IS TAKEN.",
        ]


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

    def test_a_sentence_ended_by_any_scripts_sentence_terminal_is_asked_about_and_shows_at_once(self) -> None:
        # Priya says one short Hindi sentence ending in "।", the danda, Hindi's full stop, and after a breath too short
        # to end her Bubble, a second; her Bubble lasts 4 s, more than the 2.5 s that would also ask. (Khmer's "។" is
        # one too, but no Phone may say it speaks Khmer yet.)
        script = [
            Said("Priya", 1.0, "मैं ठीक हूँ।", heard_by={"host": 0.1}),
            Said("Priya", 3.0, "और आप कैसे", heard_by={"host": 0.1}),
        ]
        phones = beside_a_listener(
            {"host": SimulatedPhone(sound_at(script, "host"), reads_in="eng_Latn")}, speaking="hin_Deva"
        )

        played, _ = play_translating(script, phones, seconds=12, speakable=frozenset({"hin_Deva"}))

        # Her first sentence is asked about as soon as its words are final, and its one clause shows then, ended by
        # "।", while she is still talking.
        assert asked_about(played)[0] == "मैं ठीक हूँ।"
        assert ["[eng_Latn] मैं ठीक हूँ। • • •"] in reader_showings(played, "host")


class TestRepeatingClauses:
    def test_neighbouring_clauses_whose_korean_repeats_show_as_one_keeping_the_longer(self) -> None:
        script = [Said("Ann", 1.0, "good morning everyone, shall we begin the meeting now.", heard_by={"host": 0.1})]
        phones = beside_a_listener({"host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang")})

        played, _ = play_translating(script, phones, seconds=10, translator_repeats=True)

        # The translator's fake says each clause's Korean again in the next. Her first clause, repeated in the second,
        # is not shown twice: the two show as one, with the longer Korean, once her sentence ends.
        assert reader_showings(played, "host") == [
            [],
            ["• • •"],
            ["[kor_Hang] GOOD MORNING EVERYONE, SHALL WE BEGIN THE MEETING NOW."],
        ]
        # The one clause covers both clauses' words.
        assert (
            text(played.shown["host"][-1].bubbles[0].heard) == "good morning everyone, shall we begin the meeting now."
        )
        assert asked_about(played) == [
            "good morning everyone, shall we begin the meeting",
            "good morning everyone, shall we begin the meeting now.",
        ]

    def test_a_clause_that_repeats_one_already_shown_still_shows(self) -> None:
        # Ann says the same sentence twice. Her first shows once its words are final; her second, though its Korean is
        # the same, is never merged into the one already shown.
        script = [Said("Ann", 1.0, "we book the hall. we book the hall.", heard_by={"host": 0.1})]
        phones = beside_a_listener({"host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang")})

        played, _ = play_translating(script, phones, seconds=10)

        assert reader_showings(played, "host") == [
            [],
            ["• • •"],
            ["[kor_Hang] WE BOOK THE HALL. • • •"],
            ["[kor_Hang] WE BOOK THE HALL. [kor_Hang] WE BOOK THE HALL."],
        ]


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
            assert shown_by(played, phone, at=BEFORE_ANNS_GUESS)[-1] == (1, "… … … hall")
            assert shown_by(played, phone)[-1] == (1, "[wa] [bak] [tha] hall")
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

    def test_a_reader_in_korean_sees_each_guess_in_korean_in_its_place_in_brackets_nothing_else_in_the_clause_changed(
        self,
    ) -> None:
        # As above, but the Host's Phone reads Korean, and the Guest's reads as heard.
        script = ANNS_WORDS_DROWNED_BY_BOB
        phones = {
            "host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang"),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
        }

        played, _ = play_translating(script, phones, seconds=25, dials=SURE_WORDS_OR_DROWNED)

        # The translator's fake puts each guess into Korean as its capitals tagged with the Reading language. Each fills
        # its own "…" of Ann's shown clause, in brackets; every other word of the clause stays as it was.
        assert reader_showings(played, "host")[-2:] == [
            [
                "[kor_Hang] GOOD MORNING EVERYONE",
                "[kor_Hang] AND TO YOU WELL NO WAIT STOP NOW",
                "[kor_Hang] … … … HALL",
            ],
            [
                "[kor_Hang] GOOD MORNING EVERYONE",
                "[kor_Hang] AND TO YOU WELL NO WAIT STOP NOW",
                "[kor_Hang] [kor_Hang:WA] [kor_Hang:BAK] [kor_Hang:THA] HALL",
            ],
        ]
        # Each guess is put into Korean by an ask of its own, given Ann's clause, in English and in Korean, said in the
        # Translation lane under labels of its own, never as a Translation ask.
        assert asks_said(played, "guess translation asked") == [
            f'Asked the translator for kor_Hang of the guess "[{guess}]" of "… … … hall", its clause shown as '
            '"[kor_Hang] … … … HALL".'
            for guess in ("wa", "bak", "tha")
        ]
        assert len(asks_said(played, "guess translated")) == 3
        assert asked_about(played) == [
            "good morning everyone",
            "and to you well no wait stop",
            "and to you well no wait stop now",
            "… … … hall",
        ]
        # The Bubble as heard and the Saved line keep the guesses as said, in English.
        assert text(played.shown["guest"][-1].bubbles[-1].translated) == "[wa] [bak] [tha] hall"
        assert shown_by(played, "host")[-1] == (1, "[wa] [bak] [tha] hall")

    def test_each_drowned_word_is_one_of_the_speech_models_timed_words_however_a_translation_spaces_its(
        self,
    ) -> None:
        # As above, but the translation writes each "…" against the words beside it, with no spaces, as a language
        # written without spaces would.
        script = ANNS_WORDS_DROWNED_BY_BOB
        phones = {
            "host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang"),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
        }

        played, _ = play_translating(
            script, phones, seconds=25, dials=SURE_WORDS_OR_DROWNED, drowned_words_unspaced=True
        )

        # Each of Ann's three Drowned words is still one "…" of her clause, so each guess fills its own.
        assert reader_showings(played, "host")[-1][-1] == "[kor_Hang] [kor_Hang:WA] [kor_Hang:BAK] [kor_Hang:THA] HALL"

    @pytest.mark.parametrize("written", [0, 2], ids=["a dropped …", "a doubled …"])
    def test_a_guess_fills_no_korean_clause_that_dropped_or_doubled_a_drowned_word_as_its_place_is_uncertain(
        self, written: int
    ) -> None:
        script = ANNS_WORDS_DROWNED_BY_BOB
        phones = {
            "host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang"),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
        }

        played, _ = play_translating(
            script, phones, seconds=25, dials=SURE_WORDS_OR_DROWNED, each_drowned_word_written=written
        )

        # Ann's clause in Korean has no "…", or two for each Drowned word, so which one a guess fills is uncertain:
        # it stays as first shown, and no guess is put into Korean.
        anns = {0: "[kor_Hang] HALL", 2: "[kor_Hang] … … … … … … HALL"}[written]
        assert reader_showings(played, "host")[-1][-1] == anns
        assert asks_said(played, "guess translation asked") == []
        assert shown_by(played, "host")[-1] == (1, "[wa] [bak] [tha] hall")

    def test_a_guess_put_into_korean_while_its_bubble_is_joined_into_another_shows_in_the_joined_bubble(self) -> None:
        # As above, each of the translator's fake's answers 3 s after it is asked. Ann's guesses are asked to be put
        # into Korean by 21 s; before they come back, the Host names Bob's voice and Ann's both Ann, which joins her
        # Bubble of "… … … hall" into the one before it.
        script = ANNS_WORDS_DROWNED_BY_BOB
        phones = {
            "host": SimulatedPhone(
                sound_at(script, "host"), reads_in="kor_Hang", names_voices=((22.0, 1, "Ann"), (22.0, 2, "Ann"))
            ),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
        }

        played, _ = play_translating(script, phones, seconds=30, dials=SURE_WORDS_OR_DROWNED, translator_delay=3.0)

        # The joined Bubble shows each guess in Korean as soon as it comes back.
        assert reader_showings(played, "host")[-2:] == [
            [
                "[kor_Hang] GOOD MORNING EVERYONE [kor_Hang] AND TO YOU WELL NO WAIT STOP NOW [kor_Hang] … … … HALL",
            ],
            [
                "[kor_Hang] GOOD MORNING EVERYONE [kor_Hang] AND TO YOU WELL NO WAIT STOP NOW [kor_Hang] "
                "[kor_Hang:WA] [kor_Hang:BAK] [kor_Hang:THA] HALL",
            ],
        ]

    def test_a_guess_that_failed_to_go_into_korean_leaves_its_drowned_word_as_it_was(self) -> None:
        script = ANNS_WORDS_DROWNED_BY_BOB
        phones = {
            "host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang"),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
        }

        played, _ = play_translating(script, phones, seconds=25, dials=SURE_WORDS_OR_DROWNED, guesses_translated=False)

        # Ann's clause shows as it first showed, its "…" in grey; the Saved line still shows the guesses as said.
        assert reader_showings(played, "host")[-1][-1] == "[kor_Hang] … … … HALL"
        said = [moment.label for moment in played.intestines if moment.lane == "Translation"]
        assert said.count("no guess translation") == 3
        assert shown_by(played, "host")[-1] == (1, "[wa] [bak] [tha] hall")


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


class TestJoiningVoices:
    def test_a_person_whose_first_turns_started_two_voices_is_shown_as_one_on_every_phone_once_both_have_said_enough(
        self,
    ) -> None:
        script = ann_unsure_then_sure()

        played = play(script, at_anns_table(script), seconds=ANNS_SECONDS)

        # Her first lines, which sound unlike her, were shown in a voice of their own, and her full lines, murmured
        # over, in another.
        before = {words: voice for voice, words in shown_by(played, "host", at=36.0)}
        assert before[ANNS_UNSURE[0]] == before[ANNS_UNSURE[1]] == before[ANNS_UNSURE[2]]
        assert before[PLAN] not in {voice for words, voice in before.items() if words != PLAN}
        # Once both her voices hold 10 s of speech and sound like one person, while the smaller spoke recently, every
        # line she said shows one voice, on every Phone, its words as she said them.
        for phone in ("host", "guest"):
            hers = [(voice, words) for voice, words in shown_by(played, phone) if words not in OTHERS_WORDS]
            assert " ".join(words for _, words in hers) == " ".join([*ANNS_UNSURE, PLAN, HALL, TIME, FOOD])
            assert len({voice for voice, _ in hers}) == 1
            # Her Bubbles, read as heard, keep their words and show her one voice too.
            bubbles = [
                bubble for bubble in played.shown[phone][-1].bubbles if text(bubble.translated) not in OTHERS_WORDS
            ]
            assert " ".join(text(bubble.translated) for bubble in bubbles) == " ".join(words for _, words in hers)
            assert {bubble.voice for bubble in bubbles} == {voice for voice, _ in hers}

    def test_a_join_keeps_every_clause_a_reader_in_korean_was_shown_and_asks_only_about_words_not_yet_translated(
        self,
    ) -> None:
        # Ann turns away mid-turn, and her next words sound like someone new, so they start a voice and a Bubble of their
        # own. Once a clause of each Bubble shows, the Host names both voices Ann, which joins them.
        script = ANN_TURNING_AWAY
        phones = beside_a_listener(
            {"host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang", names_voices=NAMED_ANN_TWICE)}
        )

        played, _ = play_translating(script, phones, seconds=20, translator_delay=1.0)

        # Her two Bubbles become one, highlighted, holding every clause shown in either, unchanged and in the order
        # said; no showing in between lacks one. Only then does the rest of what she said show.
        assert reader_showings(played, "host")[-4:] == [
            ["[kor_Hang] GOOD MORNING EVERYONE, [kor_Hang] SHALL WE BEGIN THE MEETING", "• • •"],
            [
                "[kor_Hang] GOOD MORNING EVERYONE, [kor_Hang] SHALL WE BEGIN THE MEETING",
                "[kor_Hang] FIRST THE HALL IS BOOKED, • • •",
            ],
            [
                "[kor_Hang] GOOD MORNING EVERYONE, [kor_Hang] SHALL WE BEGIN THE MEETING [kor_Hang] FIRST THE HALL IS "
                "BOOKED, • • •"
            ],
            [
                "[kor_Hang] GOOD MORNING EVERYONE, [kor_Hang] SHALL WE BEGIN THE MEETING [kor_Hang] FIRST THE HALL IS "
                "BOOKED, [kor_Hang] THEN THE FOOD IS COMING SOON"
            ],
        ]
        # Her first Bubble in Korean, numbered after her first in English, the listener's.
        assert [shown.bubbles_corrected for shown in played.shown["host"] if shown.bubbles_corrected] == [(1,)]
        # The joined Bubble isn't translated again: after the join, only the words no clause shows yet are asked about,
        # with every shown clause as what was said before; asked once more once all saved, as they end no sentence.
        assert asked_about(played) == [
            "good morning everyone, shall we begin the meeting",
            "shall we begin the meeting",
            "first the hall is booked, then the",
            "then the food is coming soon",
            "then the food is coming soon",
        ]
        assert asks_said(played)[-1] == (
            'Asked the translator for kor_Hang of "then the food is coming soon", its Bubble already showing '
            '"[kor_Hang] GOOD MORNING EVERYONE, [kor_Hang] SHALL WE BEGIN THE MEETING [kor_Hang] FIRST THE HALL IS '
            'BOOKED,".'
        )

    def test_a_join_shows_words_said_before_a_moved_in_clause_ahead_of_it_never_in_one_clause_with_words_after_it(
        self,
    ) -> None:
        # Ann's second clause waits, unshown, while she says it; meanwhile her words turned away, from 3 s, show as a
        # clause of their own voice's Bubble. She goes on, facing the Host's Phone again, and the Host names both
        # voices Ann at 9 s, while her second clause still waits.
        script = [
            Said("Ann", 1.0, "good morning everyone, shall we begin", heard_by={"host": 0.1, "guest": 0.03}),
            Said("Ann turned away", 3.0, "first the hall is booked.", heard_by={"host": 0.03, "guest": 0.1}),
            Said("Ann", 5.0, "the meeting now and then we eat.", heard_by={"host": 0.1, "guest": 0.03}),
        ]
        phones = {
            "host": SimulatedPhone(
                sound_at(script, "host"), reads_in="kor_Hang", names_voices=((9.0, 1, "Ann"), (9.0, 2, "Ann"))
            ),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
        }

        played, _ = play_translating(script, phones, seconds=20)

        # Her waiting words, said before those turned away, are asked about on their own and show before them; what
        # she said after shows after them.
        (made_one,) = [shown for shown in played.shown["host"] if shown.bubbles_corrected]
        assert [text(bubble.translated) for bubble in made_one.bubbles] == [
            "[kor_Hang] GOOD MORNING EVERYONE, [kor_Hang] SHALL WE BEGIN [kor_Hang] FIRST THE HALL IS BOOKED."
        ]
        # Before the join, 2.5 s of her speech since her first ask, her turn away among it, asked again of her clause.
        assert asked_about(played) == [
            "good morning everyone, shall we begin",
            "first the hall is booked.",
            "shall we begin the meeting now and",
            "shall we begin",
            "the meeting now and",
            "now and then we eat.",
            "the meeting now and",
        ]
        assert text(played.shown["host"][-1].bubbles[0].translated) == (
            "[kor_Hang] GOOD MORNING EVERYONE, [kor_Hang] SHALL WE BEGIN [kor_Hang] FIRST THE HALL IS BOOKED. "
            "[kor_Hang] THE MEETING NOW AND"
        )

    @pytest.mark.parametrize(
        ("anns_end", "turned_away_starts", "joined"),
        [
            ("meeting.", ". first", "MEETING. FIRST"),
            ("meeting", ". first", "MEETING . FIRST"),
            ("meeting …", "… first", "MEETING … … FIRST"),
        ],
        ids=["a doubled full stop", "a full stop standing alone", "two drowned words"],
    )
    def test_where_joined_clauses_meet_a_doubled_mark_shows_once_and_nothing_else_changes(
        self, anns_end: str, turned_away_starts: str, joined: str
    ) -> None:
        # As above, but the translator's fake leaves each clause untagged, so the end of Ann's clauses meets the start
        # of those said turned away.
        script = [
            Said("Ann", 1.0, f"good morning everyone, shall we begin the {anns_end}", heard_by={"host": 0.1}),
            Said("Ann turned away", 5.5, f"{turned_away_starts} the hall is booked, then", heard_by={"host": 0.1}),
        ]
        phones = beside_a_listener(
            {"host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang", names_voices=NAMED_ANN_TWICE)}
        )

        played, _ = play_translating(script, phones, seconds=20, untagged=True)

        # Where they meet, words are one space apart, and only a mark both give shows once.
        (made_one,) = [shown for shown in played.shown["host"] if shown.bubbles_corrected]
        (bubble,) = made_one.bubbles
        assert text(bubble.translated) == f"GOOD MORNING EVERYONE, SHALL WE BEGIN THE {joined} THE HALL IS BOOKED, THEN"


# Ann, from 1 s, then from 5.5 s turned away, so her words after sound like someone else's.
ANN_TURNING_AWAY = [
    Said("Ann", 1.0, "good morning everyone, shall we begin the meeting", heard_by={"host": 0.1}),
    Said("Ann turned away", 5.5, "first the hall is booked, then the food is coming soon", heard_by={"host": 0.1}),
]
# The Host names both of Ann's voices Ann at 12.5 s, once a clause of each shows.
NAMED_ANN_TWICE = ((12.5, 1, "Ann"), (12.5, 2, "Ann"))


PLAN, HALL, TIME, FOOD = (
    "so the plan for today is simple",
    "first we book the hall",
    "then we tell everyone the time",
    "and then we bring the food",
)


def ann_unsure_then_sure(first_lines: int = 3, full_lines: tuple[str, ...] = (PLAN, HALL, TIME, FOOD)) -> list[Said]:
    """Ann's script at a table of four, each line heard by the Host's Phone and a Guest's, the Guest's fainter: her
    `first_lines` of ANNS_UNSURE, which the voiceprint is unsure of, between the others' short replies; then the others
    talk a while, so each Phone's room holds them all; and then, from 27 s, her `full_lines`, one after another, a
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
    def test_a_voice_one_phone_names_shows_its_name_on_every_phone_and_is_kept_for_the_group_at_once(self) -> None:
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
        assert [voice.name for voice in GroupVoices.on_the_home_shelf(shelf, "our group").remembered()] == ["Ann"]


def a_group_that_named_ann() -> GroupVoices:
    """A Group whose last session, where Ann talked and then Bob, named Ann's voice and left Bob's unnamed."""
    script = [
        Said("Ann", 1.0, "shall we start", heard_by={"host": 0.1}),
        Said("Bob", 4.0, "yes please", heard_by={"host": 0.1}),
        Said("Ann", 7.0, "first we book the hall", heard_by={"host": 0.1}),
    ]
    voices = GroupVoices.on_the_home_shelf(FakeHomeShelf(SteppedClock()), "our group")
    phone = SimulatedPhone(sound_at(script, "host"), names_voices=((12.0, 1, "Ann"),))
    play(script, {"host": phone}, seconds=16, voices=voices)
    return voices


class TestRecognisingVoices:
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
