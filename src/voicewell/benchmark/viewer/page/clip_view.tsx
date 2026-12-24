// The view of one Clip of a run: the phone, the player bar over the timeline, and the current-time panel, all at one
// moment of the session, beside the run's left column.
import { useMemo, useState } from "react";
import { clipShown } from "./clip_shown";
import { Columns } from "./columns";
import { CurrentTimePanel } from "./current_time";
import { LeftColumn } from "./left_column";
import { PhoneColumn } from "./phone_column";
import { usePlayer } from "./player";
import { PlayerBar } from "./player_bar";
import { atClip, atError, errorsIn, type ShownError, type Standing, type Status } from "./run_shown";
import { speakerColour } from "./said";
import { Timeline } from "./timeline";
import { StatusFilter, TitleRow } from "./title_row";
import type { ViewerClip, ViewerPhone, ViewerRun } from "./viewer_file";

// The Clip `clip` of `run`, where the Viewer is `standing`: it opens at that moment, and each going moves time to its own.
// The Errors listed and marked are those with a status `showing`.
export function ClipView({
  run,
  clip,
  standing,
  stand,
  showing,
  setShowing,
}: {
  readonly run: ViewerRun;
  readonly clip: ViewerClip;
  readonly standing: Standing;
  readonly stand: (standing: Standing) => void;
  readonly showing: ReadonlySet<Status>;
  readonly setShowing: (showing: ReadonlySet<Status>) => void;
}) {
  const shown = useMemo(() => clipShown(clip), [clip]);
  const [player, sound] = usePlayer(clip, shown.end, standing.moment ?? 0);
  const phone = clip.phones[player.heard] as ViewerPhone;
  const { error, reading } = standing;
  const goTo = (to: Standing) => {
    stand(to);
    // Another Clip opens at the moment gone to, with a player of its own.
    if (to.place === clip.name && to.moment !== null) {
      player.seek(to.moment);
    }
  };
  // Everything on the timeline and in the current-time panel is on the Reference's clock.
  const now = shown.toReference(player.moment);
  const scrub = (at: number) => player.seek(shown.fromReference(at));
  // A block clicked stays selected only while the Error open when it was clicked is.
  const [picked, setPicked] = useState<{ readonly key: string; readonly error: ShownError | null } | null>(null);
  const selected = picked?.error === error ? picked.key : null;
  const select = (key: string, at: number) => {
    setPicked({ key, error });
    scrub(at);
  };
  const colourOf = (speaker: string | undefined) => speakerColour(shown.speakers, speaker);
  return (
    <>
      {sound}
      <Columns
        filter={<StatusFilter run={run} showing={showing} setShowing={setShowing} />}
        title={<TitleRow run={run} place={clip.name} choose={(place) => goTo(atClip(place))} />}
        left={
          <LeftColumn
            run={run}
            clip={clip}
            showing={showing}
            standing={standing}
            goTo={goTo}
            unfold={(unfolded) => stand({ ...standing, unfolded })}
          />
        }
        phone={(width) => (
          <PhoneColumn
            width={width}
            clip={clip}
            place={reading ? shown.readerAt(player.moment) : shown.placeAt(player.heard, player.moment)}
            target={run.languages[1]?.name ?? null}
            reading={reading}
            setReading={(reading) => stand({ ...standing, reading })}
            player={player}
            colourOf={colourOf}
          />
        )}
        main={
          <>
            <PlayerBar
              errors={errorsIn(run, clip.name, showing)}
              opened={error}
              open={(opened) => goTo(atError(opened))}
              player={player}
              phone={phone}
            />
            <Timeline
              timeline={shown.timeline(phone.name)}
              colourOf={colourOf}
              now={now}
              playing={player.playing}
              selected={selected}
              select={select}
              scrub={scrub}
              picked={picked}
            />
          </>
        }
        currentTime={
          <CurrentTimePanel
            panel={shown.currentTime(phone.name, now)}
            now={now}
            colourOf={colourOf}
            selected={selected}
            select={select}
          />
        }
      />
    </>
  );
}
