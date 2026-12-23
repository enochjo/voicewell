// The session, from the tap that starts it until after its end: one conversation down the page. Voicewell speaks in it
// first, last, and about whatever is wrong.
import { type ReactNode, useLayoutEffect, useRef, useState } from "react";
import { FOLDS, useChanged, useKeptUntilGone, useSent } from "../look/motion";
import { conversationOn, namingShown } from "../pure_piece/conversation";
import { menuShown } from "../pure_piece/menu";
import type { Place, PlaceOf } from "../pure_piece/place";
import { startWaitedOn } from "../pure_piece/start_up";
import { usePage } from "../world/page_given";
import { Conversation } from "./conversation";
import { Ending } from "./ending";
import { useFollowing } from "./following";
import { Invitation } from "./invitation";
import { Menu } from "./menu";
import { NamingCard } from "./naming_card";
import { Problems } from "./problems";
import { partIn } from "./session_parts";
import { type Dimming, Veil } from "./veil";
import "./session.css";

/** The session on `place`. */
export function Session({ place }: { readonly place: Exclude<Place, PlaceOf<"start">> }) {
  const { happened } = usePage();
  const session = useRef<HTMLElement>(null);
  const veil = useRef<Dimming>(null);
  const naming = namingShown(place);
  const menuOut = menuShown(place)?.out === true;
  // Each lies over the page until it has gone back where it came from.
  const [card, cardGone] = useKeptUntilGone(naming);
  const [menuOver, menuGone] = useKeptUntilGone(menuOut || null);
  const under = card !== null || menuOver !== null;
  // A page first drawn with its session over shows its end as it stands.
  const [sawItEnd] = useState(place.kind !== "session_ended");
  const waits = startWaitedOn(place);
  const conversation = waits ? null : conversationOn(place);
  const toTheEnd = useFollowing(session, conversation !== null, under);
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
          {/* Said once the Menu is out of the way. */}
          {place.kind === "session_ended" && menuOver === null ? (
            <Ending place={place} session={session} comes={sawItEnd} toTheEnd={toTheEnd} />
          ) : null}
        </BelowInvitation>
      </main>
      <Veil
        shows={naming !== null || menuOut}
        tapped={() => happened(naming === null ? { kind: "menu_pulled", out: false } : { kind: "naming_shut" })}
        dimming={veil}
      />
      <Menu place={place} under={card !== null} veil={veil} gone={menuGone} />
      {card === null ? null : (
        <NamingCard
          open={naming !== null}
          said={card.said}
          name={card.name}
          circle={() => (session.current === null ? null : partIn(session.current, `circle ${card.bubble}`))}
          gone={cardGone}
        />
      )}
    </>
  );
}

// The rest of the session. As the start stops being waited on, it fades in where there was nothing, and comes up with the
// start-up folding away over it.
function BelowInvitation({ waits, children }: { readonly waits: boolean; readonly children: ReactNode }) {
  const below = useRef<HTMLDivElement>(null);
  const waited = useRef(waits);
  const foldsUp = waited.current && !waits;
  useLayoutEffect(() => {
    waited.current = waits;
  });
  useSent(() => [[below.current, "top"]], foldsUp ? FOLDS : null);
  useChanged(below, "opacity", FOLDS, [waits]);
  return (
    <div className={waits ? "below-invitation waits" : "below-invitation"} ref={below}>
      {children}
    </div>
  );
}
