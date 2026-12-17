// The Viewer: a whole run, beside the last run it is compared with, in one frame. A status filter and a title row with
// the Clip picker head its columns: the left column's accordion of Errors, the whole run and the Clip's scores; the
// real Phone page's screen in an iPhone 14 Pro's shape, fed each message the Phone received at its moment in this run;
// and a player bar over the timeline of what was said, shown and done inside, with the current-time panel beside it. Built apart
// from the Phone page, so it never ships with the Front desk.
import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { ClipViewer } from "./clip_view";
import { EVERY_STATUS, type Moment, StatusFilter, TitleRow, type View } from "./frame";
import { errorsShown, menu, type ShownError, type Status } from "./shown";
import type { SentToViewer } from "./viewer_file";

function Page() {
  const [viewed, setViewed] = useState<SentToViewer | null>(null);
  // The Clip viewed, by its picker value.
  const [chosen, setChosen] = useState<string | null>(null);
  // The Error opened, and the statuses the status filter lets through, every one at first.
  const [error, setError] = useState<ShownError | null>(null);
  const [showing, setShowing] = useState<ReadonlySet<Status>>(new Set(EVERY_STATUS));
  // The moment of a Clip last gone to, such as a worst-estimated Clause's.
  const [wentTo, setWentTo] = useState<Moment | null>(null);
  // Opening an Error shows where it is.
  const open = (opened: ShownError) => {
    setError(opened);
    setWentTo(null);
    setChosen(opened.error.place);
  };
  const goTo = (moment: Moment) => {
    setError(null);
    setWentTo(moment);
    setChosen(moment.place);
  };
  // The run opens on the first Error of the kind listed first, or, with none, its first Clip.
  useEffect(() => {
    void fetch("/viewed")
      .then((response) => response.json())
      .then((run: SentToViewer) => {
        setViewed(run);
        const first = errorsShown(run, new Set(EVERY_STATUS)).groups[0]?.errors[0];
        if (first === undefined) {
          setChosen(menu(run)[0]?.choices[0]?.value ?? null);
        } else {
          setError(first);
          setChosen(first.error.place);
        }
      });
  }, []);
  if (viewed === null) {
    return null;
  }
  const clips = menu(viewed);
  const clip = clips.flatMap((group) => group.choices).find(({ value }) => value === chosen);
  const choose = (picked: string) => {
    setError(null);
    setWentTo(null);
    setChosen(picked);
  };
  const view: View = {
    run: viewed,
    showing,
    error,
    open,
    choose,
    wentTo,
    goTo,
    filter: <StatusFilter counts={errorsShown(viewed, showing).counts} showing={showing} setShowing={setShowing} />,
    title: <TitleRow run={viewed} groups={clips} chosen={chosen ?? ""} choose={choose} />,
  };
  return (
    <main style={{ fontFamily: "system-ui" }}>
      {clip === undefined ? null : <ClipViewer key={clip.value} viewed={clip.viewed} {...view} />}
    </main>
  );
}

createRoot(document.getElementById("page") as HTMLElement).render(<Page />);
