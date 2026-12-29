import { isShownFromTheRight, lettersOf, type WordShown, wordsIn } from "./words";

export interface ChangesShown {
  readonly stages: readonly (readonly WordShown[])[];
  readonly typed: readonly WordShown[];
}

interface Run {
  readonly was: readonly WordShown[];
  readonly now: readonly WordShown[];
  readonly kept: readonly WordShown[];
}

interface Pair {
  readonly at: number;
  readonly to: number;
}

interface BeforeAndAfter {
  readonly shown: readonly WordShown[];
  readonly said: readonly WordShown[];
}

export function changesShown(
  shown: readonly WordShown[],
  { says, turnsOver }: { readonly says: string; readonly turnsOver: boolean },
): ChangesShown {
  const free = Math.max(0, ...shown.map(({ id }) => id + 1));
  const said = wordsIn(says).map((word, at) => ({ ...word, id: free + at }));
  if (turnsOver) {
    const run = turnedOver({ shown, said });
    return { stages: isShownFromTheRight(says) ? [[...run.now, ...run.kept]] : stagesOf([run]), typed: [] };
  }
  const runs = runsOf({ shown, said });
  const { was, now } = runs.at(-1) ?? { was: [], now: [] };
  const ending = { was, now: now.slice(0, was.length), kept: [] };
  return { stages: stagesOf([...runs.slice(0, -1), ending]), typed: now.slice(was.length) };
}

const alike = (one: WordShown, other: WordShown) =>
  one.says === other.says || (lettersOf(one.says) !== "" && lettersOf(one.says) === lettersOf(other.says));

function turnedOver({ shown, said }: BeforeAndAfter): Run {
  const differs = shown.toReversed().findIndex((one, n) => {
    const other = said.at(-1 - n);
    return other === undefined || !alike(one, other);
  });
  const stay = differs === -1 ? shown.length : differs;
  const [was, now] = [shown.slice(0, shown.length - stay), said.slice(0, said.length - stay)];
  const kept = said.slice(now.length).map((word, n) => ({ ...word, id: shown[was.length + n]?.id ?? word.id }));
  return { was, now, kept };
}

function longestInCommon({ shown, said }: BeforeAndAfter): readonly (readonly number[])[] {
  let below: readonly number[] = [];
  const longest = shown.toReversed().map((one) => {
    const row: number[] = [];
    for (const [to, other] of [...said.entries()].toReversed()) {
      row[to] = alike(one, other) ? 1 + (below[to + 1] ?? 0) : Math.max(below[to] ?? 0, row[to + 1] ?? 0);
    }
    below = row;
    return row;
  });
  return longest.toReversed();
}

function pairsIn({ shown, said }: BeforeAndAfter): readonly Pair[] {
  const longest = longestInCommon({ shown, said });
  let next = 0;
  return shown.flatMap((one, at) => {
    const row = longest[at] ?? [];
    const to = said.findIndex((other, n) => n >= next && row[n] === row[next] && alike(one, other));
    if (to === -1) {
      return [];
    }
    next = to + 1;
    return [{ at, to }];
  });
}

function runsOf({ shown, said }: BeforeAndAfter): readonly Run[] {
  const ends = [...pairsIn({ shown, said }), { at: shown.length, to: said.length }];
  return ends.map(({ at, to }, n) => {
    const before = ends[n - 1];
    const starts = before === undefined ? { at: 0, to: 0 } : { at: before.at + 1, to: before.to + 1 };
    const [stays, now] = [shown[at], said[to]];
    return {
      was: shown.slice(starts.at, at),
      now: said.slice(starts.to, to),
      kept: stays === undefined || now === undefined ? [] : [{ ...now, id: stays.id }],
    };
  });
}

const stagesIn = ({ was, now }: Run) => (was.length === 0 ? 1 : now.length);

const stagesOf = (runs: readonly Run[]) =>
  Array.from({ length: Math.max(1, ...runs.map(stagesIn)) }, (_, before) =>
    runs.flatMap((run) => [...partway(run, before + 1), ...run.kept]),
  );

function partway(run: Run, stage: number): readonly WordShown[] {
  const share = stage / stagesIn(run);
  return share >= 1 || run.now.length === 0
    ? run.now
    : [...run.now.slice(0, stage), ...run.was.slice(Math.ceil(share * run.was.length))];
}
