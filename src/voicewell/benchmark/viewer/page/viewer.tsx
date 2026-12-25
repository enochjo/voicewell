import { useState } from "react";
import { createRoot } from "react-dom/client";
import { ClipView } from "./clip_view";
import { atClip, atError, errorsByKind, STATUSES, type Standing, type Status } from "./run_shown";
import { type ViewedRun, viewedRun } from "./viewed_run";

const EVERY_STATUS: ReadonlySet<Status> = new Set(STATUSES);

function opening(run: ViewedRun): Standing {
  const error = errorsByKind(run, EVERY_STATUS)[0]?.errors[0];
  return error === undefined ? atClip(run.clips[0]) : atError(error);
}

function Viewer({ run }: { readonly run: ViewedRun }) {
  const [standing, stand] = useState(() => opening(run));
  const [showing, setShowing] = useState(EVERY_STATUS);
  return (
    <main style={{ fontFamily: "system-ui" }}>
      <ClipView
        key={standing.clip.name}
        run={run}
        standing={standing}
        stand={stand}
        showing={showing}
        setShowing={setShowing}
      />
    </main>
  );
}

const viewed = viewedRun(await (await fetch("/viewed")).json());
const page = document.createElement("div");
document.body.append(page);
createRoot(page).render(<Viewer run={viewed} />);
