"""The languages table, asked its questions with real sample text in each language, as every part of Voicewell asks
them: the one place where languages differ, so the one seam all of them vary across."""

from voicewell import languages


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


class TestVisibleCharacters:
    def test_visible_characters_count_what_a_reader_sees_in_any_language_without_spaces(self) -> None:
        assert languages.visible_characters("good morning.") == 12
        # Each Hangul syllable once, and a Khmer consonant with its stacked signs once.
        assert languages.visible_characters("이번 분기") == 4
        assert languages.visible_characters("ខ្ញុំ ស្រ") == 2


class TestTellingABubblesLanguage:
    def test_a_stretch_is_in_the_source_language_with_the_most_runs_in_its_own_script(self) -> None:
        korean_english_spanish = frozenset({"kor_Hang", "eng_Latn", "spa_Latn"})
        # Two English loanwords are two runs of Latin letters, against four of Hangul.
        assert languages.language_of("이번 quarter의 budget은 작년보다", korean_english_spanish, None) == "kor_Hang"
        assert languages.language_of("我们用Zoom开会", frozenset({"zho_Hans", "eng_Latn"}), None) == "zho_Hans"
        assert languages.language_of("good morning everyone", frozenset({"kor_Hang", "eng_Latn"}), None) == "eng_Latn"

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


class TestWordLists:
    def test_english_decodes_with_its_own_word_list_and_a_language_marked_with_none_with_none(self) -> None:
        # English's own list, LibriSpeech's pruned 3-gram list, named so no other language can decode with it unasked.
        assert languages.word_list("eng_Latn") == "librispeech-3-gram"
        for code in ("kor_Hang", "spa_Latn", "zho_Hans", "khm_Khmr"):
            assert languages.word_list(code) is None
