import { useMemo, useState } from "react";
import { clipShown } from "./clip_shown";
import { Columns } from "./columns";
import { CurrentTimePanel } from "./current_time";
import { usePlayer } from "./hooks/use_player";
import { LeftColumn } from "./left_column";
import { PhoneColumn } from "./phone_column";
import { PlayerBar } from "./player_bar";
import { atClip, atError, errorsIn, type ShownError, type Standing, type Status } from "./run_shown";
import { speakerColour } from "./said";
import { Timeline } from "./timeline";
import { StatusFilter, TitleRow } from "./title_row";
import type { ViewedRun } from "./viewed_run";

export function ClipView({
  run,
  standing,
  stand,
  showing,
  setShowing,
}: {
  readonly run: ViewedRun;
  readonly standing: Standing;
  readonly stand: (standing: Standing) => void;
  readonly showing: ReadonlySet<Status>;
  readonly setShowing: (showing: ReadonlySet<Status>) => void;
}) {
  const { clip, error, reading } = standing;
  const shown = useMemo(() => clipShown(clip), [clip]);
  const player = usePlayer(clip, shown.end, standing.moment ?? 0);
  const goTo = (to: Standing) => {
    stand(to);
    if (to.clip === clip && to.moment !== null) {
      player.seek(to.moment);
    }
  };
  const now = shown.toReference(player.moment);
  const scrub = (at: number) => player.seek(shown.fromReference(at));
  const [picked, setPicked] = useState<{ readonly key: string; readonly error: ShownError | null } | null>(null);
  const selected = picked?.error === error ? picked.key : null;
  const select = (key: string, at: number) => {
    setPicked({ key, error });
    scrub(at);
  };
  const colourOf = (speaker: string | undefined) => speakerColour(shown.speakers, speaker);
  return (
    <Columns
      filter={<StatusFilter run={run} showing={showing} setShowing={setShowing} />}
      title={<TitleRow run={run} clip={clip} choose={(chosen) => goTo(atClip(chosen))} />}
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
            errors={errorsIn(run, clip, showing)}
            opened={error}
            open={(opened) => goTo(atError(opened))}
            player={player}
          />
          <Timeline
            timeline={shown.timeline(player.heard.name)}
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
          panel={shown.currentTime(player.heard.name, now)}
          now={now}
          colourOf={colourOf}
          selected={selected}
          select={select}
        />
      }
    />
  );
}
