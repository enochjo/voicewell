// Where the Phone page stands: each Place at each of its steps, joined from what each part of the page keeps.
import type { YourSession } from "../world/front_desk_asks";
import type { ConversationPart } from "./conversation";
import type { Ended } from "./ending";
import type { Invited, Joining, StartingUp } from "./joining";
import type { Membership } from "./membership";
import type { MenuPart } from "./menu";
import type { RecorderPart } from "./mic";
import type { AtStart } from "./start";

/** @public
 * What the page shows, with what it keeps to do next. Of the glossary's three Places, Start is `start`. You're invited is
 * any place that is `invited`, once told its session. The session is the rest.
 */
export type Place = AtStart | StartingUp | Joining | InSession | Ended;

/** @public The places of kind `Kind`, with what each of those keeps. */
export type PlaceOf<Kind extends Place["kind"]> = Extract<Place, { readonly kind: Kind }>;

/** What a page keeps of its session, from the first ask about it until the session ends. */
export interface OfSession {
  // What gets the page into the session, now and again: the Host key, or the Guests'.
  readonly key: string;
  readonly session: YourSession;
  // The language its person reads in, null until one is chosen.
  readonly speaks: string | null;
  // You're invited, on a Guest's page yet to tap Join session.
  readonly invited: Invited | null;
  // Whether its Invite link was copied just now.
  readonly copied: boolean;
}

interface InSession extends OfSession {
  readonly kind: "in_session";
  // Its Session address, and what starts each Recording there.
  readonly address: string;
  readonly audioKey: string;
  // How many Phones are in it, 0 until told.
  readonly here: number;
  readonly conversation: ConversationPart;
  readonly menu: MenuPart;
  readonly recorder: RecorderPart;
  // Whether the Host's Credits are low; a Guest's page is never told.
  readonly creditsLow: boolean;
  // Null on the Host's page.
  readonly membership: Membership | null;
}

/** Whether the page has joined: the Host's as it is let in, a Guest's by its tap on Join session. */
export function hasJoined({ session, recorder }: PlaceOf<"in_session">): boolean {
  return session.hosting || recorder.kind !== "waiting";
}
