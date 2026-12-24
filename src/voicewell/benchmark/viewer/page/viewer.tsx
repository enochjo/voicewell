// The Viewer: a whole run, beside the last run it is compared with, a Clip at a time, with the real Phone page's screen
// fed each message the Phone received at its moment. Built apart from the Phone page, so it never ships with the Front
// desk.
import { useState } from "react";
import { createRoot } from "react-dom/client";
import { ClipView } from "./clip_view";
import { atClip, atError, clipsByCondition, errorsByKind, STATUSES, type Standing, type Status } from "./run_shown";
import type { ViewerClip, ViewerRun } from "./viewer_file";

const EVERY_STATUS: ReadonlySet<Status> = new Set(STATUSES);

// Where `run` opens: on the first Error of the kind listed first, or, with none, its first Clip.
function opening(run: ViewerRun): Standing {
  const error = errorsByKind(run, EVERY_STATUS)[0]?.errors[0];
  return error === undefined ? atClip(clipsByCondition(run)[0]?.clips[0]?.name ?? "") : atError(error);
}

function Viewer({ run }: { readonly run: ViewerRun }) {
  const [standing, stand] = useState(() => opening(run));
  const [showing, setShowing] = useState(EVERY_STATUS);
  const clip = run.this_run.clips.find(({ name }) => name === standing.place) as ViewerClip;
  return (
    <main style={{ fontFamily: "system-ui" }}>
      <ClipView
        key={clip.name}
        run={run}
        clip={clip}
        standing={standing}
        stand={stand}
        showing={showing}
        setShowing={setShowing}
      />
    </main>
  );
}

const run: ViewerRun = await (await fetch("/viewed")).json();
createRoot(document.getElementById("page") as HTMLElement).render(<Viewer run={run} />);
