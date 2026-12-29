import { type ReactNode, useRef } from "react";
import { coveredShown, sessionShown, type WaitsShown } from "../core/session";
import { useChanged } from "../look/hooks/changed";
import { useKeptUntilGone } from "../look/hooks/kept";
import { useTimedSince } from "../look/hooks/last_drawn";
import { useSent } from "../look/hooks/sent";
import { FOLDS } from "../look/motion";
import { usePage } from "../world/page_given";
import { Conversation } from "./conversation";
import { Ending } from "./ending";
import { followingOf } from "./following";
import { useComingUnless } from "./hooks/coming";
import { useFollowing } from "./hooks/following";
import { SessionMotionsGivenTo, useNewSessionMotions } from "./hooks/session_motions";
import { Invitation } from "./invitation";
import { Menu } from "./menu";
import { NamingCard } from "./naming_card";
import { Problems } from "./problems";
import { circleOf, partIn } from "./session_parts";
import { useDimming, Veil } from "./veil";
import "./session.css";

export function Session() {
  const { page, drawAgain } = usePage();
  const { naming, menuOut, conversation, underWay } = sessionShown(page);
  const covered = coveredShown(page);
  const problems = underWay?.problems ?? null;
  const ended = underWay === null;
  const session = useRef<HTMLElement>(null);
  const dimming = useDimming(covered);
  const { kept: card, gone: cardGone } = useKeptUntilGone(naming, drawAgain);
  const { kept: menuOver, gone: menuGone } = useKeptUntilGone(menuOut || null, drawAgain);
  const under = card !== null || menuOver !== null;
  const endingComes = useComingUnless(ended);
  const toTheEnd = useFollowing(followingOf, session, { conversing: conversation !== null, held: under });
  return (
    <SessionMotionsGivenTo value={useNewSessionMotions()}>
      <main className="session" ref={session} inert={under}>
        <Invitation />
        <BelowInvitation waits={underWay?.waits ?? null}>
          {conversation === null ? null : <Conversation conversation={conversation} />}
          {problems === null ? null : <Problems problems={problems} held={under} session={session} />}
          {ended && menuOver === null ? <Ending session={session} comes={endingComes} toTheEnd={toTheEnd} /> : null}
        </BelowInvitation>
      </main>
      <Veil shows={covered} veil={dimming.veil} />
      <Menu under={card !== null} dimming={dimming} gone={menuGone} />
      {card === null ? null : (
        <NamingCard
          open={naming !== null}
          said={card.said}
          name={card.name}
          remember={card.remember}
          circle={() => partIn(session.current, circleOf(card.bubble))}
          gone={cardGone}
        />
      )}
    </SessionMotionsGivenTo>
  );
}

function BelowInvitation({ waits, children }: { readonly waits: WaitsShown | null; readonly children: ReactNode }) {
  const below = useRef<HTMLDivElement>(null);
  const foldsUp = useTimedSince(waits, (waited) => (waited !== null && waits === null ? FOLDS : null));
  useSent(() => [{ part: below.current, line: "top", cuts: null }], foldsUp, null);
  useChanged(below, { look: "opacity", ...FOLDS, there: null }, waits !== null);
  return (
    <div className={waits === "alone" ? "below-invitation waits" : "below-invitation"} ref={below}>
      {children}
    </div>
  );
}
