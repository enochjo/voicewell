import {
  type ConversationShown,
  conversationOn,
  conversationShown,
  type NamingShown,
  namingShown,
} from "./conversation";
import { type PageHeld, pageIn } from "./held";
import { isCovered, menuIsOut } from "./menu";
import { type Place, sessionOn } from "./place";
import { type ProblemShown, problemsShown } from "./problems";
import { startWaitedOn } from "./start_up";

interface SessionShown {
  readonly naming: NamingShown | null;
  readonly menuOut: boolean;
  readonly covered: boolean;
  readonly startWaits: boolean;
  readonly conversation: ConversationShown | null;
  readonly voicesNameable: boolean;
  readonly problems: readonly ProblemShown[] | null;
  readonly ended: boolean;
}

export function sessionShown(page: PageHeld): SessionShown {
  const { place } = pageIn(page);
  const inSession = sessionOn(place);
  const startWaits = startWaitedOn(place);
  const conversation = startWaits ? null : conversationOn(place);
  return {
    naming: namingShown(place),
    menuOut: menuIsOut(place),
    covered: isCovered(place),
    startWaits,
    conversation: conversation === null ? null : conversationShown(conversation),
    voicesNameable: inSession !== null,
    problems: inSession === null ? null : problemsShown(inSession),
    ended: hasEnded(place),
  };
}

function hasEnded({ kind }: Place): boolean {
  switch (kind) {
    case "session_ended":
      return true;
    case "start":
    case "starting_up":
    case "joining":
    case "in_session":
      return false;
  }
}
