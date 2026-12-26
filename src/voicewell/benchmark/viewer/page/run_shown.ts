import { clock } from "./session_clock";
import type { ViewedClip, ViewedError, ViewedRun } from "./viewed_run";

export type Status = ViewedError["status"];
export const STATUSES: readonly Status[] = ["new", "still there", "fixed", "found"];

export function statusesOf(run: ViewedRun): readonly Status[] {
  return STATUSES.filter((status) => (status === "found") === (run.last_run === null));
}

export interface ShownError {
  readonly error: ViewedError;
  readonly where: string;
  readonly text: string;
}

type ErrorKind = ViewedError["error"];
export type Section = ErrorKind | "worst_estimated" | "clip_scores";

export interface Standing {
  readonly clip: ViewedClip;
  readonly error: ShownError | null;
  readonly moment: number | null;
  readonly reading: boolean;
  readonly unfolded: Section | null;
}

export const atClip = (clip: ViewedClip): Standing => ({
  clip,
  error: null,
  moment: null,
  reading: false,
  unfolded: null,
});
export const atError = (shown: ShownError): Standing => ({
  clip: shown.error.clip,
  error: shown,
  moment: shown.error.at,
  reading: shown.error.english_name !== null,
  unfolded: shown.error.error,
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
  return { error, where: `${error.clip.name} · ${clock(error.at)}`, text };
}

function shownText(shown: string): string {
  return shown === "" ? "nothing" : shown;
}

export function errorsByKind(
  run: ViewedRun,
  showing: ReadonlySet<Status>,
): readonly { readonly kind: ErrorKind; readonly newCount: number; readonly errors: readonly ShownError[] }[] {
  const shown = STATUSES.filter((status) => showing.has(status)).flatMap((status) =>
    run.errors.filter((error) => error.status === status).map(listed),
  );
  return [...new Set(shown.map(({ error }) => error.error))]
    .map((kind) => {
      const errors = shown.filter(({ error }) => error.error === kind);
      return { kind, newCount: errors.filter(({ error }) => error.status === "new").length, errors };
    })
    .sort((one, other) => other.newCount - one.newCount || other.errors.length - one.errors.length);
}

export function errorsIn(run: ViewedRun, clip: ViewedClip, showing: ReadonlySet<Status>): readonly ShownError[] {
  return run.errors.filter((error) => error.clip === clip && showing.has(error.status)).map(listed);
}

export function errorsAround({
  errors,
  opened,
  now,
}: {
  readonly errors: readonly ShownError[];
  readonly opened: ShownError | null;
  readonly now: number;
}): { readonly previous: ShownError | undefined; readonly next: ShownError | undefined } {
  const place = errors.findIndex(({ error }) => error === opened?.error);
  return place < 0
    ? {
        previous: errors.findLast(({ error }) => error.at < now),
        next: errors.find(({ error }) => error.at > now),
      }
    : { previous: errors[place - 1], next: errors[place + 1] };
}

export function lastAndThisRun(error: ViewedError, run: ViewedRun): readonly (readonly [string, string])[] {
  const read = (shown: string | null, none: string) => (shown === null ? none : shownText(shown));
  const { english_name } = error;
  const [last, now] =
    english_name === null
      ? ([
          ["The last run", read(error.last_run, "no such turn played")],
          ["This run", read(error.this_run, "no such turn played")],
        ] as const)
      : ([
          [`${english_name} in the last run`, error.last_run ?? "no Clause said like it"],
          [`${english_name} in this run`, error.this_run ?? "no Clause said like it"],
        ] as const);
  return run.last_run === null ? [now] : [last, now];
}

export interface ShownClause {
  readonly standing: Standing;
  readonly where: string;
  readonly text: string;
  readonly estimate: string;
}

const HUNDREDTHS = 100;

export function worstEstimated(
  run: ViewedRun,
): readonly { readonly condition: string; readonly clauses: readonly ShownClause[] }[] {
  return run.worst_estimated.map(({ condition, clauses }) => ({
    condition,
    clauses: clauses.map(({ clip, at, said, shown, estimate }) => ({
      standing: { clip, error: null, moment: at, reading: true, unfolded: "worst_estimated" },
      where: `${clip.name} · ${clock(at)}`,
      text: `${said} → ${shownText(shown)}`,
      estimate: String(Math.round(estimate * HUNDREDTHS) / HUNDREDTHS),
    })),
  }));
}
