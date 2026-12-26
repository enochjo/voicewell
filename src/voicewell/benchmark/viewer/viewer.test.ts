import { expect, test } from "vitest";
import { errorsAround, errorsIn, statusesOf } from "./page/run_shown";
import { viewedRun } from "./page/viewed_run";
import type { ErrorFound, ViewerClip, ViewerFile, ViewerRun } from "./page/viewer_file";

const clip: ViewerClip = {
  kind: "viewer_clip",
  condition: "1 speaker heard by 1 phone",
  name: "plain, 1 phone",
  phones: [
    {
      kind: "viewer_phone",
      recording_at_session_start: 0,
      recording_seconds_per_session_second: 1,
      name: "phone-1",
      recording_file: "plain.flac",
      received: [],
    },
  ],
  reference: [],
  score: {
    kind: "clip_score",
    words_said: 1,
    wrong_words: 0,
    said_wrong: [],
    lines: [],
    who_is_who: [],
    words_inserted: 0,
  },
  metrics: [],
  moments: [],
  reader: [],
  clauses: [],
};
const played: ViewerFile = { kind: "viewer_file", clips: [clip] };
const withoutErrors: ViewerRun = {
  kind: "viewer_run",
  run: "a run",
  benchmark: "diarization",
  compared_with: "",
  config: "",
  errors: [],
  worst_estimated: [],
  last_run: null,
  this_run: played,
};

test("a run with no last run offers no comparison with one, even when it has no Errors", () => {
  expect(statusesOf(viewedRun(withoutErrors))).toEqual(["found"]);
  expect(statusesOf(viewedRun({ ...withoutErrors, last_run: played }))).toEqual(["new", "still there", "fixed"]);
});

test("Next goes to the first Error still to come, and from an opened one to the one after it", () => {
  const slow = (said: string, at: number): ErrorFound => ({
    kind: "error_found",
    error: "slow",
    status: "found",
    english_name: "Korean",
    place: clip.name,
    at,
    said,
    last_run: null,
    this_run: "",
  });
  const run = viewedRun({ ...withoutErrors, errors: [slow("passed", 10), slow("next", 20), slow("last", 25)] });
  const errors = errorsIn(run, run.clips[0], new Set(["found"]));
  const { next } = errorsAround({ errors, opened: null, now: 14 });
  expect(next?.error.said).toBe("next");
  expect(errorsAround({ errors, opened: next ?? null, now: 14 }).next?.error.said).toBe("last");
});
