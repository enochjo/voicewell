from dataclasses import dataclass

from voicewell.benchmark.viewer.kept import ViewerFile

_WORST_LISTED = 10


@dataclass(frozen=True)
class EstimatedClause:
    place: str
    at: float
    said: str
    shown: str
    estimate: float


@dataclass(frozen=True)
class WorstEstimated:
    condition: str
    clauses: tuple[EstimatedClause, ...]


def worst_estimated(run: ViewerFile) -> tuple[WorstEstimated, ...]:
    by_condition: dict[str, list[EstimatedClause]] = {}
    for clip in run.clips:
        listed = by_condition.setdefault(clip.condition, [])
        for clause in clip.clauses:
            forms = [
                (estimate, shown)
                for estimate, shown in ((clause.first_estimate, clause.first), (clause.final_estimate, clause.final))
                if estimate is not None
            ]
            if forms:
                estimate, shown = max(forms, key=lambda form: form[0])
                listed.append(EstimatedClause(clip.name, clause.shown_at, clause.said, shown, estimate))
    return tuple(
        WorstEstimated(condition, tuple(sorted(clauses, key=lambda clause: -clause.estimate)[:_WORST_LISTED]))
        for condition, clauses in by_condition.items()
    )
