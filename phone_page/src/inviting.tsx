// The pieces the Phone page invites people with, wherever it offers the Invite link: its QR code, a Share link button
// and a Copy link button, alone in the menu and on the waiting card while the session starts. They only draw; the pure
// piece gives the link and words.
import { type ReactNode, type RefObject, useLayoutEffect, useRef } from "react";
import { encode } from "uqr";
import { type Clock, useClock } from "./clock";
import { moved, type Timed, useCameIn, useChanged, useLooped, useMovedOnward } from "./motion";
import { MainButton, QuietButton } from "./parts";
import { type WaitingShown, WORDS } from "./pure_piece";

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

/**
 * What invites people, on the waiting card and in the menu: the Invite link's QR code, Share link doing `share` and Copy
 * link, labelled `copyLabel`, doing `copy`; before the link is known, a blank code and grey buttons.
 */
export function InviteContent({
  link,
  copyLabel,
  share,
  copy,
}: {
  readonly link: string | null;
  readonly copyLabel: string;
  readonly share: () => void;
  readonly copy: () => void;
}) {
  return (
    <div className="invite-content">
      <QrCode link={link} />
      <div className="button-pair">
        <QuietButton onClick={link === null ? null : share}>{WORDS.shareLink}</QuietButton>
        <QuietButton onClick={link === null ? null : copy}>{copyLabel}</QuietButton>
      </div>
    </div>
  );
}

// How the card's words and fill fade, out first as it turns into the button; and how it then turns, once they have.
const WORDS_FADE: Timed = { lasts: "--motion-words", waits: [], eases: "gently" };
const MORPHS: Timed = { lasts: "--motion-morph", waits: ["--motion-words"], eases: "gently" };
// How the button fades in where the card was under Reduce motion, which shrinks nothing.
const READY_FADES: Timed = { lasts: "--motion-ready-fade", waits: [], eases: "slowing" };
// A whole, in percent of a box's own size.
const PERCENT = 100;
// How the fill slides on each time it fills further, and how its stripes drift.
const FILLS: Timed = { lasts: "--motion-bar", waits: [], eases: "steady" };
const DRIFTS: Timed = { lasts: "--motion-stripes", waits: [], eases: "steady" };

/**
 * The waiting card, centred on the page while the session starts: Invite people, the status beneath, then
 * InviteContent, its background filling as `waiting` says with stripes drifting across the filled part. Once ready, its
 * words fade, it shrinks in place into the main button, and the button's words fade in; tapping it does `tapped`.
 */
export function WaitingCard({
  waiting,
  link,
  copyLabel,
  share,
  copy,
  tapped,
}: {
  readonly waiting: WaitingShown;
  readonly link: string | null;
  readonly copyLabel: string;
  readonly share: () => void;
  readonly copy: () => void;
  readonly tapped: () => void;
}) {
  const card = useRef<HTMLDivElement>(null);
  const cardLook = useRef<HTMLDivElement>(null);
  const buttonLook = useRef<HTMLDivElement>(null);
  const fill = useRef<HTMLDivElement>(null);
  const bar = useRef<HTMLDivElement>(null);
  const stripes = useRef<HTMLDivElement>(null);
  const drifting = useRef<HTMLDivElement>(null);
  const content = useRef<HTMLDivElement>(null);
  const clock = useClock();
  // Whether the card was last drawn filling, so it turns into the button once ready; not once it has, or if it never
  // filled.
  const wasFilling = useRef(false);
  // The status last shown, which fades with the rest of the card's words once ready.
  const status = useRef("");
  const ready = waiting.kind === "ready";
  if (waiting.kind === "filling") {
    status.current = waiting.status;
  }
  const filled = waiting.kind === "filling" ? waiting.filled : 1;
  useChanged(content, ["opacity"], WORDS_FADE, [ready]);
  useChanged(fill, ["opacity"], WORDS_FADE, [ready]);
  // The bar slides on as the card fills, and its stripes slide back as far, so they stay put on the card.
  useMovedOnward(bar, ["transform"], FILLS, [filled]);
  useMovedOnward(stripes, ["transform"], FILLS, [filled]);
  useLooped(drifting, [{ transform: "none" }, { transform: "translateX(var(--stripe-tile))" }], DRIFTS, !ready);
  useLayoutEffect(() => {
    const drawn = card.current;
    const from = cardLook.current;
    const to = buttonLook.current;
    if (drawn === null || from === null || to === null) {
      return;
    }
    if (!ready) {
      wasFilling.current = true;
      return;
    }
    if (!wasFilling.current) {
      return;
    }
    wasFilling.current = false;
    // The card's shape shrinks to the button's, fading, as the button's grows from the card's, coming in over it.
    const tall = from.offsetHeight;
    const short = to.offsetHeight;
    heightTurned(clock, from, tall, short);
    heightTurned(clock, to, tall, short);
    void moved(clock, from, [{ opacity: 1 }, { opacity: 0 }], MORPHS);
    void moved(clock, to, [{ opacity: 0 }, { opacity: 1 }], MORPHS);
    // Under Reduce motion nothing shrinks: the button simply fades in where the card was.
    void moved(clock, drawn, [{ opacity: 0 }, { opacity: getComputedStyle(drawn).opacity }], READY_FADES);
  });
  return (
    <div ref={card} className="waiting-card" data-ready={ready}>
      <Shape className="waiting-look card-look" drawn={cardLook} />
      <div className="waiting-fill" ref={fill}>
        {/* biome-ignore lint/style/noInlineStyles: only how far the card is filled, known as the page runs. */}
        <div className="waiting-bar" ref={bar} style={{ transform: `translateX(${(filled - 1) * PERCENT}%)` }}>
          <div
            className="waiting-stripes"
            ref={stripes}
            // biome-ignore lint/style/noInlineStyles: as far back, so the stripes stay put on the card.
            style={{ transform: `translateX(${(1 - filled) * PERCENT}%)` }}
          >
            <div className="waiting-drift" ref={drifting} />
          </div>
        </div>
      </div>
      <Shape className="waiting-look button-look" drawn={buttonLook} />
      <div className="waiting-content" inert={ready} ref={content}>
        {/* The card's title has every surface's title look, with the status close under it. */}
        <header className="place-head">
          <h1 className="pop-up-title">{WORDS.invitePeople}</h1>
          {/* A new step's words fade in; the same words stay put as the card fills. */}
          <Status key={status.current}>{status.current}</Status>
        </header>
        <InviteContent link={link} copyLabel={copyLabel} share={share} copy={copy} />
      </div>
      {waiting.kind === "ready" ? (
        <MainButton onClick={tapped}>
          <ButtonWords>{waiting.button}</ButtonWords>
        </MainButton>
      ) : null}
    </div>
  );
}

// A rounded surface drawn as its top, its middle and its bottom, so it can shrink or grow in height, its corners kept.
function Shape({ className, drawn }: { readonly className: string; readonly drawn: RefObject<HTMLDivElement | null> }) {
  return (
    <div className={className} ref={drawn} aria-hidden="true">
      <div className="shape-top" />
      <div className="shape-middle" />
      <div className="shape-bottom" />
    </div>
  );
}

// Moves `shape`, a Shape, from showing `from` CSS pixels tall to showing `to`, about its middle, as MORPHS says: its top
// and bottom slide, and its middle stretches between them, gone once they meet.
function heightTurned(clock: Clock, shape: HTMLElement, from: number, to: number): void {
  const [top, middle, bottom] = [...shape.children] as HTMLElement[];
  if (top === undefined || middle === undefined || bottom === undefined) {
    throw new Error("A Shape is drawn as its top, its middle and its bottom");
  }
  const drawn = shape.offsetHeight;
  const ends = drawn - middle.offsetHeight;
  const slid = (tall: number) => (drawn - tall) / 2;
  const stretched = (tall: number) => Math.max(tall - ends, 0) / middle.offsetHeight;
  // Where the ends meet on the way, the middle is gone from then on.
  const meet = (from - ends) / (from - to);
  const middleFrames = [{ transform: `scaleY(${stretched(from)})`, offset: 0 }];
  if (meet > 0 && meet < 1) {
    middleFrames.push({ transform: "scaleY(0)", offset: meet });
  }
  middleFrames.push({ transform: `scaleY(${stretched(to)})`, offset: 1 });
  void moved(
    clock,
    top,
    [{ transform: `translateY(${slid(from)}px)` }, { transform: `translateY(${slid(to)}px)` }],
    MORPHS,
  );
  void moved(
    clock,
    bottom,
    [{ transform: `translateY(${-slid(from)}px)` }, { transform: `translateY(${-slid(to)}px)` }],
    MORPHS,
  );
  void moved(clock, middle, middleFrames, MORPHS);
}

// How new words fade in.
const WORDS_IN: Timed = { lasts: "--motion-words", waits: [], eases: "slowing" };

// The card's status, fading in as it is first shown.
function Status({ children }: { readonly children: ReactNode }) {
  const shown = useRef<HTMLParagraphElement>(null);
  useCameIn(shown, { opacity: 0 }, WORDS_IN);
  return (
    <p className="waiting-status" ref={shown} aria-live="polite">
      {children}
    </p>
  );
}

// The button's words, fading in once the card has turned into the button.
function ButtonWords({ children }: { readonly children: ReactNode }) {
  const shown = useRef<HTMLSpanElement>(null);
  useCameIn(shown, { opacity: 0 }, { ...WORDS_IN, waits: ["--motion-words", "--motion-morph"] });
  return <span ref={shown}>{children}</span>;
}
