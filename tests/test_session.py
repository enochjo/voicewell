"""A session, from the outside, entered two ways. Joining and the Front desk asks enter by its startup, put together
with the Listener's fake and the stepped clock: the asks are made as the Front desk makes them, and Stand-in Phones join
as Phones join. Everything heard enters by playing a table of Simulated Phones."""

import asyncio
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
    ShownWord,
)
from voicewell.played_table import (
    TODAYS_BUBBLE_DIALS,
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
) -> PlayedTable:
    """A session held to English, with Stand-in Phones playing each of `phones` at the table, by name, the
    first being the Host's Phone and the rest Guests' Phones, from the session's start until `seconds` after it, the
    Listener's fake hearing as `script` says, failing at the beat `fails_at_beat` if given; of the Group whose voices
    are `voices`, or of a Group that remembers nobody; the translator's fake answering each translation at once; its
    Listener colouring each Phone's voiceprints with its room's share in `rooms`, by its name; its Transcript made by
    `dials`, today's unless given."""
    played, _ = play_translating(
        script, phones, seconds, fails_at_beat=fails_at_beat, voices=voices, rooms=rooms, dials=dials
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
) -> tuple[PlayedTable, FakeTranslator]:
    """A session played as `play` plays it, its Transcript made by `dials` and its Bubbles by `bubble_dials`, each
    today's unless given, with the
    translator's fake answering each translation and each guess `translator_delay` seconds after it is asked for,
    failing each if `translator_fails`, guessing nothing was said at every "…" if `guesses_nothing`; and that fake, as
    the session left it."""
    listener = FakeListener(script, BUILDS, fails_at_beat=fails_at_beat, rooms=rooms)
    group = voices if voices is not None else GroupVoices.on_the_home_shelf(FakeHomeShelf(SteppedClock()), "a group")
    made: list[FakeTranslator] = []

    def translator(clock: SteppedClock) -> FakeTranslator:
        made.append(FakeTranslator(clock, translator_delay))
        made[0].fails = translator_fails
        made[0].guesses_nothing = guesses_nothing
        return made[0]

    played = asyncio.run(
        play_table(
            listener,
            phones,
            seconds,
            group,
            translator,
            lambda _: {},
            ENGLISH,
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


def bubble_showings(played: PlayedTable, phone: str) -> list[list[tuple[str, str]]]:
    """Every Bubble the Phone named `phone` showed, in turn, from when it was let in: each Bubble it showed, in the
    order shown, as its translated words and then its spoken words, shown in grey; only changes to its Bubbles
    count."""
    showings = [
        [(text(bubble.translated), text(bubble.spoken)) for bubble in shown.bubbles] for shown in played.shown[phone]
    ]
    return [showing for before, showing in zip([None, *showings], showings, strict=False) if showing != before]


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
        ENGLISH,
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


# Five translated words held back, so a test of what is held back sees it whatever today's count is.
FIVE_HELD_BACK = BubbleDials(held_back=5)


class TestBubbles:
    def test_a_reader_in_korean_sees_spoken_words_in_grey_in_a_bubble_until_their_translation_replaces_them(
        self,
    ) -> None:
        # The Guest's Phone hasn't chosen a Reading language.
        script = [Said("Ann", 1.0, "good morning everyone.", heard_by={"host": 0.1, "guest": 0.1})]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang"),
            "guest": SimulatedPhone(sound_at(script, "guest")),
        }

        played, _ = play_translating(script, phones, seconds=7, translator_delay=1.0, bubble_dials=FIVE_HELD_BACK)

        # The translator's fake answers with the words in capitals, tagged with the Reading language. Until the sentence
        # is finished, the last few words of its translation are held back, and their spoken words with them. Ann heard
        # on the Guest's Phone too shows one Bubble, as she shows one Live line.
        assert bubble_showings(played, "host") == [
            [],
            [("", "good morning")],
            [("", "")],
            [("", "everyone.")],
            [("[kor_Hang] GOOD MORNING EVERYONE.", "")],
        ]
        # Beneath it, in small text, the words heard behind its translation, those asked for included; none before.
        heard = [tuple(text(bubble.heard) for bubble in shown.bubbles) for shown in played.shown["host"]]
        assert list(dict.fromkeys(heard)) == [(), ("",), ("good morning",), ("good morning everyone.",)]

    def test_each_translation_ask_is_said_and_an_answer_for_words_since_changed_is_said_unseen(self) -> None:
        script = [Said("Ann", 1.0, "good morning everyone, shall we begin the meeting now.", heard_by={"host": 0.1})]
        phones = {"host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang")}

        # Each answer takes longer than Ann takes to say her next words, and within the time limit.
        played, translator = play_translating(
            script, phones, seconds=12, translator_delay=2.5, bubble_dials=BubbleDials(time_limit=5.0)
        )

        # The first two answers arrive for words since changed, so no reader ever sees them; the last is shown.
        assert [said_in(asked.speech) for asked in translator.asked] == [
            "good morning",
            "good morning everyone, shall we begin",
            "good morning everyone, shall we begin the meeting now.",
        ]
        said = [moment.label for moment in played.intestines if moment.lane == "Translation"]
        assert said == ["asked", "answered", "answer unseen"] * 2 + ["asked", "answered"]
        translations = {translated for showing in bubble_showings(played, "host") for translated, _ in showing}
        assert translations == {"", "[kor_Hang] GOOD MORNING EVERYONE, SHALL WE BEGIN THE MEETING NOW."}


class TestSlowTranslations:
    @pytest.mark.parametrize(("delay", "fails"), [(30.0, False), (0.0, True)], ids=["past the time limit", "failing"])
    def test_a_translation_past_the_time_limit_or_failed_is_given_up_unretried_and_the_spoken_words_stay_shown(
        self, delay: float, fails: bool
    ) -> None:
        script = [Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1})]

        played, translator = play_translating(
            script,
            {"host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang")},
            seconds=7,
            translator_delay=delay,
            translator_fails=fails,
        )

        assert bubble_showings(played, "host") == [
            [],
            [("", "good morning")],
            [("", "good morning everyone")],
        ]
        # Each change asks once, and nothing asks again.
        assert [said_in(asked.speech) for asked in translator.asked] == ["good morning", "good morning everyone"]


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
