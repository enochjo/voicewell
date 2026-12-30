// Generated from voicewell.shared.desk_link by `scripts/check write`.
// Not edited by hand: scripts/check fails when this differs from what that generates.

import type { Named } from "./read";

export type HostKey = Named<string, "HostKey">;

export type GuestKey = Named<string, "GuestKey">;

export type SessionKey = HostKey | GuestKey;
