import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime

from voicewell.benchmark.parts.metric import Figure, Scores
from voicewell.benchmark.parts.part import Identity, TranslationDirection
from voicewell.benchmark.run.played import PlayedOn


@dataclass(frozen=True)
class KeptClip:
    name: str
    scores: Scores


@dataclass(frozen=True)
class KeptCondition:
    name: str
    scores: Scores
    clips: tuple[KeptClip, ...]


@dataclass(frozen=True)
class RunResults:
    identity: Identity
    config_name: str | None
    is_shipped_config: bool
    started_at: datetime
    took_seconds: float
    code: PlayedOn
    conditions: tuple[KeptCondition, ...]

    @staticmethod
    def read(text: str) -> "RunResults":
        kept = json.loads(text)
        direction = kept.get("direction")
        return RunResults(
            Identity(None if direction is None else TranslationDirection.written_as(direction)),
            kept["config"]["name"],
            kept["config"]["shipped"],
            datetime.fromisoformat(kept["started_at"]),
            kept["took_seconds"],
            PlayedOn(kept["commit"], kept["unsaved_changes"]),
            tuple(
                KeptCondition(
                    condition["condition"],
                    _read(condition),
                    tuple(KeptClip(clip["name"], _read(clip)) for clip in condition["clips"]),
                )
                for condition in kept["conditions"]
            ),
        )

    def written(self, besides: Mapping[str, object]) -> str:
        direction = self.identity.direction
        kept = {
            "part": self.identity.part,
            **({} if direction is None else {"direction": str(direction)}),
            "config": {"name": self.config_name, "shipped": self.is_shipped_config},
            "started_at": self.started_at.isoformat(),
            "took_seconds": self.took_seconds,
            "commit": self.code.commit,
            "unsaved_changes": self.code.unsaved_changes,
            "conditions": [
                {
                    "condition": condition.name,
                    "clips": [{"name": clip.name, **_written(clip.scores)} for clip in condition.clips],
                    **_written(condition.scores),
                }
                for condition in self.conditions
            ],
            **besides,
        }
        return json.dumps(kept, indent=1) + "\n"

    @property
    def config_said(self) -> str:
        if self.config_name is None:
            return "Played the shipped Config."
        same = "the same as" if self.is_shipped_config else "not"
        return f"Played the Config {self.config_name}, {same} the shipped one."

    def of_condition(self, name: str) -> Scores:
        return next((condition.scores for condition in self.conditions if condition.name == name), {})

    def of_clip(self, condition: str, *, name: str) -> Scores:
        clips = (clip for each in self.conditions if each.name == condition for clip in each.clips)
        return next((clip.scores for clip in clips if clip.name == name), {})


def _written(scores: Scores) -> dict[str, object]:
    return {
        metric: scores[metric, None]
        if (metric, None) in scores
        else {figure: value for (of, figure), value in scores.items() if of == metric}
        for metric, _ in scores
    }


def _read(kept: Mapping[str, object]) -> Scores:
    scores: dict[tuple[str, str | None], Figure] = {}
    for metric, held in kept.items():
        for figure, value in held.items() if isinstance(held, dict) else ((None, held),):
            if value is None or isinstance(value, int | float):
                scores[metric, figure] = value
    return scores
