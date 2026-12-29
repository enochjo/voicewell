import {
  type ConversationShown,
  conversationOn,
  conversationShown,
  type NamingShown,
  namingShown,
} from "./conversation";
import { type PageHeld, pageIn } from "./held";
import { menuIsOut } from "./menu";
import type { Place } from "./place";
import { type ProblemShown, problemsShown } from "./problems";
import { startWaitedOn } from "./start_up";

interface UnderWayShown {
  readonly waits: boolean;
  readonly problems: readonly ProblemShown[] | null;
}

interface SessionShown {
  readonly naming: NamingShown | null;
  readonly menuOut: boolean;
  readonly conversation: ConversationShown | null;
  readonly underWay: UnderWayShown | null;
}

export function sessionShown(page: PageHeld): SessionShown {
  const { place } = pageIn(page);
  const conversation = startWaitedOn(place) ? null : conversationOn(place);
  return {
    naming: namingShown(place),
    menuOut: menuIsOut(place),
    conversation: conversation === null ? null : conversationShown(conversation),
    underWay: underWayAt(place),
  };
}

export function coveredShown(page: PageHeld): boolean {
  const { place } = pageIn(page);
  return menuIsOut(place) || namingShown(place) !== null;
}

function underWayAt(place: Place): UnderWayShown | null {
  const waits = startWaitedOn(place);
  switch (place.kind) {
    case "session_ended":
      return null;
    case "in_session":
      return { waits, problems: problemsShown(place) };
    case "start":
    case "starting_up":
    case "joining":
      return { waits, problems: null };
  }
}
