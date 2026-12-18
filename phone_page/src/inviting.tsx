// The pieces the Phone page invites people with, wherever it offers the Invite link: its QR code, a Share link button
// and a Copy link button. They only draw and open the phone's share sheet; the pure piece gives the link and words.
import { encode } from "uqr";
import { INVITE_BUBBLE } from "./pure_piece";

/** `link` as a QR code a phone's camera scans, sized `in` the Invite Bubble or the menu, black on white. */
export function QrCode({ link, in: place }: { readonly link: string; readonly in: "bubble" | "menu" }) {
  const { data, size: cells } = encode(link, { border: 2 });
  // One path of a 1×1 square per dark cell, so the code draws as one shape with no seams between cells.
  const dark = data.flatMap((row, y) => row.flatMap((on, x) => (on ? [`M${x} ${y}h1v1h-1z`] : []))).join("");
  return (
    <svg
      role="img"
      aria-label="QR code of the Invite link"
      className={`qr in-${place}`}
      viewBox={`0 0 ${cells} ${cells}`}
      shapeRendering="crispEdges"
    >
      <path d={dark} />
    </svg>
  );
}

/** A capsule button filled with the accent colour, opening the phone's share sheet with `link`, wider in the menu. */
export function ShareLinkButton({ link, in: place }: { readonly link: string; readonly in: "bubble" | "menu" }) {
  return (
    <button type="button" onClick={() => share(link)} className={place === "menu" ? "capsule wide" : "capsule"}>
      Share link
    </button>
  );
}

// Opens the share sheet with `link`. The person closing the sheet without sharing is no failure, so nothing follows.
function share(link: string): void {
  navigator.share({ url: link }).catch(() => undefined);
}

/** A plain capsule button, as wide as its row, saying `label`, tapped to copy the Invite link, as `copy` does. */
export function CopyLinkButton({ label, copy }: { readonly label: string; readonly copy: () => void }) {
  return (
    <button type="button" onClick={copy} className="capsule plain wide">
      {label}
    </button>
  );
}

/** The Host's first Bubble: the Invite link's QR code and Share link, scrolling away like any other; none for a null `link`, as on a Guest's page. */
export function InviteBubble({ link }: { readonly link: string | null }) {
  if (link === null) {
    return null;
  }
  return (
    <div className="invite-bubble">
      <QrCode link={link} in="bubble" />
      <div className="invite-words">
        <div className="strong">{INVITE_BUBBLE.title}</div>
        <p className="invite-hint">{INVITE_BUBBLE.hint}</p>
        <ShareLinkButton link={link} in="bubble" />
        <p className="invite-note">{INVITE_BUBBLE.note}</p>
      </div>
    </div>
  );
}
