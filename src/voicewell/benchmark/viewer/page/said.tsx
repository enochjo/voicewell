import type { SaidWord } from "./clip_shown";
import { BAD } from "./looks";
import { errorKinds } from "./viewer_file";

const SPEAKER_COLOURS = ["#2b7bd6", "#8e44ad", "#1e9e5a", "#d68a00", "#c2185b", "#0f8b8d", "#6b4f2a", "#555"];
export const UNSETTLED = "#9aa0aa";

export function speakerColour(speakers: readonly string[], speaker: string | undefined): string {
  if (speaker === undefined) {
    return UNSETTLED;
  }
  const place = speakers.indexOf(speaker);
  const colour = place < 0 ? undefined : SPEAKER_COLOURS[place % SPEAKER_COLOURS.length];
  if (colour === undefined) {
    throw new Error(`${speaker} isn't a Speaker of this Clip`);
  }
  return colour;
}

export type ColourOf = (speaker: string | undefined) => string;

export function VoiceChip({ voice, colour }: { readonly voice: string; readonly colour: string }) {
  return (
    <span
      style={{
        display: "inline-block",
        padding: "0 5px",
        borderRadius: 4,
        fontSize: 11,
        fontWeight: 700,
        lineHeight: "16px",
        color: "#fff",
        background: colour,
        marginRight: 4,
        whiteSpace: "nowrap",
      }}
    >
      {voice}
    </span>
  );
}

export function SaidWords({ words, instead }: { readonly words: readonly SaidWord[]; readonly instead: boolean }) {
  return words.map(({ saidAt, text, wrong }, place) => (
    <span key={saidAt}>
      {place > 0 ? " " : ""}
      <span style={wrong === null ? undefined : errorKinds[wrong.by].word.style} title={wrong?.told}>
        {text}
      </span>
      {instead && wrong !== null && wrong.instead !== null ? (
        <span style={{ color: BAD, fontSize: "0.8em" }}> →{wrong.instead}</span>
      ) : null}
    </span>
  ));
}
