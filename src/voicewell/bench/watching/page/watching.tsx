// The Watching page: a whole run of either route, both its sides at once, in one frame whichever the route. A status
// filter and a title row with the Test clip or stretch picker head its columns: the left column's accordion of Flags,
// the whole run and, on Hearing, the clip's scores; the real Phone page's screen in an iPhone 14 Pro's shape, fed each
// message the Phone received at its moment in the after side; and a player bar over the route's own panel: on Hearing,
// the timeline of what was said, shown and done inside, with the At panel beside it; on Translation, the language grid,
// a column per language of the run and one row per Clause, with a reader picked under the phone. Built apart from the
// Phone page, so it never ships with the Front desk.
import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { EVERY_STATUS, StatusFilter, TitleRow, type Watch } from "./frame";
import { HearingWatching } from "./hearing";
import { flagsShown, menu, type ShownFlag, type Status, stretchMenu } from "./shown";
import { TranslationWatching } from "./translation";
import type { Watched } from "./watching_file";

function Page() {
  const [watched, setWatched] = useState<Watched | null>(null);
  // The Test clip or stretch watched, by its picker value.
  const [chosen, setChosen] = useState<string | null>(null);
  // The Flag opened, and the statuses the status filter lets through, every one at first.
  const [flag, setFlag] = useState<ShownFlag | null>(null);
  const [showing, setShowing] = useState<ReadonlySet<Status>>(new Set(EVERY_STATUS));
  // Opening a Flag watches where it is.
  const open = (opened: ShownFlag) => {
    setFlag(opened);
    setChosen(opened.flag.place);
  };
  // The run opens on the worst kind's first Flag, or, with none, its first Test clip or stretch.
  useEffect(() => {
    void fetch("/watched")
      .then((response) => response.json())
      .then((run: Watched) => {
        setWatched(run);
        const first = flagsShown(run, new Set(EVERY_STATUS)).groups[0]?.flags[0];
        if (first === undefined) {
          setChosen((run.route === "hearing" ? menu(run) : stretchMenu(run))[0]?.choices[0]?.value ?? null);
        } else {
          setFlag(first);
          setChosen(first.flag.place);
        }
      });
  }, []);
  if (watched === null) {
    return null;
  }
  // A run played one route, so only one of these holds anything.
  const clips = menu(watched);
  const stretches = stretchMenu(watched);
  const clip = clips.flatMap((group) => group.choices).find(({ value }) => value === chosen);
  const stretch = stretches.flatMap((group) => group.choices).find(({ value }) => value === chosen);
  const choose = (picked: string) => {
    setFlag(null);
    setChosen(picked);
  };
  const watch: Watch = {
    run: watched,
    showing,
    flag,
    open,
    choose,
    filter: <StatusFilter counts={flagsShown(watched, showing).counts} showing={showing} setShowing={setShowing} />,
    title: (
      <TitleRow
        run={watched}
        groups={watched.route === "translation" ? stretches : clips}
        chosen={chosen ?? ""}
        choose={choose}
      />
    ),
  };
  return (
    <main style={{ fontFamily: "system-ui" }}>
      {clip === undefined ? null : <HearingWatching key={clip.value} watched={clip.watched} {...watch} />}
      {stretch === undefined || watched.route !== "translation" ? null : (
        <TranslationWatching
          key={stretch.value}
          place={stretch.value}
          stretch={stretch.watched}
          translation={watched}
          {...watch}
        />
      )}
    </main>
  );
}

createRoot(document.getElementById("page") as HTMLElement).render(<Page />);
