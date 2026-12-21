// The pieces the Phone page invites people with, wherever it offers the Invite link: its QR code, a Share link button
// and a Copy link button, alone in the menu and on the waiting card while the session starts. They only draw and open
// the phone's share sheet; the pure piece gives the link and words.
import { type CSSProperties, useLayoutEffect, useRef } from "react";
import { encode } from "uqr";
import { MainButton, QuietButton } from "./parts";
import { type WaitingShown, WORDS } from "./pure_piece";
import { tokenNumber } from "./token_values";

// The quiet space a phone's camera needs around a QR code to find its edges, in modules, as the QR code's standard
// (ISO/IEC 18004) asks; the code draws it itself, so it holds wherever the code is put.
const QUIET_MODULES = 4;

/**
 * `link` as a QR code a phone's camera scans, its squares in the ink colour with nothing between them or in the quiet
 * space around them, so the surface behind shows through; a blank square of the same size while there is no link yet.
 * It keeps to the left of its box.
 */
function QrCode({ link }: { readonly link: string | null }) {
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
      preserveAspectRatio="xMinYMid meet"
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
 * What invites people, on the waiting card and in the menu alike: the Invite link's QR code, then Share link and Copy
 * link, labelled `copyLabel`, which does `copy`. Before the link is known, a blank code, and grey buttons that can't be
 * tapped.
 */
export function InviteContent({
  link,
  copyLabel,
  copy,
}: {
  readonly link: string | null;
  readonly copyLabel: string;
  readonly copy: () => void;
}) {
  return (
    <div className="invite-content">
      <QrCode link={link} />
      <div className="button-pair">
        <QuietButton onClick={link === null ? null : () => share(link)}>{WORDS.shareLink}</QuietButton>
        <QuietButton onClick={link === null ? null : copy}>{copyLabel}</QuietButton>
      </div>
    </div>
  );
}

/**
 * The waiting card, centred on the page while the session starts: Invite people, the status beneath, then
 * InviteContent, its background filling as `waiting` says with stripes drifting across the filled part. Once ready, its
 * words fade, it shrinks in place into the main button, and the button's words fade in; tapping it does `tapped`.
 */
export function WaitingCard({
  waiting,
  link,
  copyLabel,
  copy,
  tapped,
}: {
  readonly waiting: WaitingShown;
  readonly link: string | null;
  readonly copyLabel: string;
  readonly copy: () => void;
  readonly tapped: () => void;
}) {
  const card = useRef<HTMLDivElement>(null);
  // How tall the card was last drawn filling, which it shrinks from once ready; 0 once it has, or if it never filled.
  const tall = useRef(0);
  // The status last shown, which fades with the rest of the card's words once ready.
  const status = useRef("");
  const ready = waiting.kind === "ready";
  if (waiting.kind === "filling") {
    status.current = waiting.status;
  }
  useLayoutEffect(() => {
    const drawn = card.current;
    if (drawn === null) {
      return;
    }
    if (!ready) {
      tall.current = drawn.offsetHeight;
      return;
    }
    if (tall.current === 0) {
      return;
    }
    drawn.animate([{ height: `${tall.current}px` }, { height: `${drawn.offsetHeight}px` }], {
      duration: tokenNumber(drawn, "--motion-morph"),
      delay: tokenNumber(drawn, "--motion-words"),
      easing: "ease",
      fill: "backwards",
    });
    tall.current = 0;
  });
  return (
    <div
      ref={card}
      className="waiting-card"
      data-ready={ready}
      // biome-ignore lint/style/noInlineStyles: only how far the card is filled, known as the page runs.
      style={{ "--filled": waiting.kind === "filling" ? waiting.filled : 1 } as CSSProperties}
    >
      <div className="waiting-content" inert={ready}>
        {/* The card's title has every surface's title look, with the status close under it. */}
        <header className="place-head">
          <h1 className="pop-up-title">{WORDS.invitePeople}</h1>
          {/* A new step's words fade in; the same words stay put as the card fills. */}
          <p className="waiting-status" key={status.current} aria-live="polite">
            {status.current}
          </p>
        </header>
        <InviteContent link={link} copyLabel={copyLabel} copy={copy} />
      </div>
      {waiting.kind === "ready" ? (
        <MainButton onClick={tapped}>
          <span>{waiting.button}</span>
        </MainButton>
      ) : null}
    </div>
  );
}
