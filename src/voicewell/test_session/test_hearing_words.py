import asyncio
from collections.abc import Callable, Mapping, Sequence
from collections.abc import Set as AbstractSet
from concurrent.futures import ThreadPoolExecutor

import pytest
import torch

from voicewell.session.ids import PhraseId
from voicewell.session.listener import HeardAs
from voicewell.session.listener.speech_models import LoadedSpeechModels, WordsHeard
from voicewell.session.listener.speech_models.fake import Drafted, FakeSpeechModels
from voicewell.shared.languages import LanguageCode, SpokenLanguage


async def does[A, B](work: Callable[[A], B], on: A) -> B:
    return await asyncio.to_thread(work, on)


def settled(models: FakeSpeechModels, *, at_once: int) -> WordsHeard | None:
    loaded = LoadedSpeechModels(models.encoder, models.llm, models.letters, at_once=at_once)
    return asyncio.run(loaded.settled(models.sounds, does))


def words_heard(models: FakeSpeechModels, *, at_once: int = 1) -> WordsHeard:
    heard = settled(models, at_once=at_once)
    assert heard is not None
    return heard


async def judged(models: FakeSpeechModels, said: Sequence[tuple[SpokenLanguage, str]]) -> Sequence[HeardAs]:
    loaded = LoadedSpeechModels(models.encoder, models.llm, models.letters, at_once=1)
    heard = await loaded.settled(models.sounds, does)
    assert heard is not None
    return await heard.judged(said, does)


def doubted(heard: HeardAs) -> list[str]:
    return [part.says for part in heard.says if part.in_doubt]


def fittest(hearings: Sequence[HeardAs]) -> str:
    return max(hearings, key=lambda heard: heard.fit).words


def fit_of(words: str, hearings: Sequence[HeardAs]) -> float:
    return next(heard.fit for heard in hearings if heard.words == words)


class TestSettlingOnWords:
    @pytest.mark.parametrize(
        ("drafted", "said"),
        [
            ("we will eat in the hall", "we will meet in the hall"),
            ("we will meat in the hole tomorow", "we will meet in the hall tomorrow"),
            ("shall we start start", "shall we start"),
        ],
    )
    def test_what_the_first_model_misheard_the_second_puts_right(self, drafted: str, said: str) -> None:
        heard = words_heard(FakeSpeechModels(Drafted(drafted), llm_hears={"eng_Latn": said}))

        assert fittest(heard.hearings) == said

    @pytest.mark.parametrize(("less_sure_by", "languages"), [(0.5, {"eng_Latn", "kor_Hang"}), (15.0, {"eng_Latn"})])
    def test_a_language_that_hardly_fits_the_sound_isnt_offered(
        self, less_sure_by: float, languages: AbstractSet[LanguageCode]
    ) -> None:
        drafted = Drafted("i am sorry", less_sure_of={"아이 앰 쏘리요": less_sure_by})

        heard = words_heard(FakeSpeechModels(drafted, llm_hears={"eng_Latn": "i am sorry", "kor_Hang": "아이 앰 쏘리"}))

        assert {hearing.language for hearing in heard.hearings} == languages
        assert fittest(heard.hearings) == "i am sorry"

    @pytest.mark.parametrize("drafted", ["we will", ""])
    def test_words_that_only_another_phone_caught_are_offered_too(self, drafted: str) -> None:
        models = FakeSpeechModels(Drafted(drafted), Drafted("we will meet"), llm_hears={"eng_Latn": "we will meat"})

        assert "we will meet" in [hearing.words for hearing in words_heard(models).hearings]

    def test_nothing_is_made_up_where_the_first_model_hears_nothing(self) -> None:
        models = FakeSpeechModels(Drafted(""), llm_hears={"eng_Latn": "thank you"})

        assert settled(models, at_once=1) is None

    def test_putting_letters_right_in_a_long_line_reads_little_of_it_again(self) -> None:
        said = "we will meet in the hall tomorrow and then we will eat before the train leaves for the coast"
        drafted = said.replace("will", "wil").replace("train", "trane")
        models = FakeSpeechModels(Drafted(drafted), llm_hears={"eng_Latn": said})

        assert fittest(words_heard(models).hearings) == said
        assert models.letters_read < 3 * len(said)

    @pytest.mark.parametrize("drafted", ["we will meet in the hall", "we wil eet in the hal"])
    def test_the_second_models_doubt_counts_for_every_letter_though_some_were_put_right(self, drafted: str) -> None:
        said = "we will meet in the hall"

        sure, unsure = (
            words_heard(FakeSpeechModels(Drafted(drafted), llm_hears={"eng_Latn": said}, llm_is_sure=sureness))
            for sureness in (20.0, 5.0)
        )

        assert fit_of(said, sure.hearings) - fit_of(said, unsure.hearings) == pytest.approx(1.13, abs=0.01)

    @pytest.mark.parametrize(
        ("drafted", "said", "in_doubt"),
        [
            ("we will meet", "we will meet", []),
            ("we will meat", "we will meet", ["meet"]),
            ("don't eat it", "don't meet it", ["meet"]),
            ("ខ្ញុំទៅសាលា", "ខ្ញុំមកសាលា", ["មក"]),
        ],
    )
    def test_only_a_word_the_models_hear_apart_is_in_doubt(
        self, drafted: str, said: str, in_doubt: Sequence[str]
    ) -> None:
        language: SpokenLanguage = "eng_Latn" if said.isascii() else "khm_Khmr"

        heard = words_heard(FakeSpeechModels(Drafted(drafted), llm_hears={language: said}))

        assert next(doubted(each) for each in heard.hearings if each.words == said) == in_doubt

    def test_a_reading_with_a_letter_no_language_uses_fits_badly_and_the_others_are_still_judged(self) -> None:
        models = FakeSpeechModels(
            Drafted("i met soren today", {"ø": 25.0}), llm_hears={"eng_Latn": "i met soren today"}
        )
        readings: list[tuple[SpokenLanguage, str]] = [
            ("eng_Latn", "I met Soren today."),
            ("eng_Latn", "I met Søren today."),
        ]

        good, odd = asyncio.run(judged(models, readings))

        assert good.fit > odd.fit
        assert doubted(good) == []
        assert doubted(odd) == ["Søren"]

    def test_live_words_dont_wait_until_a_line_is_settled(self) -> None:
        models = FakeSpeechModels(Drafted("we wil eet"), llm_hears={"eng_Latn": "we will meet"})
        done = list[str]()

        async def both() -> None:
            one_at_a_time = ThreadPoolExecutor(max_workers=1)

            async def in_turn[A, B](work: Callable[[A], B], on: A) -> B:
                return await asyncio.get_running_loop().run_in_executor(one_at_a_time, work, on)

            loaded = LoadedSpeechModels(models.encoder, models.llm, models.letters, at_once=1)

            async def settles() -> None:
                await loaded.settled(models.sounds, in_turn)
                done.append("settled")

            async def shows_live() -> None:
                await loaded.live({PhraseId(1): models.sounds[0]}, in_turn)
                done.append("live")

            await asyncio.gather(settles(), shows_live())

        asyncio.run(both())

        assert done == ["live", "settled"]

    def test_readings_taken_side_by_side_settle_as_they_do_one_by_one(self) -> None:
        drafted = Drafted("i an sorri", less_sure_of={"아이 앰 쏘리요": 0.5})
        said: Mapping[SpokenLanguage, str] = {"eng_Latn": "i am sorry", "kor_Hang": "아이 앰 쏘리"}

        one_by_one, side_by_side = (
            words_heard(FakeSpeechModels(drafted, Drafted("i am"), llm_hears=said), at_once=at_once).hearings
            for at_once in (1, 3)
        )

        assert {"i am sorry", "아이 앰 쏘리", "i am"} <= {hearing.words for hearing in side_by_side}
        assert [hearing.words for hearing in side_by_side] == [hearing.words for hearing in one_by_one]
        assert [hearing.fit for hearing in side_by_side] == pytest.approx([hearing.fit for hearing in one_by_one])

    def test_a_suggested_reading_is_judged_by_how_well_it_fits_the_sound(self) -> None:
        heard = words_heard(FakeSpeechModels(Drafted("we will meet"), llm_hears={"eng_Latn": "we will meet"}))

        async def judged() -> Sequence[HeardAs]:
            return await heard.judged([("eng_Latn", "We will meet."), ("eng_Latn", "We will eat.")], does)

        meet, eat = asyncio.run(judged())

        assert meet.words == "We will meet."
        assert meet.fit > eat.fit + 10

    def test_a_reading_that_fails_halfway_leaves_the_next_one_judged_as_ever(self) -> None:
        said, misread, reread = "we will eat at the coast", "we will meet at the coast", "we will eat at the boats"
        models = FakeSpeechModels(Drafted(said), llm_hears={"eng_Latn": said})
        undisturbed = asyncio.run(judged(models, [("eng_Latn", reread)]))

        async def judged_after_a_failure() -> Sequence[HeardAs]:
            loaded = LoadedSpeechModels(models.encoder, models.llm, models.letters, at_once=1)
            heard = await loaded.settled(models.sounds, does)
            assert heard is not None
            models.fails_once_read = True
            with pytest.raises(torch.OutOfMemoryError):
                await heard.judged([("eng_Latn", misread)], does)
            models.fails_once_read = False
            return await heard.judged([("eng_Latn", reread)], does)

        assert asyncio.run(judged_after_a_failure()) == undisturbed

    def test_judging_a_reading_that_only_ends_differently_reads_only_its_end(self) -> None:
        said = "we will eat before the train leaves for the coast"
        models = FakeSpeechModels(Drafted(said), llm_hears={"eng_Latn": said})
        heard = words_heard(models)
        read_before = models.letters_read

        async def judged() -> Sequence[HeardAs]:
            return await heard.judged([("eng_Latn", "We will eat before the train leaves for the boats.")], does)

        asyncio.run(judged())

        assert 0 < models.letters_read - read_before <= len("boats")
