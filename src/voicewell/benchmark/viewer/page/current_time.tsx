import { type CurrentTimeShown, INSIDE_NEAR } from "./clip_shown";
import { useScrollToLit } from "./hooks/scrolling";
import { BAD, ENTRY, GOOD, INK, PANEL, STILL } from "./looks";
import { SaidWords, VoiceChip } from "./said";
import { clock } from "./session_clock";
import type { Lane } from "./viewer_file";

const LIT = { background: "#fff3c4", outline: `2px solid ${INK}`, borderRadius: 4 } as const;
const LANE_LOOK: Readonly<Record<Lane, { readonly name: string; readonly colour: string }>> = {
  Hearing: { name: "Heard", colour: "#2b7bd6" },
  "Who said it": { name: "Who said it", colour: "#8e44ad" },
  Lines: { name: "Saved", colour: "#1e9e5a" },
  Translation: { name: "Translation", colour: "#d68a00" },
};

export function CurrentTimePanel({
  panel,
  now,
  colourOf,
  selected,
  select,
}: {
  readonly panel: CurrentTimeShown;
  readonly now: number;
  readonly colourOf: (speaker: string | undefined) => string;
  readonly selected: string | null;
  readonly select: (key: string, at: number) => void;
}) {
  const lit = (litBy: readonly string[]) => selected !== null && litBy.includes(selected);
  const list = useScrollToLit(selected);
  const part = (name: string) => (
    <div
      style={{
        fontSize: 11,
        fontWeight: 700,
        color: STILL,
        textTransform: "uppercase",
        letterSpacing: 0.5,
        margin: "10px 0 4px",
      }}
    >
      {name}
    </div>
  );
  return (
    <section style={{ ...PANEL, padding: 0, display: "flex", flexDirection: "column", minHeight: 0, height: "100%" }}>
      <div
        style={{ background: "#222", color: "#fff", padding: "8px 12px", fontWeight: 700, borderRadius: "8px 8px 0 0" }}
      >
        At {clock(now)}
      </div>
      <div
        ref={list}
        style={{ position: "relative", padding: "0 12px 10px", overflowY: "auto", flex: 1, minHeight: 0, fontSize: 13 }}
      >
        {part("Being said")}
        {panel.saying.length === 0 ? <div style={{ color: "#999" }}>nobody is speaking</div> : null}
        {panel.saying.map(({ speaker, words, litBy }) => (
          <div
            key={litBy[0]}
            data-lit={lit(litBy) ? "" : undefined}
            style={{
              borderLeft: `4px solid ${colourOf(speaker)}`,
              padding: "2px 6px 2px 8px",
              marginBottom: 4,
              ...(lit(litBy) ? LIT : {}),
            }}
          >
            <b style={{ color: colourOf(speaker) }}>{speaker} </b>
            <SaidWords words={words} instead />
          </div>
        ))}
        {part("Just shown on the phone")}
        {panel.showing.length === 0 ? <div style={{ color: "#999" }}>nothing new</div> : null}
        {panel.showing.map(({ voice, speaker, words, wait, mismatch, litBy }) => (
          <div
            key={litBy[0]}
            data-lit={lit(litBy) ? "" : undefined}
            style={{ marginBottom: 6, padding: "2px 6px", ...(lit(litBy) ? LIT : {}) }}
          >
            <VoiceChip voice={voice} colour={colourOf(speaker)} />
            {words}
            <div style={{ fontSize: 12 }}>
              <span style={{ color: wait.unshown ? BAD : GOOD, fontWeight: wait.unshown ? 700 : 400 }}>
                {wait.text}
              </span>
              {mismatch === null ? null : <span style={{ color: BAD }}> · {mismatch}</span>}
            </div>
          </div>
        ))}
        {part(`Inside, within ${INSIDE_NEAR} s (${panel.inside.length})`)}
        {panel.inside.map(({ at, lane, label, explanation, coming, goTo, litBy }) => (
          <button
            type="button"
            key={litBy[0]}
            data-lit={lit(litBy) ? "" : undefined}
            onMouseDown={(event) => event.preventDefault()}
            onClick={() => select(litBy[0], goTo)}
            style={{
              ...ENTRY,
              fontSize: 12,
              padding: "4px 6px",
              marginBottom: 2,
              borderRadius: 4,
              opacity: coming && !lit(litBy) ? 0.5 : 1,
              ...(lit(litBy) ? LIT : {}),
            }}
          >
            <span style={{ color: "#888", fontVariantNumeric: "tabular-nums" }}>{clock(at)} </span>
            <span style={{ fontWeight: 700, color: LANE_LOOK[lane].colour }}>{LANE_LOOK[lane].name}: </span>
            <b>{label}</b>
            <div style={{ color: "#555" }}>{explanation}</div>
          </button>
        ))}
      </div>
    </section>
  );
}
