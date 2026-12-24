// What the Viewer shows of a whole run, with no drawing in it: its Errors as listed, stepped through and opened, its
// worst-estimated Clauses, and where in the run the Viewer stands.
import { clock, sessionAt } from "./session_clock";
import { type ErrorFound, errorKinds, type ViewerClip, type ViewerPhone, type ViewerRun } from "./viewer_file";

// Whether an Error is of this run alone, of both it and the last run, or of the last run alone; or found with no
// last run; in the order listed.
export type Status = ErrorFound["status"];
export const STATUSES: readonly Status[] = ["new", "still there", "fixed", "found"];

// An Error as listed: its kind, by name; when, at the moment of the Clip it is in; where and when, said; and what was said beside what the
// phone showed, in this run or, for an Error fixed, in the last run.
export interface ShownError {
  readonly error: ErrorFound;
  readonly kind: string;
  readonly at: number;
  readonly where: string;
  readonly text: string;
}

// The left column's sections that a going unfolds, besides a kind of Error's, which is named by its kind.
export const FIRST_VIEW = "First view";
export const WORST_ESTIMATED = "Worst-estimated Clauses";

// Where the Viewer stands: a Clip, by its picker value; the Error opened in it, if any; the session's moment gone to, null
// for none; whether the phone shows the reader Phone's place, in the Target language, rather than that of the Phone
// heard; and the left column's section unfolded, null for none.
export interface Standing {
  readonly place: string;
  readonly error: ShownError | null;
  readonly moment: number | null;
  readonly reading: boolean;
  readonly unfolded: string | null;
}

export const atClip = (place: string): Standing => ({
  place,
  error: null,
  moment: null,
  reading: false,
  unfolded: FIRST_VIEW,
});
export const atError = (error: ShownError): Standing => ({
  place: error.error.place,
  error,
  moment: error.at,
  reading: error.error.target !== null,
  unfolded: error.kind,
});

// The run's Clips, a group for each Condition, in the order played.
export function clipsByCondition(
  run: ViewerRun,
): readonly { readonly condition: string; readonly clips: readonly ViewerClip[] }[] {
  const { clips } = run.this_run;
  return [...new Set(clips.map(({ condition }) => condition))].map((condition) => ({
    condition,
    clips: clips.filter((clip) => clip.condition === condition),
  }));
}

// `error` as listed: its moment timed on its Clip's first Phone's Recording; an Error of
// translation's when its translation reached the reader, where it ends.
function listed(run: ViewerRun, error: ErrorFound): ShownError {
  const text = `${error.said} → ${shownText((error.status === "fixed" ? error.last_run : error.this_run) ?? "")}`;
  const clip = run.this_run.clips.find(({ name }) => name === error.place);
  const at = sessionAt(
    (clip as ViewerClip).phones[0] as ViewerPhone,
    error.target === null ? error.from_s : error.to_s,
  );
  return { error, kind: errorKinds[error.error].name, at, where: `${error.place} · ${clock(at)}`, text };
}

// What a run showed in an Error's or Clause's place, said plainly.
function shownText(shown: string): string {
  return shown === "" ? "nothing" : shown;
}

// New first, then by time.
const asListed = (one: ShownError, other: ShownError) =>
  STATUSES.indexOf(one.error.status) - STATUSES.indexOf(other.error.status) || one.at - other.at;

// The run's Errors with a status `showing`, as listed, a group for each kind, the kind with most new first, then most in
// all.
export function errorsByKind(
  run: ViewerRun,
  showing: ReadonlySet<Status>,
): readonly { readonly kind: string; readonly newCount: number; readonly errors: readonly ShownError[] }[] {
  const shown = run.errors.filter(({ status }) => showing.has(status)).map((error) => listed(run, error));
  return [...new Set(shown.map(({ kind }) => kind))]
    .map((kind) => {
      const errors = shown.filter((each) => each.kind === kind).sort(asListed);
      return { kind, newCount: errors.filter(({ error }) => error.status === "new").length, errors };
    })
    .sort((one, other) => other.newCount - one.newCount || other.errors.length - one.errors.length);
}

// The Errors with a status `showing` in the Clip named `place`, in the order they happened.
export function errorsIn(run: ViewerRun, place: string, showing: ReadonlySet<Status>): readonly ShownError[] {
  return run.errors
    .filter((error) => error.place === place && showing.has(error.status))
    .map((error) => listed(run, error));
}

// The Error a step of `by` lands on among `errors`: the next or previous after the one `opened`, or, with that one not
// among them, the first after or last before the moment `now`; undefined past either end.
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

// What the last run then this one showed in an Error's place, this one's alone with no last run: the line shown,
// or for an Error of translation the translation, named by its Target language.
export function lastAndThisRun(error: ErrorFound, run: ViewerRun): readonly (readonly [string, string])[] {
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

// Where the Condition named `condition` is gone to: its first Error as listed, new first; or, with none, its first Clip.
export function conditionAt(run: ViewerRun, condition: string): Standing {
  const places = run.this_run.clips.filter((clip) => clip.condition === condition).map(({ name }) => name);
  const [error] = run.errors
    .filter(({ place }) => places.includes(place))
    .map((each) => listed(run, each))
    .sort(asListed);
  return error === undefined ? atClip(places[0] as string) : atError(error);
}

// A Clause of the worst-estimated list: where it is gone to, as its translation reached the reader; that said; what was
// said beside what the reader was shown; and its Quality estimate, said.
export interface ShownClause {
  readonly standing: Standing;
  readonly where: string;
  readonly text: string;
  readonly estimate: string;
}

// Each Condition's worst-estimated Clauses, worst first, as this run showed them.
export function worstEstimated(
  run: ViewerRun,
): readonly { readonly condition: string; readonly clauses: readonly ShownClause[] }[] {
  return run.worst_estimated.map(({ condition, clauses }) => ({
    condition,
    clauses: clauses.map(({ place, at, said, shown, estimate }) => ({
      standing: { place, error: null, moment: at, reading: true, unfolded: WORST_ESTIMATED },
      where: `${place} · ${clock(at)}`,
      text: `${said} → ${shownText(shown)}`,
      estimate: String(Math.round(estimate * 100) / 100),
    })),
  }));
}
