"""The Config: every Hyperparameter, by section, the shipped one or one a Benchmark run is given. A Config is only ever
read whole and right: any problem stops the reading, each named, and no entry has a default."""

import dataclasses
import hashlib
import json
import math
import tomllib
import typing
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

__all__ = [
    "SHIPPED_CONFIG",
    "Config",
    "ConfigProblems",
    "TranslationSection",
    "WordsAndLines",
    "read_config",
    "shipped_config",
]

# The shipped Config, which the live app plays and a Benchmark run given none plays.
SHIPPED_CONFIG = Path(__file__).parents[1] / "config.toml"


def _between(least: float, most: float) -> dict[str, float]:
    """An entry's metadata: its value is from `least` to `most`, both included."""
    return {"least": least, "most": most}


def _at_least(least: float) -> dict[str, float]:
    """An entry's metadata: its value is `least` or more."""
    return {"least": least, "most": math.inf}


def _over(least: float) -> dict[str, float]:
    """An entry's metadata: its value is more than `least`."""
    return {"over": least}


def _one_of(*values: str) -> dict[str, tuple[str, ...]]:
    """An entry's metadata: its value is one of `values`."""
    return {"one_of": values}


def _only(value: object, because: str) -> dict[str, object]:
    """An entry's metadata: its one value for now, and why."""
    return {"only": value, "because": because}


# How the Config writes an entry that is switched off: shown, with its note, while its value stays in the code.
SWITCHED_OFF = "switched off"


def _switched_off(needs: str) -> Any:
    """An entry that must be written as switched off, as it can't be played until `needs` is done."""
    return field(metadata={"needs": needs})


_REMADE = "Stored model outputs remade on a GPU"
_REFIT = "a word scorer refit"


@dataclass(frozen=True)
class WhoSaidIt:
    """How Turns are grouped into Voices: `clustering_threshold` is the chance, from 0 to 1, at which a Turn joins the
    Voice likeliest the same person. The speaker scorer weighs `speaker_scorer_inputs`, by name, and is fitted as the
    rest say; the Merge is never on."""

    clustering_threshold: float = field(metadata=_between(0.0, 1.0))
    speaker_scorer_inputs: tuple[str, ...]
    same_and_different_weighed_equally: bool
    pulled_toward_zero: float = field(metadata=_at_least(0.0))
    merge: bool = field(metadata=_only(False, "there is no Merge until it is rebuilt"))


@dataclass(frozen=True)
class WordsAndLines:
    """How words are picked and cut into Saved lines, and how a Phone's levels are measured to tell its talk from its
    background noise."""

    line_pause_seconds: float = field(metadata=_over(0.0))
    longest_line_seconds: float = field(metadata=_over(0.0))
    words_remembered_seconds: float = field(metadata=_over(0.0))
    word_list_weight: float = field(metadata=_at_least(0.0))
    word_bonus: float
    kept_guesses: int = field(metadata=_at_least(1))
    beam: int = field(metadata=_at_least(1))
    runner_up_texts: int = field(metadata=_at_least(0))
    drowned_nudge: float
    background_share: float = field(metadata=_between(0.0, 1.0))
    background_seconds: float = field(metadata=_over(0.0))
    level_seconds: float = field(metadata=_over(0.0))
    turns_remembered_seconds: float = field(metadata=_over(0.0))
    two_at_once_chance: float = field(metadata=_between(0.0, 1.0))


@dataclass(frozen=True)
class TranslationSection:
    """When and how Bubbles are asked of Haiku: when a Bubble ends and is asked about, what Haiku is sent and how long
    its answers are waited for, how clauses saying the same are merged, and how sure a language among those sharing a
    script must be."""

    bubble_pause_seconds: float = field(metadata=_between(0.0, 60.0))
    longest_bubble_seconds: float = field(metadata=_between(0.0, 600.0))
    other_language_seconds: float = field(metadata=_between(0.0, 60.0))
    request_after_seconds: float = field(metadata=_between(0.0, 60.0))
    time_limit_seconds: float = field(metadata=_between(0.0, 600.0))
    guess_after_seconds: float = field(metadata=_between(0.0, 600.0))
    guess_time_limit_seconds: float = field(metadata=_between(0.0, 600.0))
    meeting_seconds: float = field(metadata=_between(0.0, 3600.0))
    model: str
    most_tokens: int = field(metadata=_between(1, 1_000_000))
    most_guess_tokens: int = field(metadata=_between(1, 1_000_000))
    # Only the thinking types asked for without a budget of thinking tokens, which no request sends.
    thinking: str = field(metadata=_one_of("disabled", "adaptive"))
    shown_heard: int = field(metadata=_between(0, 100))
    least_chance: float = field(metadata=_between(0.0, 1.0))
    repeat_least_letters: int = field(metadata=_between(0, 1000))
    repeat_likeness: float = field(metadata=_between(0.0, 1.0))
    shared_script_sureness: float = field(metadata=_between(0.0, 1.0))
    translating_instructions: str
    guessing_instructions: str
    guess_translating_instructions: str


@dataclass(frozen=True)
class HowARunPlays:
    """How fast a Benchmark run plays, never what it finds: by `players`, each a process of its own, each playing up to
    `clips_a_player_plays_at_once` Clips at once."""

    players: int = field(metadata=_between(1, 8))
    clips_a_player_plays_at_once: int = field(metadata=_between(1, 20))


# Switched off: Hyperparameters a replay on the Mac can't measure, shown so none is lost track of; each is the text
# SWITCHED_OFF, and any other value stops the reading, saying what is needed first.


@dataclass(frozen=True)
class NeedsStoredModelOutputsRemade:
    """What the GPU hears with, which a replay of Stored model outputs can't change, and what the replay refuses to
    change: each switched off."""

    window_seconds: str = _switched_off(_REMADE)
    times_heard: str = _switched_off(_REMADE)
    speech_model: str = _switched_off(_REMADE)
    speech_model_precision: str = _switched_off(_REMADE)
    diarizer: str = _switched_off(_REMADE)
    diarizer_mode: str = _switched_off(_REMADE)
    diarizer_precision: str = _switched_off(_REMADE)
    voiceprint_model: str = _switched_off(_REMADE)
    voiceprint_model_precision: str = _switched_off(_REMADE)
    voiceprint_bands: str = _switched_off(_REMADE)
    voiceprint_frame_ms: str = _switched_off(_REMADE)
    voiceprint_shift_ms: str = _switched_off(_REMADE)
    voiceprint_window: str = _switched_off(_REMADE)
    voiceprint_scale: str = _switched_off(_REMADE)
    guesses_kept_per_stretch: str = _switched_off(_REMADE)
    diarizer_talking_threshold: str = _switched_off(_REMADE)
    shortest_voiceprint_seconds: str = _switched_off(_REMADE)
    clock_match_check_seconds: str = _switched_off(_REMADE)
    clock_match_longest_check_seconds: str = _switched_off(_REMADE)
    clock_match_fewest_checks: str = _switched_off(_REMADE)
    clock_match_search_seconds: str = _switched_off(_REMADE)
    clock_match_speech_band_hertz: str = _switched_off(_REMADE)
    clock_match_peak_deviations: str = _switched_off(_REMADE)
    clock_match_peak_half_width: str = _switched_off(_REMADE)
    clock_match_getting_ready_window_seconds: str = _switched_off(_REMADE)
    clock_match_getting_ready_every_seconds: str = _switched_off(_REMADE)
    clock_match_placed_window_seconds: str = _switched_off(_REMADE)
    clock_match_placed_every_seconds: str = _switched_off(_REMADE)
    clock_match_drift_span_seconds: str = _switched_off(_REMADE)
    clock_match_off_the_line_seconds: str = _switched_off(_REMADE)
    clock_match_handover_seconds: str = _switched_off(_REMADE)
    kept_seconds_while_getting_ready: str = _switched_off(_REMADE)
    stand_in_phone_sends_every_seconds: str = _switched_off(_REMADE)


@dataclass(frozen=True)
class NeedsAWordScorerRefit:
    """The word scorer's windows, fitted with its Coefficients: each switched off."""

    nearest_turn_seconds: str = _switched_off(_REFIT)
    spot_seconds: str = _switched_off(_REFIT)
    other_row_seconds: str = _switched_off(_REFIT)
    covering_seconds: str = _switched_off(_REFIT)
    sureness_floor: str = _switched_off(_REFIT)
    no_top_guess_log_odds: str = _switched_off(_REFIT)
    most_coverage: str = _switched_off(_REFIT)


@dataclass(frozen=True)
class Config:
    """Every Hyperparameter, by the section it affects, and those switched off, by what they need first."""

    who_said_it: WhoSaidIt
    words_and_lines: WordsAndLines
    translation: TranslationSection
    how_a_run_plays: HowARunPlays
    needs_stored_model_outputs_remade: NeedsStoredModelOutputsRemade
    needs_a_word_scorer_refit: NeedsAWordScorerRefit

    @property
    def transcript_fingerprint(self) -> str:
        """Changes when, and only when, an entry that can change a session's Transcript, played with given Coefficients,
        does; never for one that only changes how Coefficients are fitted."""
        entries = dataclasses.asdict(self.words_and_lines) | {
            name: value for name, value in dataclasses.asdict(self.who_said_it).items() if name not in _FIT_ONLY
        }
        return hashlib.sha256(json.dumps(entries, sort_keys=True).encode()).hexdigest()


# Who said it's entries that only change how the speaker scorer's Coefficients are fitted, never what Turns are made.
_FIT_ONLY = frozenset({"same_and_different_weighed_equally", "pulled_toward_zero"})


class ConfigProblems(ValueError):
    """Why a Config can't be played: each of its `problems`, named, said in one line."""

    def __init__(self, problems: list[str]) -> None:
        self.problems = tuple(problems)
        super().__init__(self.said("The Config"))

    def said(self, config: str) -> str:
        """Its problems, in one line, as those of the Config called `config`, such as "The Config"."""
        return f"{config} can't be played: {'; '.join(self.problems)}."


def read_config(text: str) -> Config:
    """The Config `text` writes. Raises ConfigProblems for text that writes none, naming each unknown or missing entry,
    and each of the wrong type, out of its range or not one of its values."""
    try:
        read = tomllib.loads(text)
    except tomllib.TOMLDecodeError as unreadable:
        raise ConfigProblems([f"its text can't be read ({unreadable})"]) from unreadable
    problems: list[str] = []
    config = _read(Config, read, "", problems)
    if problems:
        raise ConfigProblems(problems)
    assert isinstance(config, Config)
    return config


def shipped_config() -> Config:
    """The shipped Config, which the live app plays. Raises ConfigProblems as `read_config` does."""
    return read_config(SHIPPED_CONFIG.read_text())


def _read(kind: type[Any], table: dict[str, Any], at: str, problems: list[str]) -> Any:
    """`kind`, a section or the whole Config, from the TOML `table` found at `at`; None after adding each of its
    problems to `problems`."""
    hints = typing.get_type_hints(kind)
    fields = {each.name: each for each in dataclasses.fields(kind)}
    unknown = "a section" if not at else "an entry"
    for name in sorted(table.keys() - fields.keys()):
        problems.append(f"{at}{name} isn't {unknown} a Config holds")
    before = len(problems)
    values: dict[str, Any] = {}
    for name, each in fields.items():
        where = f"{at}{name}"
        if name not in table:
            problems.append(f"{where} is missing")
            continue
        value, hint = table[name], hints[name]
        if isinstance(hint, type) and dataclasses.is_dataclass(hint):
            if isinstance(value, dict):
                values[name] = _read(hint, value, f"{where}.", problems)
            else:
                problems.append(f"{where} should be a section")
        elif (problem := _wrong(hint, value, each.metadata)) is not None:
            problems.append(f"{where} {problem}")
        else:
            values[name] = float(value) if hint is float else tuple(value) if hint == tuple[str, ...] else value
    return None if len(problems) > before else kind(**values)


def _wrong(hint: type[Any], value: object, metadata: typing.Mapping[str, Any]) -> str | None:
    """What is wrong with `value` as an entry of type `hint` and range `metadata`, as said after its name; None for
    nothing."""
    # TOML writes a whole number without a point, which is a number all the same; a yes or no is never one.
    numeric = isinstance(value, int | float) and not isinstance(value, bool)
    if "needs" in metadata and value != SWITCHED_OFF:
        return (
            f"is switched off: it needs {metadata['needs']}, so its value stays in the code until then; write it as "
            f"{SWITCHED_OFF!r}"
        )
    if hint is float and not numeric:
        return f"should be a number, not {value!r}"
    if hint is int and (not isinstance(value, int) or isinstance(value, bool)):
        return f"should be a whole number, not {value!r}"
    if hint in (str, bool) and not isinstance(value, hint):
        return f"should be {'text' if hint is str else 'true or false'}, not {value!r}"
    if hint == tuple[str, ...] and not (isinstance(value, list) and all(isinstance(each, str) for each in value)):
        return f"should be a list of text, not {value!r}"
    if "only" in metadata and value != metadata["only"]:
        return f"can only be {str(metadata['only']).lower()} for now: {metadata['because']}"
    if "one_of" in metadata and value not in metadata["one_of"]:
        return f"should be one of {', '.join(map(repr, metadata['one_of']))}, not {value!r}"
    if "over" in metadata and not typing.cast(float, value) > metadata["over"]:
        return f"should be over {metadata['over']:g}, not {value!r}"
    if "least" in metadata and not metadata["least"] <= typing.cast(float, value) <= metadata["most"]:
        if metadata["most"] == math.inf:
            return f"should be at least {metadata['least']:g}, not {value!r}"
        return f"should be from {metadata['least']:g} to {metadata['most']:g}, not {value!r}"
    return None
