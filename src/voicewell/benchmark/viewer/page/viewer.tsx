// The Viewer: a whole run of either benchmark, both its sides at once, in one frame whichever the benchmark. A status
// filter and a title row with the Clip or stretch picker head its columns: the left column's accordion of Errors,
// the whole run and, on Diarization, the clip's scores; the real Phone page's screen in an iPhone 14 Pro's shape, fed each
// message the Phone received at its moment in the after side; and a player bar over the benchmark's own panel: on Diarization,
// the timeline of what was said, shown and done inside, with the current-time panel beside it; on Translation, the language grid,
// a column per language of the run and one row per Clause, with a reader picked under the phone. Built apart from the
// Phone page, so it never ships with the Front desk.
import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { DiarizationViewer } from "./diarization";
import { EVERY_STATUS, StatusFilter, TitleRow, type View } from "./frame";
import { errorsShown, menu, type ShownError, type Status, stretchMenu } from "./shown";
import { TranslationViewer } from "./translation";
import type { SentToViewer } from "./viewer_file";

function Page() {
  const [viewed, setViewed] = useState<SentToViewer | null>(null);
  // The Clip or stretch viewed, by its picker value.
  const [chosen, setChosen] = useState<string | null>(null);
  // The Error opened, and the statuses the status filter lets through, every one at first.
  const [error, setError] = useState<ShownError | null>(null);
  const [showing, setShowing] = useState<ReadonlySet<Status>>(new Set(EVERY_STATUS));
  // Opening an Error shows where it is.
  const open = (opened: ShownError) => {
    setError(opened);
    setChosen(opened.error.place);
  };
  // The run opens on the first Error of the kind listed first, or, with none, its first Clip or stretch.
  useEffect(() => {
    void fetch("/viewed")
      .then((response) => response.json())
      .then((run: SentToViewer) => {
        setViewed(run);
        const first = errorsShown(run, new Set(EVERY_STATUS)).groups[0]?.errors[0];
        if (first === undefined) {
          setChosen((run.benchmark === "diarization" ? menu(run) : stretchMenu(run))[0]?.choices[0]?.value ?? null);
        } else {
          setError(first);
          setChosen(first.error.place);
        }
      });
  }, []);
  if (viewed === null) {
    return null;
  }
  // A run played one benchmark, so only one of these holds anything.
  const clips = menu(viewed);
  const stretches = stretchMenu(viewed);
  const clip = clips.flatMap((group) => group.choices).find(({ value }) => value === chosen);
  const stretch = stretches.flatMap((group) => group.choices).find(({ value }) => value === chosen);
  const choose = (picked: string) => {
    setError(null);
    setChosen(picked);
  };
  const view: View = {
    run: viewed,
    showing,
    error,
    open,
    choose,
    filter: <StatusFilter counts={errorsShown(viewed, showing).counts} showing={showing} setShowing={setShowing} />,
    title: (
      <TitleRow
        run={viewed}
        groups={viewed.benchmark === "translation" ? stretches : clips}
        chosen={chosen ?? ""}
        choose={choose}
      />
    ),
  };
  return (
    <main style={{ fontFamily: "system-ui" }}>
      {clip === undefined ? null : <DiarizationViewer key={clip.value} viewed={clip.viewed} {...view} />}
      {stretch === undefined || viewed.benchmark !== "translation" ? null : (
        <TranslationViewer
          key={stretch.value}
          place={stretch.value}
          stretch={stretch.viewed}
          translation={viewed}
          {...view}
        />
      )}
    </main>
  );
}

createRoot(document.getElementById("page") as HTMLElement).render(<Page />);
