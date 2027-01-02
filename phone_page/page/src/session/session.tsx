import { type ReactNode, useRef } from "react";
import { timeShown } from "../account/receipt";
import { endedShown } from "../core/ending";
import { sessionShown } from "../core/session";
import { useAtFirst } from "../look/hooks/at_first";
import { useChanged } from "../look/hooks/changed";
import { useKeptUntilGone } from "../look/hooks/kept_until_gone";
import { FOLDS } from "../look/motion";
import { usePage } from "../world/page_given";
import { Conversation } from "./conversation";
import { Ending } from "./ending";
import { followingOf } from "./following/following";
import { useFollowing } from "./hooks/following";
import { Invitation } from "./invitation";
import { Latest } from "./latest";
import { Menu } from "./menu";
import { NamingCard } from "./naming_card";
import { Problems } from "./problems";
import { partIn, rowsOf } from "./session_parts";
import { useDimming, Veil } from "./veil";
import "./session.css";

export function Session() {
  const { happened, page, world } = usePage();
  const { naming, menuOut, covered, startWaits, conversation, voicesNameable, problems } = sessionShown(page);
  const ended = endedShown(page, timeShown(world));
  const session = useRef<HTMLElement>(null);
  const dimming = useDimming(covered);
  const [card, cardGone] = useKeptUntilGone(naming);
  const [menuOver, menuGone] = useKeptUntilGone(menuOut || null);
  const under = card !== null || menuOver !== null;
  const sawItEnd = useAtFirst(ended === null);
  const { isPaused, goesToLatest } = useFollowing(followingOf, session, under);
  return (
    <>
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
          {problems === null ? null : <Problems problems={problems} held={under} />}
          {ended !== null && menuOver === null ? <Ending shown={ended} comes={sawItEnd} /> : null}
        </BelowInvitation>
      </main>
      <Latest
        shows={isPaused}
        under={under}
        newest={() => (session.current === null ? undefined : rowsOf(session.current).at(-1))}
        tapped={goesToLatest}
      />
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
    </>
  );
}

function BelowInvitation({ waits, children }: { readonly waits: boolean; readonly children: ReactNode }) {
  const below = useRef<HTMLDivElement>(null);
  useChanged(below, { look: "opacity", ...FOLDS, there: null }, waits);
  return (
    <div className={waits ? "below-invitation waits" : "below-invitation"} ref={below}>
      {children}
    </div>
  );
}
