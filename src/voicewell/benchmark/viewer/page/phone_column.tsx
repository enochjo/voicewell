// The phone, showing what a Phone showed at the moment, with which one to show, and who is who beneath it.
import { Fragment, useMemo } from "react";
import { Conversation, type Place } from "../../../../../phone_page/page/src/shown_elsewhere";
import { whoIsWho } from "./clip_shown";
import { BAD, CONTROL, GOOD, HEADED_PANEL, INK, MUTED } from "./looks";
import type { Player } from "./player";
import { VoiceChip } from "./said";
import { Stepper } from "./stepper";
import type { ViewerClip, ViewerPhone } from "./viewer_file";

// The phone `width` px wide showing `place`, that of the Phone heard, or, while `reading`, of the reader Phone, in
// `target`, null for a run with none; what picks which, asking to `setReading`; and Who is who.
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
      {reading ? null : <PhonePicker phones={clip.phones} chosen={player.heard} choose={player.hear} />}
      <WhoIsWho clip={clip} colourOf={colourOf} />
    </>
  );
}

// The real Phone page showing `place`, in an iPhone 14 Pro's shape `width` px wide, all of it scaled to that width.
// Only a session is drawn; any other place leaves it blank.
function Phone({ width, place }: { readonly width: number; readonly place: Place }) {
  return (
    // Never grown or shrunk by what it shows or where it sits: a long transcript would otherwise stretch its frame.
    <div style={{ width, aspectRatio: "393 / 852", containerType: "inline-size", flex: "none", minHeight: 0 }}>
      <div
        style={{
          width: "100%",
          height: "100%",
          boxSizing: "border-box",
          border: "3cqw solid #111",
          borderRadius: "14cqw",
          // The Phone page's own background, which its grey Bubbles sit on.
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

// Whether the phone shows the reader Phone's place, reading in `target`, or a Phone of the Clip's; switching asks to
// `setReading`. The Recording heard stays the chosen Phone's.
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

// Which Phone's place and Recording, `chosen` picked, stepped through by Previous and Next; stepping asks to
// `choose`. A clip heard by one Phone has nothing to step through.
function PhonePicker({
  phones,
  chosen,
  choose,
}: {
  readonly phones: readonly ViewerPhone[];
  readonly chosen: number;
  readonly choose: (phone: number) => void;
}) {
  if (phones.length < 2) {
    return null;
  }
  const phone = phones[chosen] as ViewerPhone;
  return (
    <div style={{ display: "flex", justifyContent: "center", flex: "none" }}>
      <Stepper
        noun="Phone"
        previous={chosen > 0 ? () => choose(chosen - 1) : null}
        next={chosen < phones.length - 1 ? () => choose(chosen + 1) : null}
      >
        <span
          title={phone.name}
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

// Who is who, a line per real speaker in their colour, under the phone; scrolls when long.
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
