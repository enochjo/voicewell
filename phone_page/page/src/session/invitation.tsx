// Voicewell's first Bubble: the Invite link, and how the start is going until the session is joined.
import { memo, useRef } from "react";
import { encode } from "uqr";
import { inviteShown } from "../core/invitation";
import type { Place } from "../core/place";
import { startWaitedOn } from "../core/start_up";
import { type Timed, useChanged } from "../look/motion";
import { QuietButton } from "../parts/parts";
import { usePage } from "../world/page_given";
import { VoicewellsBubble } from "./message";
import { markedAs } from "./session_parts";
import { StartUp } from "./start_up";
import "./invitation.css";

/** The invitation on `place`. Nothing where there is neither a link to give nor a start to wait on. */
export function Invitation({ place }: { readonly place: Place }) {
  const { world } = usePage();
  if (inviteShown(place, world.opening.address).link === null && !startWaitedOn(place)) {
    return null;
  }
  return (
    <div {...markedAs("invitation")}>
      <VoicewellsBubble rises={false}>
        Invite people to join
        <InviteLink place={place} />
        <StartUp place={place} />
      </VoicewellsBubble>
    </div>
  );
}

const GREYS: Timed = { lasts: "--motion-over", eases: "gently" };

/** The Invite link of the session on `place`: its QR code, Share link and Copy link. Before the link is known the code is
 * blank and the buttons grey. Once the session is over, all of it is greyed out. */
export function InviteLink({ place }: { readonly place: Place }) {
  const { happened, world } = usePage();
  const { link, over, copyLabel } = inviteShown(place, world.opening.address);
  const drawn = useRef<HTMLDivElement>(null);
  useChanged(drawn, "opacity", GREYS, [over]);
  const tapped = (kind: "share_link_tapped" | "copy_link_tapped") =>
    link === null || over ? null : () => happened({ kind, link });
  return (
    <div className={over ? "invite-link over" : "invite-link"} inert={over} ref={drawn}>
      <QrCode link={link} />
      <div className="invite-link-buttons">
        <QuietButton onClick={tapped("share_link_tapped")}>Share link</QuietButton>
        <QuietButton onClick={tapped("copy_link_tapped")}>{copyLabel}</QuietButton>
      </div>
    </div>
  );
}

// The empty space, in modules, a camera needs around a QR code to find its edges, as its standard (ISO/IEC 18004) asks.
const QUIET_MODULES = 4;

// `link` as a QR code, or a blank square of the same size while that is null. Kept, as working one out takes about a
// millisecond, and the page is drawn anew at each stretch of sound its mic hears.
const QrCode = memo(function QrCode({ link }: { readonly link: string | null }) {
  const { data, size: cells } = encode(link ?? "", { border: QUIET_MODULES });
  // One path of a 1×1 square per dark cell, so the code draws as one shape with no seams between cells.
  const dark =
    link === null ? "" : data.flatMap((row, y) => row.flatMap((on, x) => (on ? [`M${x} ${y}h1v1h-1z`] : []))).join("");
  return (
    <svg
      role="img"
      aria-label="QR code of the Invite link"
      className="qr"
      viewBox={`0 0 ${cells} ${cells}`}
      shapeRendering="crispEdges"
    >
      <path d={dark} />
    </svg>
  );
});
