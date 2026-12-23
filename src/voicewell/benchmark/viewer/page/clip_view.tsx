// The view of one Clip of a run: the phone, the player bar over the timeline, and the current-time panel, all at one
// moment of the session, beside the run's left column.
import { useEffect, useEffectEvent, useMemo, useState } from "react";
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

// The Clip `clip` of `run`, where the Viewer is `standing`: each going moves time to its Error or moment, and shows the
// phone that showed it. The Errors listed and marked are those with a status `showing`.
export function ClipView({
  run,
  clip,
  standing,
  goTo,
  showing,
  setShowing,
}: {
  readonly run: ViewerRun;
  readonly clip: ViewerClip;
  readonly standing: Standing;
  readonly goTo: (standing: Standing) => void;
  readonly showing: ReadonlySet<Status>;
  readonly setShowing: (showing: ReadonlySet<Status>) => void;
}) {
  const shown = useMemo(() => clipShown(clip), [clip]);
  const [player, sound] = usePlayer(clip, shown.end);
  const phone = clip.phones[player.heard] as ViewerPhone;
  // Whether the phone shows the reader Phone's place, in the Target language, rather than that of the Phone heard.
  const [reading, setReading] = useState(false);
  const { error } = standing;
  const stood = useEffectEvent(({ error, moment }: Standing) => {
    const at = error?.at ?? moment;
    if (at !== null) {
      setReading(error === null || error.error.target !== null);
      player.seek(at);
    }
  });
  useEffect(() => stood(standing), [standing]);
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
        left={<LeftColumn run={run} clip={clip} showing={showing} standing={standing} goTo={goTo} />}
        phone={(width) => (
          <PhoneColumn
            width={width}
            clip={clip}
            place={reading ? shown.readerAt(player.moment) : shown.placeAt(player.heard, player.moment)}
            target={run.languages[1]?.name ?? "its Target language"}
            reading={reading}
            setReading={setReading}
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
