import { clock, sessionAt } from "./session_clock";
import type { ViewedClip, ViewedError, ViewedRun } from "./viewed_run";
import { errorKinds } from "./viewer_file";

export type Status = ViewedError["status"];
export const STATUSES: readonly Status[] = ["new", "still there", "fixed", "found"];

export interface ShownError {
  readonly error: ViewedError;
  readonly kind: string;
  readonly at: number;
  readonly where: string;
  readonly text: string;
}

export const FIRST_VIEW = "First view";
export const WORST_ESTIMATED = "Worst-estimated Clauses";

export interface Standing {
  readonly clip: ViewedClip;
  readonly error: ShownError | null;
  readonly moment: number | null;
  readonly reading: boolean;
  readonly unfolded: string | null;
}

export const atClip = (clip: ViewedClip): Standing => ({
  clip,
  error: null,
  moment: null,
  reading: false,
  unfolded: FIRST_VIEW,
});
export const atError = (error: ShownError): Standing => ({
  clip: error.error.clip,
  error,
  moment: error.at,
  reading: error.error.target !== null,
  unfolded: error.kind,
});

export function clipsByCondition(
  run: ViewedRun,
): readonly { readonly condition: string; readonly clips: readonly ViewedClip[] }[] {
  return [...new Set(run.clips.map(({ condition }) => condition))].map((condition) => ({
    condition,
    clips: run.clips.filter((clip) => clip.condition === condition),
  }));
}

function listed(error: ViewedError): ShownError {
  const text = `${error.said} → ${shownText((error.status === "fixed" ? error.last_run : error.this_run) ?? "")}`;
  const at = sessionAt(error.clip.phones[0], error.target === null ? error.from_s : error.to_s);
  return { error, kind: errorKinds[error.error].name, at, where: `${error.clip.name} · ${clock(at)}`, text };
}

function shownText(shown: string): string {
  return shown === "" ? "nothing" : shown;
}

const asListed = (one: ShownError, other: ShownError) =>
  STATUSES.indexOf(one.error.status) - STATUSES.indexOf(other.error.status) || one.at - other.at;

export function errorsByKind(
  run: ViewedRun,
  showing: ReadonlySet<Status>,
): readonly { readonly kind: string; readonly newCount: number; readonly errors: readonly ShownError[] }[] {
  const shown = run.errors.filter(({ status }) => showing.has(status)).map(listed);
  return [...new Set(shown.map(({ kind }) => kind))]
    .map((kind) => {
      const errors = shown.filter((each) => each.kind === kind).sort(asListed);
      return { kind, newCount: errors.filter(({ error }) => error.status === "new").length, errors };
    })
    .sort((one, other) => other.newCount - one.newCount || other.errors.length - one.errors.length);
}

export function errorsIn(run: ViewedRun, clip: ViewedClip, showing: ReadonlySet<Status>): readonly ShownError[] {
  return run.errors.filter((error) => error.clip === clip && showing.has(error.status)).map(listed);
}

export function hop(
  errors: readonly ShownError[],
  opened: ShownError | null,
  now: number,
  by: 1 | -1,
): ShownError | undefined {
  const place = errors.findIndex(({ error }) => error === opened?.error);
  if (place >= 0) {
    return errors[place + by];
  }
  return by === 1 ? errors.find(({ at }) => at > now) : errors.findLast(({ at }) => at < now);
}

export function lastAndThisRun(error: ViewedError, run: ViewedRun): readonly (readonly [string, string])[] {
  const read = (shown: string | null, none: string) => (shown === null ? none : shownText(shown));
  const target = run.languages.find(({ code }) => code === error.target)?.name;
  const [last, now] =
    target === undefined
      ? ([
          ["The last run", read(error.last_run, "no such turn played")],
          ["This run", read(error.this_run, "no such turn played")],
        ] as const)
      : ([
          [`${target} in the last run`, error.last_run ?? "no Clause said like it"],
          [`${target} in this run`, error.this_run ?? "no Clause said like it"],
        ] as const);
  return run.last_run === null ? [now] : [last, now];
}

export function conditionAt(run: ViewedRun, clip: ViewedClip): Standing {
  const [error] = run.errors
    .filter((each) => each.clip.condition === clip.condition)
    .map(listed)
    .sort(asListed);
  return error === undefined ? atClip(clip) : atError(error);
}

export interface ShownClause {
  readonly standing: Standing;
  readonly where: string;
  readonly text: string;
  readonly estimate: string;
}

export function worstEstimated(
  run: ViewedRun,
): readonly { readonly condition: string; readonly clauses: readonly ShownClause[] }[] {
  return run.worst_estimated.map(({ condition, clauses }) => ({
    condition,
    clauses: clauses.map(({ clip, at, said, shown, estimate }) => ({
      standing: { clip, error: null, moment: at, reading: true, unfolded: WORST_ESTIMATED },
      where: `${clip.name} · ${clock(at)}`,
      text: `${said} → ${shownText(shown)}`,
      estimate: String(Math.round(estimate * 100) / 100),
    })),
  }));
}
