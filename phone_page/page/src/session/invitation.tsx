import { memo, useRef } from "react";
import { encode } from "uqr";
import { inviteShown } from "../core/invitation";
import type { Place } from "../core/place";
import { useChanged } from "../look/hooks/changed";
import { timed } from "../look/motion";
import { QuietButton } from "../parts/parts";
import { usePage } from "../world/page_given";
import { VoicewellsBubble } from "./message";
import { markedAs } from "./session_parts";
import { StartUp } from "./start_up";
import "./invitation.css";

export function Invitation({ place }: { readonly place: Place }) {
  const { world } = usePage();
  if (!inviteShown(place, world.opening.address).stands) {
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

const GREYS = timed("--motion-over", "gently");

export function InviteLink({ place }: { readonly place: Place }) {
  const { happened, world } = usePage();
  const { link, over, sends, copyLabel } = inviteShown(place, world.opening.address);
  const drawn = useRef<HTMLDivElement>(null);
  useChanged(drawn, { look: "opacity", ...GREYS }, over);
  const tapped = (kind: "share_link_tapped" | "copy_link_tapped") =>
    sends === null ? null : () => happened({ kind, link: sends });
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

const QUIET_MODULES = 4;

const QrCode = memo(function QrCodeDrawn({ link }: { readonly link: string | null }) {
  const { data, size: cells } = encode(link ?? "", { border: QUIET_MODULES });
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
