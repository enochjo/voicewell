import type { StartStage } from "../wire/front_desk_asks";
import { type PageHeld, pageIn } from "./held";
import { isInvited } from "./invited";
import { whereSoundGoes } from "./mic";
import { FILLED_AT_MOST, filledAt, type Pace } from "./pace";
import { isSilent } from "./patience";
import type { Place, PlaceOf } from "./place";
import { isUnasked } from "./recorder";
import { isHosted, type SessionKnown, sessionTold, stageTold } from "./session_known";

export interface FillingShown {
  readonly kind: "filling";
  readonly status: string;
  readonly filled: number;
  readonly cancellable: boolean;
  readonly micAsks: string | null;
}

type StartUpShown = FillingShown | { readonly kind: "ready"; readonly micAsks: string };

export function startUpShown(page: PageHeld, at: number): StartUpShown | null {
  return startUpOf(pageIn(page).place, at);
}

function startUpOf(place: Place, at: number): StartUpShown | null {
  switch (place.kind) {
    case "start":
    case "session_ended":
      return null;
    case "starting_up":
      return isInvited(place.invited) || isReopened(place.known) ? null : fillingOf(place, at);
    case "joining":
      return isInvited(place.invited) ? null : fillingOf(place, at);
    case "in_session":
      return !isInvited(place.invited) && isUnasked(place.recorder)
        ? { kind: "ready", micAsks: whereSoundGoes(place.ready.session.hosting) }
        : null;
  }
}

type Coming = PlaceOf<"starting_up" | "joining">;

function isReopened({ kind }: SessionKnown): boolean {
  switch (kind) {
    case "kept_key":
      return true;
    case "invite_link":
    case "start_tap":
    case "start_unanswered":
    case "yours":
    case "on_its_way":
      return false;
  }
}

function fillingOf(place: Coming, at: number): FillingShown {
  return {
    kind: "filling",
    ...progressOf(place, at),
    cancellable: cancellable(place),
    micAsks: isUnasked(place.recorder) ? whereSoundGoes(isHosts(place)) : null,
  };
}

function progressOf(place: Coming, at: number): Pick<FillingShown, "status" | "filled"> {
  switch (place.pace.kind) {
    case "reconnecting":
      return { status: "Connection lost. Reconnecting.", filled: FILLED_AT_MOST };
    case "untold":
      return { status: statusOf(place), filled: place.kind === "joining" ? FILLED_AT_MOST : 0 };
    case "on_pace":
      return { status: statusOf(place), filled: filledAt(place.pace, at) };
  }
}

function statusOf(place: Coming): string {
  switch (place.kind) {
    case "joining":
      return "Starting the session";
    case "starting_up": {
      const isUnheard = sessionTold(place.known) === null && isSilent(place.patience);
      return isUnheard ? "Trying to reach Voicewell" : STAGES[stageTold(place.known) ?? "renting"];
    }
  }
}

export const cancellable = (place: Coming): boolean => mayBeCancelled(place.pace) && isHosts(place);

function mayBeCancelled({ kind }: Pace): boolean {
  switch (kind) {
    case "on_pace":
      return true;
    case "untold":
    case "reconnecting":
      return false;
  }
}

export function isHosts(place: Coming): boolean {
  switch (place.kind) {
    case "starting_up":
      return isHosted(place.known);
    case "joining":
      return place.ready.session.hosting;
  }
}

export function isShownFilling(page: PageHeld): boolean {
  return startUpShown(page, 0)?.kind === "filling";
}

export function startWaitedOn(place: Place): boolean {
  return startUpOf(place, 0) !== null;
}

const STAGES: Readonly<Record<StartStage, string>> = {
  renting: "Finding a computer",
  setting_up: "Setting up the computer",
};
