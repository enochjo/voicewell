import { type ReactNode, useRef, useState } from "react";
import { conversationOn, namingShown } from "../core/conversation";
import { menuShown } from "../core/menu";
import type { Place, PlaceOf } from "../core/place";
import { startWaitedOn } from "../core/start_up";
import { useChanged } from "../look/hooks/changed";
import { useLastDrawn } from "../look/hooks/last_drawn";
import { useSent } from "../look/hooks/sent";
import { FOLDS, useKeptUntilGone } from "../look/motion";
import { usePage } from "../world/page_given";
import { Conversation } from "./conversation";
import { Ending } from "./ending";
import { followingOf } from "./following";
import { useFollowing } from "./hooks/following";
import { Invitation } from "./invitation";
import { Menu } from "./menu";
import { NamingCard } from "./naming_card";
import { Problems } from "./problems";
import { partIn } from "./session_parts";
import { useDimming, Veil } from "./veil";
import "./session.css";

export function Session({ place }: { readonly place: Exclude<Place, PlaceOf<"start">> }) {
  const { happened } = usePage();
  const session = useRef<HTMLElement>(null);
  const naming = namingShown(place);
  const menuOut = menuShown(place)?.out === true;
  const dimming = useDimming(naming !== null || menuOut);
  const [card, cardGone] = useKeptUntilGone(naming);
  const [menuOver, menuGone] = useKeptUntilGone(menuOut || null);
  const under = card !== null || menuOver !== null;
  const [sawItEnd] = useState(place.kind !== "session_ended");
  const waits = startWaitedOn(place);
  const conversation = waits ? null : conversationOn(place);
  const toTheEnd = useFollowing(followingOf, session, conversation !== null, under);
  return (
    <>
      <main className="session" ref={session} inert={under}>
        <Invitation place={place} />
        <BelowInvitation waits={waits}>
          {conversation === null ? null : (
            <Conversation
              conversation={conversation}
              circleTapped={
                place.kind === "in_session" ? (bubble) => happened({ kind: "circle_tapped", bubble }) : null
              }
            />
          )}
          {place.kind === "in_session" ? <Problems place={place} held={under} session={session} /> : null}
          {place.kind === "session_ended" && menuOver === null ? (
            <Ending place={place} session={session} comes={sawItEnd} toTheEnd={toTheEnd} />
          ) : null}
        </BelowInvitation>
      </main>
      <Veil
        shows={naming !== null || menuOut}
        tapped={() => happened(naming === null ? { kind: "menu_pulled", out: false } : { kind: "naming_shut" })}
        veil={dimming.veil}
      />
      <Menu place={place} under={card !== null} dimming={dimming} gone={menuGone} />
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
  const foldsUp = useLastDrawn(waits) && !waits;
  useSent(() => [[below.current, "top"]], foldsUp ? FOLDS : null);
  useChanged(below, { look: "opacity", ...FOLDS }, waits);
  return (
    <div className={waits ? "below-invitation waits" : "below-invitation"} ref={below}>
      {children}
    </div>
  );
}
