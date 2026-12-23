// The words said and the voices shown, drawn alike on the timeline, in the current-time panel and in Who is who.
import type { SaidWord } from "./clip_shown";
import { BAD } from "./looks";
import type { WrongWord } from "./viewer_file";

// Each real speaker's colour, in the order Who is who gives them, wherever they show; and a voice no one is yet.
const SPEAKER_COLOURS = ["#2b7bd6", "#8e44ad", "#1e9e5a", "#d68a00", "#c2185b", "#0f8b8d", "#6b4f2a", "#555"];
export const UNSETTLED = "#9aa0aa";

// The colour of one of `speakers`, undefined for no one yet.
export function speakerColour(speakers: readonly string[], speaker: string | undefined): string {
  return speaker === undefined
    ? UNSETTLED
    : (SPEAKER_COLOURS[speakers.indexOf(speaker) % SPEAKER_COLOURS.length] as string);
}

// A voice as the phone names it, in its speaker's colour.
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

// The Reference's `words`, each marked with what became of it; a substitution followed by what was shown, when
// `instead`.
export function SaidWords({ words, instead }: { readonly words: readonly SaidWord[]; readonly instead: boolean }) {
  return words.map((word, place) => (
    // A turn's words never move, so a word is known by its place.
    <span key={place}>
      {place > 0 ? " " : ""}
      <span style={word.fate === null ? undefined : FATE_LOOK[word.fate]} title={word.told || undefined}>
        {word.text}
      </span>
      {instead && word.instead !== "" ? <span style={{ color: BAD, fontSize: "0.8em" }}> →{word.instead}</span> : null}
    </span>
  ));
}

// How each fate of a word marks it.
export const FATE_LOOK: Readonly<Record<WrongWord["kind"], React.CSSProperties>> = {
  deletion: { textDecoration: "line-through", color: "#b33", opacity: 0.8 },
  substitution: { background: BAD, color: "#fff", borderRadius: 3, padding: "0 2px" },
  "speaker confusion": { background: "#f6d77a", borderRadius: 3, padding: "0 2px" },
};
