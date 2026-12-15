"""The languages table, asked its questions with real sample text in each language, as every part of Voicewell asks
them: the one place where languages differ, so the one seam all of them vary across."""

import re
from pathlib import Path

import pytest

from voicewell import languages

# The Phone page's own list of Reading languages, as it was built.
PHONE_LINK = Path(__file__).parents[1] / "phone_page/src/phone_link.ts"


def phone_reading_languages() -> dict[str, str]:
    """Each Reading language the Phone page offers, by its code, with the name it shows."""
    listed = PHONE_LINK.read_text().split("export const readingLanguages = {")[1].split("}")[0]
    return dict(re.findall(r'(\w{3}_\w{4}): "([^"]+)"', listed))


class TestWhichLanguages:
    def test_the_phone_offers_every_readable_language_by_its_own_name_and_english_and_korean_speakable(self) -> None:
        assert phone_reading_languages() == {code: languages.own_name(code) for code in languages.readable()}
        assert list(languages.readable()) == [
            "eng_Latn",
            "spa_Latn",
            "por_Latn",
            "ita_Latn",
            "fra_Latn",
            "ind_Latn",
            "deu_Latn",
            "arb_Arab",
            "zho_Hans",
            "kor_Hang",
            "jpn_Jpan",
            "hin_Deva",
            "ben_Beng",
            "swh_Latn",
            "yor_Latn",
        ]
        assert languages.speakable() == ("eng_Latn", "kor_Hang")
        assert set(languages.speakable()) <= set(languages.readable())


class TestCuttingIntoWords:
    def test_each_language_is_cut_into_the_words_its_readers_see(self) -> None:
        assert languages.words("Good morning everyone", "eng_Latn") == ["Good", "morning", "everyone"]
        assert languages.words("이번 quarter의 budget은 작년보다", "kor_Hang") == [
            "이번",
            "quarter의",
            "budget은",
            "작년보다",
        ]
        # No spaces between words: each character a word, a word borrowed in Latin letters kept whole.
        assert languages.words("来週の会議はZoomで", "jpn_Jpan") == ["来", "週", "の", "会", "議", "は", "Zoom", "で"]
        assert languages.words("我们用Zoom开会", "zho_Hans") == ["我", "们", "用", "Zoom", "开", "会"]
        # Spaces only between phrases: cut by a dictionary of its words.
        assert languages.words("ខ្ញុំស្រលាញ់ភាសាខ្មែរ", "khm_Khmr") == ["ខ្ញុំ", "ស្រលាញ់", "ភាសាខ្មែរ"]


class TestScoringUnits:
    def test_english_is_scored_in_words_cleaned_as_chime_8_cleans_them(self) -> None:
        assert languages.scoring_units("Good morning, everyone! The colour is grey.", "eng_Latn") == [
            "good",
            "morning",
            "everyone",
            "the",
            "color",
            "is",
            "gray",
        ]

    def test_other_word_languages_keep_their_accents_and_every_word(self) -> None:
        assert languages.scoring_units("La reunión empieza mañana, ¿vale? Ha dicho: eh.", "spa_Latn") == [
            "la",
            "reunión",
            "empieza",
            "mañana",
            "vale",
            "ha",
            "dicho",
            "eh",
        ]

    def test_character_languages_are_scored_in_visible_characters_with_a_borrowed_word_whole(self) -> None:
        # Each Hangul syllable whole, never split into its letters.
        assert languages.scoring_units("이번 quarter의 budget은 작년보다 늘었다.", "kor_Hang") == [
            "이",
            "번",
            "quarter",
            "의",
            "budget",
            "은",
            "작",
            "년",
            "보",
            "다",
            "늘",
            "었",
            "다",
        ]
        # Kana keep their voicing marks: が stays が.
        assert languages.scoring_units("会議がZoomで、ありました。", "jpn_Jpan") == [
            "会",
            "議",
            "が",
            "zoom",
            "で",
            "あ",
            "り",
            "ま",
            "し",
            "た",
        ]
        # A consonant with its stacked signs counts once, and the zero-width space between words is no character.
        assert languages.scoring_units("ខ្ញុំ\u200bស្រលាញ់ភាសាខ្មែរ។", "khm_Khmr") == [
            "ខ្ញុំ",
            "ស្រ",
            "លា",
            "ញ់",
            "ភា",
            "សា",
            "ខ្មែ",
            "រ",
        ]

    def test_each_language_names_the_unit_its_hearing_is_scored_in(self) -> None:
        assert [languages.scoring_unit(code) for code in ("eng_Latn", "spa_Latn", "rus_Cyrl")] == [
            languages.ScoredIn.WORDS
        ] * 3
        assert [languages.scoring_unit(code) for code in ("kor_Hang", "zho_Hans", "jpn_Jpan", "khm_Khmr")] == [
            languages.ScoredIn.CHARACTERS
        ] * 4


class TestVisibleCharacters:
    def test_visible_characters_count_what_a_reader_sees_in_any_language_without_spaces(self) -> None:
        assert languages.visible_characters("good morning.") == 12
        # Each Hangul syllable once, and a Khmer consonant with its stacked signs once.
        assert languages.visible_characters("이번 분기") == 4
        assert languages.visible_characters("ខ្ញុំ ស្រ") == 2


class TestLanguagePairs:
    def test_a_pairs_normal_length_is_its_reading_languages_length_over_its_spoken_languages(self) -> None:
        # Korean says in 49 visible characters what English says in 100, Chinese in 40.
        assert languages.normal_length_ratio("kor_Hang", "eng_Latn") == pytest.approx(2.04, abs=0.01)
        assert languages.normal_length_ratio("eng_Latn", "kor_Hang") == pytest.approx(0.49)
        assert languages.normal_length_ratio("zho_Hans", "eng_Latn") == pytest.approx(2.5)
        assert languages.normal_length_ratio("kor_Hang", "zho_Hans") == pytest.approx(0.82, abs=0.01)
        # Portuguese's length hasn't been measured.
        assert languages.normal_length_ratio("eng_Latn", "por_Latn") is None


class TestTellingABubblesLanguage:
    def test_a_stretch_is_in_the_spoken_language_with_the_most_runs_in_its_own_script(self) -> None:
        korean_english_spanish = frozenset({"kor_Hang", "eng_Latn", "spa_Latn"})
        # Two English loanwords are two runs of Latin letters, against four of Hangul.
        assert languages.language_of("이번 quarter의 budget은 작년보다", korean_english_spanish, None) == "kor_Hang"
        assert languages.language_of("我们用Zoom开会", frozenset({"zho_Hans", "eng_Latn"}), None) == "zho_Hans"
        assert languages.language_of("good morning everyone", frozenset({"kor_Hang", "eng_Latn"}), None) == "eng_Latn"

    def test_a_stretch_in_no_spoken_languages_own_script_is_in_another_language(self) -> None:
        # Korean and Chinese borrow Latin letters, but neither is written in them.
        assert languages.language_of("good morning everyone", frozenset({"kor_Hang", "zho_Hans"}), None) is None
        assert languages.language_of("안녕하세요 여러분", frozenset({"eng_Latn"}), None) is None

    def test_a_script_tie_is_settled_by_glotlid_reading_the_words_among_the_tied_languages_only(self) -> None:
        english_spanish = frozenset({"eng_Latn", "spa_Latn"})
        # Against what the voice last spoke: the words decide.
        assert languages.language_of("buenos días a todos", english_spanish, "eng_Latn") == "spa_Latn"
        assert languages.language_of("good morning everyone", english_spanish, "spa_Latn") == "eng_Latn"
        # Korean's Hangul is in no tie, so GlotLID's choice of any other language never counts.
        assert languages.language_of("hola cómo estás", frozenset({"eng_Latn", "spa_Latn", "kor_Hang"}), None) == (
            "spa_Latn"
        )
        # Chinese characters alone, which Japanese writes too: Chinese is GlotLID's cmn_Hani, not its own code.
        chinese_japanese = frozenset({"zho_Hans", "jpn_Jpan"})
        assert languages.language_of("我们明天开会", chinese_japanese, "jpn_Jpan") == "zho_Hans"
        assert languages.language_of("会議室", chinese_japanese, "zho_Hans") == "jpn_Jpan"

    def test_a_tie_glotlid_cant_settle_goes_to_the_language_its_voice_last_spoke(self) -> None:
        chinese_japanese = frozenset({"zho_Hans", "jpn_Jpan"})
        # "China", written alike in both.
        assert languages.language_of("中国", chinese_japanese, "jpn_Jpan") == "jpn_Jpan"
        assert languages.language_of("中国", chinese_japanese, "zho_Hans") == "zho_Hans"
        # A voice with no language yet takes the first the Phone offers.
        assert languages.language_of("中国", chinese_japanese, None) == "zho_Hans"
        # Nothing heard with a letter yet: one Spoken language alone is the one.
        assert languages.language_of("… 2024", frozenset({"eng_Latn"}), None) == "eng_Latn"
        assert languages.language_of("…", frozenset({"kor_Hang", "eng_Latn"}), "kor_Hang") == "kor_Hang"

    def test_a_word_is_in_the_spoken_languages_scripts_when_written_in_their_own_or_borrowed_ones(self) -> None:
        korean_chinese = frozenset({"kor_Hang", "zho_Hans"})
        assert languages.in_their_scripts("이번", korean_chinese)
        assert languages.in_their_scripts("开会。", korean_chinese)
        # Both borrow Latin letters, so "AI" said in Korean is kept, as is a number.
        assert languages.in_their_scripts("quarter의", korean_chinese)
        assert languages.in_their_scripts("2024", korean_chinese)
        assert not languages.in_their_scripts("Привет", korean_chinese)
        # Hangul admits no Chinese characters.
        assert not languages.in_their_scripts("会議", frozenset({"kor_Hang"}))
        assert languages.in_their_scripts("会議がありました", frozenset({"jpn_Jpan"}))
        assert not languages.in_their_scripts("안녕", frozenset({"eng_Latn"}))
