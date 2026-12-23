// The session's clock beside each Phone's Recording, which starts at its tap and runs on the Phone's own; and how a
// moment is said.
import type { ViewerPhone } from "./viewer_file";

// The second of `phone`'s Recording heard at the session's moment `session`, negative before its tap, and back. The
// Reference is on the first Phone's Recording.
export function recordingAt(phone: ViewerPhone, session: number): number {
  return phone.recording_at_session_start + phone.recording_seconds_per_session_second * session;
}
export function sessionAt(phone: ViewerPhone, recording: number): number {
  return (recording - phone.recording_at_session_start) / phone.recording_seconds_per_session_second;
}

// The session's moment `seconds` as the player's clock shows it, in minutes and seconds, such as 1:05; 0:00 before the
// session starts.
export function clock(seconds: number): string {
  const shown = Math.max(0, seconds);
  return `${Math.floor(shown / 60)}:${String(Math.floor(shown % 60)).padStart(2, "0")}`;
}
