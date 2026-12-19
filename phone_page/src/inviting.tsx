// The pieces the Phone page invites people with, wherever it offers the Invite link: its QR code, a Share link button
// and a Copy link button. They only draw and open the phone's share sheet; the pure piece gives the link and words.
import { encode } from "uqr";
import { Calm, QuietButton } from "./parts";
import { INVITE_CARD, WORDS } from "./pure_piece";
import { FeedItem } from "./session_view";

/** `link` as a QR code a phone's camera scans, black on white. */
function QrCode({ link }: { readonly link: string }) {
  const { data, size: cells } = encode(link, { border: 2 });
  // One path of a 1×1 square per dark cell, so the code draws as one shape with no seams between cells.
  const dark = data.flatMap((row, y) => row.flatMap((on, x) => (on ? [`M${x} ${y}h1v1h-1z`] : []))).join("");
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
}

/** Opens the share sheet with `link`. The person closing the sheet without sharing is no failure, so nothing follows. */
function share(link: string): void {
  navigator.share({ url: link }).catch(() => undefined);
}

/**
 * What invites people, in the Invite card and the menu alike: the Invite link's QR code, one hint, then Share link and
 * Copy link, labelled `copyLabel`, which does `copy`.
 */
export function InviteContent({
  link,
  copyLabel,
  copy,
}: {
  readonly link: string;
  readonly copyLabel: string;
  readonly copy: () => void;
}) {
  return (
    <>
      <QrCode link={link} />
      <Calm>{INVITE_CARD.hint}</Calm>
      <div className="button-pair">
        <QuietButton onClick={() => share(link)}>{WORDS.shareLink}</QuietButton>
        <QuietButton onClick={copy}>{copyLabel}</QuietButton>
      </div>
    </>
  );
}

/**
 * The Invite card, the Host's first item in the feed, in the Bubble column with Voicewell's grey V as its mark: what it
 * is, then InviteContent. None for a null `link`, as on a Guest's page.
 */
export function InviteCard({
  link,
  copyLabel,
  copy,
}: {
  readonly link: string | null;
  readonly copyLabel: string;
  readonly copy: () => void;
}) {
  if (link === null) {
    return null;
  }
  return (
    <FeedItem mark={<span className="mark">V</span>}>
      <div className="invite-card">
        <div className="invite-card-title">{INVITE_CARD.title}</div>
        <InviteContent link={link} copyLabel={copyLabel} copy={copy} />
      </div>
    </FeedItem>
  );
}
