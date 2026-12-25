import { Fragment, useMemo } from "react";
import { Conversation, type Place } from "../../../../../phone_page/page/src/shown_elsewhere";
import { whoIsWho } from "./clip_shown";
import type { Player } from "./hooks/use_player";
import { BAD, CONTROL, GOOD, HEADED_PANEL, INK, MUTED, PHONE } from "./looks";
import { VoiceChip } from "./said";
import { Stepper } from "./stepper";
import type { ViewerClip, ViewerPhone } from "./viewer_file";

export function PhoneColumn({
  width,
  clip,
  place,
  target,
  reading,
  setReading,
  player,
  colourOf,
}: {
  readonly width: number;
  readonly clip: ViewerClip;
  readonly place: Place;
  readonly target: string | null;
  readonly reading: boolean;
  readonly setReading: (reading: boolean) => void;
  readonly player: Player;
  readonly colourOf: (speaker: string) => string;
}) {
  return (
    <>
      <Phone width={width} place={place} />
      {target === null ? null : <ReaderSwitch target={target} reading={reading} setReading={setReading} />}
      {reading ? null : <PhonePicker phones={clip.phones} heard={player.heard} choose={player.hear} />}
      <WhoIsWho clip={clip} colourOf={colourOf} />
    </>
  );
}

function Phone({ width, place }: { readonly width: number; readonly place: Place }) {
  return (
    <div
      style={{
        width,
        aspectRatio: PHONE.width / PHONE.height,
        containerType: "inline-size",
        flex: "none",
        minHeight: 0,
      }}
    >
      <div
        style={{
          width: "100%",
          height: "100%",
          boxSizing: "border-box",
          border: "3cqw solid #111",
          borderRadius: "14cqw",
          background: "var(--page)",
          position: "relative",
          display: "flex",
          flexDirection: "column",
          overflow: "hidden",
          boxShadow: "0 8px 30px #0002",
        }}
      >
        <div
          style={{
            position: "absolute",
            top: "2.4cqw",
            left: "50%",
            transform: "translateX(-50%)",
            width: "32cqw",
            height: "9.4cqw",
            background: "#111",
            borderRadius: "5cqw",
            zIndex: 1,
          }}
        />
        <div style={{ flex: 1, minHeight: 0, overflowY: "auto", padding: "15cqw 4cqw 6cqw", fontSize: "4.3cqw" }}>
          {place.kind === "in_session" ? <Conversation conversation={place.conversation} circleTapped={null} /> : null}
        </div>
      </div>
    </div>
  );
}

function ReaderSwitch({
  target,
  reading,
  setReading,
}: {
  readonly target: string;
  readonly reading: boolean;
  readonly setReading: (reading: boolean) => void;
}) {
  return (
    <div style={{ display: "flex", justifyContent: "center", flex: "none" }}>
      <button
        type="button"
        onClick={() => setReading(!reading)}
        title={reading ? "Show the Clip's Phones" : `Show the reader's Phone, reading in ${target}`}
        style={{ ...CONTROL, fontSize: 12, padding: "2px 10px" }}
      >
        {reading ? `Reader's Phone, in ${target}` : "Show the reader's Phone"}
      </button>
    </div>
  );
}

function PhonePicker({
  phones,
  heard,
  choose,
}: {
  readonly phones: readonly ViewerPhone[];
  readonly heard: ViewerPhone;
  readonly choose: (phone: ViewerPhone) => void;
}) {
  if (phones.length < 2) {
    return null;
  }
  const chosen = phones.indexOf(heard);
  const [previous, next] = [phones[chosen - 1], phones[chosen + 1]];
  return (
    <div style={{ display: "flex", justifyContent: "center", flex: "none" }}>
      <Stepper
        noun="Phone"
        previous={previous === undefined ? null : () => choose(previous)}
        next={next === undefined ? null : () => choose(next)}
      >
        <span
          title={heard.name}
          style={{
            fontSize: 13,
            fontWeight: 600,
            color: INK,
            padding: "0 6px",
            minWidth: 96,
            textAlign: "center",
            fontVariantNumeric: "tabular-nums",
            whiteSpace: "nowrap",
          }}
        >
          Phone {chosen + 1} <span style={{ color: MUTED, fontWeight: 400 }}>of {phones.length}</span>
        </span>
      </Stepper>
    </div>
  );
}

function WhoIsWho({ clip, colourOf }: { readonly clip: ViewerClip; readonly colourOf: (speaker: string) => string }) {
  const who = useMemo(() => whoIsWho(clip), [clip]);
  const allOne = who.people.every(({ oneVoice }) => oneVoice);
  return (
    <section
      style={{
        ...HEADED_PANEL,
        flex: 1,
        minHeight: 0,
        fontSize: 12,
      }}
    >
      <div style={{ flex: "none", fontWeight: 700, fontSize: 13, padding: "6px 10px", borderBottom: "1px solid #eee" }}>
        Who is who <span style={{ fontWeight: 400, color: allOne ? GOOD : BAD }}>{who.summary}</span>
      </div>
      <div
        style={{
          flex: 1,
          minHeight: 0,
          overflowY: "auto",
          padding: "6px 10px",
          alignContent: "start",
          display: "grid",
          gridTemplateColumns: "auto auto 1fr",
          gap: "3px 6px",
          alignItems: "center",
        }}
      >
        {who.people.map(({ speaker, voices, verdict, oneVoice }) => (
          <Fragment key={speaker}>
            <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
              <span style={{ width: 9, height: 9, borderRadius: 5, background: colourOf(speaker) }} />
              <b>{speaker}</b>
            </span>
            <span style={{ color: oneVoice ? GOOD : BAD, whiteSpace: "nowrap" }}>{verdict}</span>
            <span style={{ display: "flex", flexWrap: "wrap", gap: 2 }}>
              {voices.map((voice) => (
                <VoiceChip key={voice} voice={voice} colour={colourOf(speaker)} />
              ))}
            </span>
          </Fragment>
        ))}
      </div>
    </section>
  );
}
