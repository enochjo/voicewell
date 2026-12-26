import json
from dataclasses import dataclass
from datetime import datetime

from voicewell.benchmark.parts.metric import KeptClip, KeptCondition, Scores, scores_of
from voicewell.benchmark.parts.part import Identity
from voicewell.benchmark.run.played import PlayedOn


@dataclass(frozen=True)
class RunResults:
    part: str
    direction: str | None
    config_name: str | None
    is_shipped_config: bool
    started_at: datetime
    took_seconds: float
    code: PlayedOn
    conditions: tuple[KeptCondition, ...]

    @staticmethod
    def read(text: str) -> "RunResults":
        kept = json.loads(text)
        return RunResults(
            kept["part"],
            kept.get("direction"),
            kept["config"]["name"],
            kept["config"]["shipped"],
            datetime.fromisoformat(kept["started_at"]),
            kept["took_seconds"],
            PlayedOn(kept["commit"], kept["unsaved_changes"]),
            tuple(
                KeptCondition(
                    condition["condition"],
                    scores_of(condition),
                    tuple(KeptClip(clip["name"], scores_of(clip)) for clip in condition["clips"]),
                )
                for condition in kept["conditions"]
            ),
        )

    @property
    def config_said(self) -> str:
        if self.config_name is None:
            return "Played the shipped Config."
        same = "the same as" if self.is_shipped_config else "not"
        return f"Played the Config {self.config_name}, {same} the shipped one."

    def are_of(self, identity: Identity) -> bool:
        direction = None if identity.direction is None else str(identity.direction)
        return (self.part, self.direction) == (identity.part, direction)

    def of_condition(self, name: str) -> Scores:
        return next((condition.scores for condition in self.conditions if condition.name == name), {})

    def of_clip(self, condition: str, *, name: str) -> Scores:
        clips = (clip for each in self.conditions if each.name == condition for clip in each.clips)
        return next((clip.scores for clip in clips if clip.name == name), {})
