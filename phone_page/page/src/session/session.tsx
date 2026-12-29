import { type ReactNode, useRef } from "react";
import { sessionShown } from "../core/session";
import { useChanged } from "../look/hooks/changed";
import { useKeptUntilGone } from "../look/hooks/kept";
import { useLastDrawn } from "../look/hooks/last_drawn";
import { useSent } from "../look/hooks/sent";
import { FOLDS } from "../look/motion";
import { usePage } from "../world/page_given";
import { Conversation } from "./conversation";
import { Ending } from "./ending";
import { followingOf } from "./following";
import { useFirstDrawn } from "./hooks/first_drawn";
import { useFollowing } from "./hooks/following";
import { SessionMotionsGivenTo, useNewSessionMotions } from "./hooks/session_motions";
import { Invitation } from "./invitation";
import { Menu } from "./menu";
import { NamingCard } from "./naming_card";
import { Problems } from "./problems";
import { partIn } from "./session_parts";
import { useDimming, Veil } from "./veil";
import "./session.css";

export function Session() {
  const { happened, page, drawAgain } = usePage();
  const { naming, menuOut, covered, startWaits, conversation, voicesNameable, problems, ended } = sessionShown(page);
  const session = useRef<HTMLElement>(null);
  const dimming = useDimming(covered);
  const [card, cardGone] = useKeptUntilGone(naming, drawAgain);
  const [menuOver, menuGone] = useKeptUntilGone(menuOut || null, drawAgain);
  const under = card !== null || menuOver !== null;
  const sawItEnd = useFirstDrawn(!ended);
  const toTheEnd = useFollowing(followingOf, session, { conversing: conversation !== null, held: under });
  return (
    <SessionMotionsGivenTo value={useNewSessionMotions()}>
      <main className="session" ref={session} inert={under}>
        <Invitation />
        <BelowInvitation waits={startWaits}>
          {conversation === null ? null : (
            <Conversation
              conversation={conversation}
              bubbleTapped={(bubble) => happened({ kind: "bubble_tapped", bubble })}
              circleTapped={voicesNameable ? (bubble) => happened({ kind: "circle_tapped", bubble }) : null}
            />
          )}
          {problems === null ? null : <Problems problems={problems} held={under} session={session} />}
          {ended && menuOver === null ? <Ending session={session} comes={sawItEnd} toTheEnd={toTheEnd} /> : null}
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
          circle={() => (session.current === null ? null : partIn(session.current, `circle ${card.bubble}`))}
          gone={cardGone}
        />
      )}
    </SessionMotionsGivenTo>
  );
}

function BelowInvitation({ waits, children }: { readonly waits: boolean; readonly children: ReactNode }) {
  const below = useRef<HTMLDivElement>(null);
  const foldsUp = useLastDrawn(waits) && !waits;
  useSent(() => [{ part: below.current, line: "top", cuts: null }], foldsUp ? FOLDS : null, null);
  useChanged(below, { look: "opacity", ...FOLDS, there: null }, waits);
  return (
    <div className={waits ? "below-invitation waits" : "below-invitation"} ref={below}>
      {children}
    </div>
  );
}
