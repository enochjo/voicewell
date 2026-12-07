// What the Phone page shows of a session, its lines, or for a Phone reading another language its Bubbles alone, drawn
// from the screen the pure piece gives. The Phone page draws it below its recorder's part, and the Bench's Watching page
// draws it as the Phone page did (ADR 158).
import { bubbleLook, lineLook, type Screen, voiceShown } from "./pure_piece";

export function SessionView({
  screen,
  reducedMotion,
}: {
  readonly screen: Extract<Screen, { readonly kind: "in_session" }>;
  readonly reducedMotion: boolean;
}) {
  if (screen.readsBubbles) {
    return (
      <ol>
        {screen.bubbles.map((bubble) => (
          // A Bubble shows its words in the Reading language, then the spoken words not yet translated in grey,
          // and the words heard behind its translation in small text beneath; it shows no voice until its first
          // Saved line.
          <li key={bubble.id} style={bubbleLook(screen, bubble, reducedMotion)}>
            {bubble.voice === 0 ? "" : `${voiceShown(screen, bubble.voice)}: `}
            {bubble.translated}
            {bubble.translated !== "" && bubble.spoken !== "" ? " " : ""}
            <span style={{ opacity: 0.5 }}>{bubble.spoken}</span>
            {bubble.heard === "" ? null : <div style={{ fontSize: "0.8em", opacity: 0.6 }}>{bubble.heard}</div>}
          </li>
        ))}
      </ol>
    );
  }
  return (
    <ol>
      {screen.lines.map((line) =>
        line.kind === "line_saved" ? (
          <li key={`saved ${line.id}`} style={lineLook(screen, line, reducedMotion)}>
            {voiceShown(screen, line.voice)}: {line.words}
          </li>
        ) : (
          // A Live line shows no voice: listening dots before its first word, then its final words, and those
          // that may still change greyed after them.
          <li key={`live ${line.id}`}>
            {line.final === "" && line.provisional === "" ? "…" : line.final}
            {line.final !== "" && line.provisional !== "" ? " " : ""}
            <span style={{ opacity: 0.5 }}>{line.provisional}</span>
          </li>
        ),
      )}
    </ol>
  );
}
