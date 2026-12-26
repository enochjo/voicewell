import type { ErrorFound, EstimatedClause, ViewerClip, ViewerPhone, ViewerRun, WorstEstimated } from "./viewer_file";

export type AtLeastOne<One> = readonly [One, ...One[]];
type InClip<One> = Omit<One, "place"> & { readonly clip: ViewedClip };

export interface ViewedClip extends ViewerClip {
  readonly phones: AtLeastOne<ViewerPhone>;
}

export type ViewedError = InClip<ErrorFound>;

export interface ViewedRun extends Omit<ViewerRun, "this_run" | "errors" | "worst_estimated"> {
  readonly clips: AtLeastOne<ViewedClip>;
  readonly errors: readonly ViewedError[];
  readonly worst_estimated: readonly (Omit<WorstEstimated, "clauses"> & {
    readonly clauses: readonly InClip<EstimatedClause>[];
  })[];
}

export function viewedRun({ this_run, errors, worst_estimated, ...sent }: ViewerRun): ViewedRun {
  const clips = atLeastOne(
    this_run.clips.map((clip) => ({ ...clip, phones: atLeastOne(clip.phones, `Phone in ${clip.name}`) })),
    "Clip",
  );
  const inClip = <One extends { readonly place: string }>({ place, ...one }: One) => ({
    ...one,
    clip: atLeastOne(
      clips.filter(({ name }) => name === place),
      `Clip ${place}`,
    )[0],
  });
  return {
    ...sent,
    clips,
    errors: errors.map(inClip),
    worst_estimated: worst_estimated.map((each) => ({ ...each, clauses: each.clauses.map(inClip) })),
  };
}

function atLeastOne<One>([first, ...others]: readonly One[], what: string): AtLeastOne<One> {
  if (first === undefined) {
    throw new Error(`The run holds no ${what}`);
  }
  return [first, ...others];
}
