import { memo, useRef } from "react";
import { encode } from "uqr";
import type { PageHeld } from "../core/held";
import { inviteShown } from "../core/invitation";
import { useChanged } from "../look/hooks/changed";
import { STANDING } from "../look/hooks/looks";
import { timed } from "../look/motion";
import { QuietButton } from "../parts/parts";
import { usePage } from "../world/page_given";
import { VoicewellsBubble } from "./message";
import { markedAs } from "./session_parts";
import { StartUp } from "./start_up";
import "./invitation.css";

export function Invitation() {
  const { world, page } = usePage();
  if (inviteShown(page, world.opening.address) === null) {
    return null;
  }
  return (
    <div {...markedAs("invitation")}>
      <VoicewellsBubble comes={STANDING}>
        Invite people to join
        <InviteLink page={page} />
        <StartUp />
      </VoicewellsBubble>
    </div>
  );
}

const GREYS = timed("--motion-over", "--ease-gently");

export function InviteLink({ page }: { readonly page: PageHeld }) {
  const { happened, world } = usePage();
  const shown = inviteShown(page, world.opening.address);
  const over = shown?.kind === "over";
  const drawn = useRef<HTMLDivElement>(null);
  useChanged(drawn, { look: "opacity", ...GREYS, there: null }, over);
  if (shown === null) {
    return null;
  }
  const { link, copyLabel } = shown;
  const sends = over ? null : link;
  const shares = sends === null ? null : () => happened({ kind: "share_link_tapped", link: sends });
  const copies = sends === null ? null : () => happened({ kind: "copy_link_tapped", link: sends });
  return (
    <div className={over ? "invite-link over" : "invite-link"} inert={over} ref={drawn}>
      <QrCode link={link} />
      <div className="invite-link-buttons">
        <QuietButton onClick={shares}>Share link</QuietButton>
        <QuietButton onClick={copies}>{copyLabel}</QuietButton>
      </div>
    </div>
  );
}

const QUIET_MODULES = 4;

const QrCode = memo(function QrCodeDrawn({ link }: { readonly link: string | null }) {
  const code = link === null ? null : encode(link, { border: QUIET_MODULES });
  return (
    <svg
      role="img"
      aria-label="QR code of the Invite link"
      className="qr"
      viewBox={code === null ? undefined : `0 0 ${code.size} ${code.size}`}
      shapeRendering="crispEdges"
    >
      {code === null ? null : (
        <path d={code.data.flatMap((row, y) => row.flatMap((on, x) => (on ? [`M${x} ${y}h1v1h-1z`] : []))).join("")} />
      )}
    </svg>
  );
});
