from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace

from voicewell.session.hearing.talk import Talk
from voicewell.session.ids import PhraseId
from voicewell.session.listener import Streaming, Word

_PAUSE_SECONDS = 0.3
_LONGEST_SECONDS = 7.0
_MAY_END_FROM_SECONDS = 3.5
_WIDER_THAN = 0.8
_CARRIES_ON_WITHIN_SECONDS = 1.5
_SURE_ONCE_FOLLOWED_BY_SECONDS = 0.4
_AROUND_A_PHRASE_SECONDS = 0.2
_TALK_WITHOUT_WORDS_SECONDS = 0.5
_SHORTEST_SECONDS = 0.15
_TELLS_A_VOICE_SECONDS = 0.1


@dataclass(frozen=True)
class Said:
    letters: str
    first: int
    last: int
    speaker: int


@dataclass(frozen=True)
class CarriesOn:
    after: PhraseId
    pause: float


@dataclass(frozen=True)
class Phrase:
    id: PhraseId
    speaker: int
    said: Sequence[Said]
    carries_on: CarriesOn | None
    frames: range

    @property
    def words(self) -> str:
        return "".join(each.letters for each in self.said).strip()


@dataclass(frozen=True)
class Latest:
    phrase: PhraseId
    last: int


@dataclass(frozen=True)
class News:
    open: Sequence[Phrase]
    ended: Sequence[Phrase]
    gone: Sequence[PhraseId]


class PhrasesInARecording:
    def __init__(
        self, streaming: Streaming, talk: Talk, *, quietest: Callable[[range], int], new: Callable[[], PhraseId]
    ) -> None:
        self._streaming = streaming
        self._talk = talk
        self._quietest = quietest
        self._new = new
        self._said: Sequence[Said] = ()
        self._ended: Said | None = None
        self._open: Sequence[Phrase] = ()
        self._latest: dict[int, Latest] = {}
        self._heard_to: dict[int, int] = {}
        self.sure_to = 0

    @property
    def past(self) -> int:
        return min([self.sure_to, *(each.first for each in self._said)])

    @property
    def is_open(self) -> bool:
        return bool(self._said)

    def latest(self, speaker: int) -> Latest | None:
        mine = [self._as_latest(phrase.id, phrase.said[-1]) for phrase in self._open if phrase.speaker == speaker]
        return mine[-1] if mine else self._latest.get(speaker)

    def _as_latest(self, phrase: PhraseId, said: Said) -> Latest:
        return Latest(phrase, self._talk.talks_on_until(said.speaker, range(said.last, self._talk.end), surely=False))

    def goes_on_from(self, speaker: int, latest: Latest) -> None:
        if speaker not in {each.speaker for each in self._said}:
            self._latest[speaker] = latest

    def hears(self, words: Sequence[Word], *, heard_to: int, rests: bool) -> News:
        sure = [each for each in self._said if each.last <= self.sure_to]
        said = self._with_talk_without_words([*sure, *self._whose(words, after=sure)], heard_to=heard_to)
        likely_sure_to = max(self.sure_to, heard_to - self._streaming.frames(_SURE_ONCE_FOLLOWED_BY_SECONDS))
        self.sure_to = heard_to if rests else self._between_words(said, likely_sure_to)
        self._said = [part for each in said for part in self._parted_where_sure(each)]
        return self._news(all_ended=rests)

    def nobody_talks_until(self, frame: int) -> News:
        self.sure_to = frame
        return self._news(all_ended=True)

    def stops(self) -> News:
        self._said = [each for each in self._said if each.last <= self.sure_to]
        news = self._news(all_ended=True)
        return replace(
            news,
            ended=[
                replace(each, frames=range(each.frames.start, min(each.frames.stop, self.sure_to)))
                for each in news.ended
            ],
        )

    def _whose(self, words: Sequence[Word], *, after: Sequence[Said]) -> Sequence[Said]:
        said = list[Said]()
        before = after[-1].speaker if after else None
        for word in (part for whole in words for part in self._one_voice_each(whole)):
            first, last = self._streaming.frames(word.starts[0]), self._streaming.frames(word.end)
            if first + last < 2 * self.sure_to:
                continue
            speaker = before if first >= self._talk.end else self._talk.who(range(first, last), before=before)
            if speaker is not None:
                if said and first < said[-1].last:
                    first = max(said[-1].first + 1, (first + said[-1].last) // 2)
                    said[-1] = replace(said[-1], last=first)
                elif after:
                    first = max(first, after[-1].last)
                said.append(Said(word.letters, first, max(last, first + 1), speaker))
                before = speaker
        return said

    def _one_voice_each(self, word: Word) -> Sequence[Word]:
        first, last = self._streaming.frames(word.starts[0]), self._streaming.frames(word.end)
        begins, ends = (
            self._talk.who(range(since, since + self._streaming.frames(_TELLS_A_VOICE_SECONDS)), before=None)
            for since in (first, last - self._streaming.frames(_TELLS_A_VOICE_SECONDS))
        )
        if (
            last - first < 2 * self._streaming.frames(_TELLS_A_VOICE_SECONDS)
            or begins is None
            or ends in {begins, None}
        ):
            return [word]
        parted_at = self._streaming.seconds(self._talk.gives_way(begins, range(first, last), to=ends))
        return [part for part in (word.until(parted_at), word.since(parted_at)) if part.letters.strip()]

    def _with_talk_without_words(self, said: Sequence[Said], *, heard_to: int) -> Sequence[Said]:
        least = self._streaming.frames(_TALK_WITHOUT_WORDS_SECONDS)
        edges = [self.sure_to, *(edge for each in said if each.last > self.sure_to for edge in (each.first, each.last))]
        without = list[Said]()
        for since, to in zip(edges[::2], [*edges[1::2], min(heard_to, self._talk.end)], strict=True):
            on = self._talk.is_on(range(since, to))
            if int(on.sum()) >= least:
                frames = on.nonzero()[:, 0]
                first, last = since + int(frames[0]), since + int(frames[-1]) + 1
                speaker = self._talk.who(range(first, last), before=None)
                if speaker is not None:
                    without.append(Said("", first, last, speaker))
        return sorted([*said, *without], key=lambda each: each.first)

    def _between_words(self, said: Sequence[Said], frame: int) -> int:
        oldest = frame - self._streaming.frames(_LONGEST_SECONDS)
        astride = [each.first for each in said if each.letters and oldest < each.first < frame < each.last]
        return min([frame, *astride])

    def _parted_where_sure(self, said: Said) -> Sequence[Said]:
        if said.letters or not said.first < self.sure_to < said.last:
            return [said]
        return [replace(said, last=self.sure_to), replace(said, first=self.sure_to)]

    def _news(self, *, all_ended: bool) -> News:
        runs = self._runs(self._said)
        phrases, were_open, latest = list[Phrase](), list(self._open), dict(self._latest)
        before, heard_to = self._ended, dict(self._heard_to)
        for place, run in enumerate(runs):
            after = runs[place + 1][0] if place + 1 < len(runs) else None
            was = next((each for each in were_open if _is_still(each, run)), None)
            if was is not None:
                were_open.remove(was)
            phrase = Phrase(
                self._new() if was is None else was.id,
                run[0].speaker,
                run,
                self._carried_on(run, latest.get(run[0].speaker), before=before),
                range(self._starts(run[0], before=before), self._ends(run[-1], after=after)),
            )
            phrase = self._with_what_was_said_at_once(phrase, heard_to=heard_to, goes_on=runs[place + 1 :])
            heard_to[phrase.speaker] = phrase.frames.stop
            phrases.append(phrase)
            latest[phrase.speaker], before = self._as_latest(phrase.id, run[-1]), run[-1]
        ended = [phrase for phrase in phrases[:-1] if phrase.said[-1].last <= self.sure_to]
        if all_ended:
            ended = phrases
        for phrase in ended:
            self._latest[phrase.speaker] = self._as_latest(phrase.id, phrase.said[-1])
            self._ended = phrase.said[-1]
            self._heard_to[phrase.speaker] = phrase.frames.stop
        self._open = phrases[len(ended) :]
        self._said = [each for phrase in self._open for each in phrase.said]
        return News(self._open, ended, [each.id for each in were_open])

    def _with_what_was_said_at_once(
        self, phrase: Phrase, *, heard_to: Mapping[int, int], goes_on: Sequence[Sequence[Said]]
    ) -> Phrase:
        at_least = heard_to.get(phrase.speaker, 0)
        at_most = next((run[0].first for run in goes_on if run[0].speaker == phrase.speaker), self._talk.end)
        since = self._talk.talks_since(phrase.speaker, range(at_least, phrase.frames.start), surely=True)
        to = self._talk.talks_on_until(phrase.speaker, range(phrase.frames.stop, at_most), surely=True)
        return replace(phrase, frames=range(min(phrase.frames.start, since), max(phrase.frames.stop, to)))

    def _runs(self, said: Sequence[Said]) -> Sequence[Sequence[Said]]:
        runs = self._of_one_speaker(self._with_scraps_joined(said))
        return [part for run in runs if self._is_long_enough(run) for part in self._cut(run)]

    def _with_scraps_joined(self, said: Sequence[Said]) -> Sequence[Said]:
        joined = list[Said]()
        runs = self._of_one_speaker(said)
        for place, run in enumerate(runs):
            ends = runs[place + 1][0].first if place + 1 < len(runs) else None
            is_scrap = (
                joined and ends is not None and ends - joined[-1].last < self._streaming.frames(_SHORTEST_SECONDS)
            )
            joined += [replace(each, speaker=joined[-1].speaker) for each in run] if is_scrap else run
        return joined

    def _of_one_speaker(self, said: Sequence[Said]) -> Sequence[Sequence[Said]]:
        runs = list[list[Said]]()
        for each in said:
            if runs and runs[-1][-1].speaker == each.speaker and not self._pauses(runs[-1][-1], each):
                runs[-1].append(each)
            else:
                runs.append([each])
        return runs

    def _is_long_enough(self, run: Sequence[Said]) -> bool:
        around = self._streaming.frames(_AROUND_A_PHRASE_SECONDS)
        talked = self._talk.is_on(range(run[0].first - around, run[-1].last + around))
        return self._streaming.seconds(int(talked.sum())) >= _SHORTEST_SECONDS

    def _pauses(self, one: Said, other: Said) -> bool:
        return self._talk.longest_rest(one.speaker, range(one.last, other.first)) >= _PAUSE_SECONDS

    def _cut(self, run: Sequence[Said]) -> Sequence[Sequence[Said]]:
        parts = list[Sequence[Said]]()
        while (at := self._where_to_cut(run)) is not None:
            parts.append(run[:at])
            run = run[at:]
        return [*parts, run]

    def _where_to_cut(self, run: Sequence[Said]) -> int | None:
        between_words = [place for place in range(1, len(run)) if run[place].letters[:1] in {" ", ""}]
        gaps = {place: run[place].first - run[place - 1].last for place in between_words or range(1, len(run))}
        ages = {place: run[place - 1].last - run[0].first for place in gaps}
        may_end_from, longest = self._streaming.frames(_MAY_END_FROM_SECONDS), self._streaming.frames(_LONGEST_SECONDS)
        in_time = [place for place, age in ages.items() if age <= longest]
        for place in in_time:
            before = [gaps[other] for other in in_time if other < place]
            is_wide = bool(before) and sum(gap <= gaps[place] for gap in before) >= _WIDER_THAN * len(before)
            if ages[place] >= may_end_from and is_wide:
                return place
        if run[-1].last - run[0].first <= longest or not gaps:
            return None
        return max(
            [place for place in in_time if ages[place] >= may_end_from] or in_time[-1:] or [min(gaps)],
            key=gaps.__getitem__,
        )

    def _carried_on(self, run: Sequence[Said], latest: Latest | None, *, before: Said | None) -> CarriesOn | None:
        if latest is None:
            return None
        speaker, first = run[0].speaker, run[0].first
        rest = self._talk.longest_rest(speaker, range(latest.last, first)) if first > latest.last else 0.0
        is_answered = before is not None and before.speaker != speaker and before.last > latest.last
        if is_answered or rest > _CARRIES_ON_WITHIN_SECONDS:
            return None
        return CarriesOn(latest.phrase, rest if rest >= _PAUSE_SECONDS else 0.0)

    def _starts(self, said: Said, *, before: Said | None) -> int:
        if before is None:
            talks_since = self._talk.talks_since(said.speaker, range(said.first), surely=False)
            return max(0, talks_since - self._streaming.frames(_AROUND_A_PHRASE_SECONDS))
        return self._between(before, then=said).stop

    def _ends(self, said: Said, *, after: Said | None) -> int:
        if after is None:
            talks_until = self._talk.talks_on_until(said.speaker, range(said.last, self._talk.end), surely=False)
            return talks_until + self._streaming.frames(_AROUND_A_PHRASE_SECONDS)
        return self._between(said, then=after).start

    def _between(self, one: Said, *, then: Said) -> range:
        gap = range(one.last, then.first)
        ends = self._talk.talks_on_until(one.speaker, gap, surely=False)
        starts = self._talk.talks_since(then.speaker, gap, surely=False)
        if ends < starts:
            around = min(self._streaming.frames(_AROUND_A_PHRASE_SECONDS), (starts - ends) // 2)
            return range(ends + around, starts - around)
        if one.speaker == then.speaker:
            cut = self._quietest(gap)
        else:
            cut = self._talk.gives_way(one.speaker, gap, to=then.speaker)
        return range(cut, cut)


def _is_still(phrase: Phrase, run: Sequence[Said]) -> bool:
    return (
        phrase.speaker == run[0].speaker and phrase.said[0].first < run[-1].last and run[0].first < phrase.said[-1].last
    )
