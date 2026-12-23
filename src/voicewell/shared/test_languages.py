"""The languages table, asked its questions with real sample text in each language, as every part of Voicewell asks
them: the one place where languages differ, so the one seam all of them vary across."""

from voicewell.session.config import shipped_config
from voicewell.shared import languages

# What a run of these tests reserves of the Mac's memory budget, in MB, for GlotLID: its most resident memory, 862 MB
# under /usr/bin/time -l, less a bare pytest run's 42 MB.
MEMORY_MB = 820

# How sure GlotLID must be to settle a script tie, as the shipped Config says.
SURE = shipped_config().translation.shared_script_sureness


class TestTellingABubblesLanguage:
    def test_a_stretch_is_in_the_source_language_with_the_most_runs_in_its_own_script(self) -> None:
        korean_english_spanish = frozenset({"kor_Hang", "eng_Latn", "spa_Latn"})
        # Two English loanwords are two runs of Latin letters, against four of Hangul.
        assert (
            languages.language_of("이번 quarter의 budget은 작년보다", korean_english_spanish, None, SURE) == "kor_Hang"
        )
        assert languages.language_of("我们用Zoom开会", frozenset({"zho_Hans", "eng_Latn"}), None, SURE) == "zho_Hans"
        assert (
            languages.language_of("good morning everyone", frozenset({"kor_Hang", "eng_Latn"}), None, SURE)
            == "eng_Latn"
        )

    def test_a_script_tie_is_settled_by_glotlid_reading_the_words_among_the_tied_languages_only(self) -> None:
        english_spanish = frozenset({"eng_Latn", "spa_Latn"})
        # Against what the voice last spoke: the words decide.
        assert languages.language_of("buenos días a todos", english_spanish, "eng_Latn", SURE) == "spa_Latn"
        assert languages.language_of("good morning everyone", english_spanish, "spa_Latn", SURE) == "eng_Latn"
        # Korean's Hangul is in no tie, so GlotLID's choice of any other language never counts.
        assert languages.language_of(
            "hola cómo estás", frozenset({"eng_Latn", "spa_Latn", "kor_Hang"}), None, SURE
        ) == ("spa_Latn")
        # Chinese characters alone, which Japanese writes too: Chinese is GlotLID's cmn_Hani, not its own code.
        chinese_japanese = frozenset({"zho_Hans", "jpn_Jpan"})
        assert languages.language_of("我们明天开会", chinese_japanese, "jpn_Jpan", SURE) == "zho_Hans"
        assert languages.language_of("会議室", chinese_japanese, "zho_Hans", SURE) == "jpn_Jpan"
