import type { ViewerPhone } from "./viewer_file";

export function recordingAt(phone: ViewerPhone, session: number): number {
  return phone.recording_at_session_start + phone.recording_seconds_per_session_second * session;
}
export function sessionAt(phone: ViewerPhone, recording: number): number {
  return (recording - phone.recording_at_session_start) / phone.recording_seconds_per_session_second;
}

export function clock(seconds: number): string {
  const shown = Math.max(0, seconds);
  return `${Math.floor(shown / 60)}:${String(Math.floor(shown % 60)).padStart(2, "0")}`;
}
