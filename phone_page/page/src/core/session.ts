import {
  type ConversationShown,
  conversationOn,
  conversationShown,
  type NamingShown,
  namingShown,
} from "./conversation";
import { type PageHeld, pageIn } from "./held";
import { isCovered, menuIsOut } from "./menu";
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
  const { place, signIn } = pageIn(page);
  const inSession = place.kind === "in_session";
  const startWaits = startWaitedOn(place);
  const conversation = startWaits ? null : conversationOn(place);
  return {
    naming: namingShown(place),
    menuOut: menuIsOut(place),
    covered: isCovered(place),
    startWaits,
    conversation: conversation === null ? null : conversationShown(conversation),
    voicesNameable: inSession,
    problems: inSession ? problemsShown(place, signIn) : null,
    ended: place.kind === "session_ended",
  };
}
