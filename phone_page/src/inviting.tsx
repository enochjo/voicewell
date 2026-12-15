// The pieces the Phone page invites people with, wherever it offers the Invite link: its QR code, a Share link button
// and a Copy link button. They only draw and open the phone's share sheet; the pure piece gives the link and words.
import type { CSSProperties } from "react";
import { encode } from "uqr";

/** `link` as a QR code a phone's camera scans, `size` CSS pixels square, black on white with its quiet margin. */
export function QrCode({ link, size }: { readonly link: string; readonly size: number }) {
  const { data, size: cells } = encode(link, { border: 2 });
  // One path of a 1×1 square per dark cell, so the code draws as one shape with no seams between cells.
  const dark = data.flatMap((row, y) => row.flatMap((on, x) => (on ? [`M${x} ${y}h1v1h-1z`] : []))).join("");
  return (
    <svg
      role="img"
      aria-label="QR code of the Invite link"
      width={size}
      height={size}
      viewBox={`0 0 ${cells} ${cells}`}
      shapeRendering="crispEdges"
      style={{ background: "#fff", borderRadius: 8, flexShrink: 0 }}
    >
      <path d={dark} fill="#000" />
    </svg>
  );
}

/** A capsule button that opens the phone's own share sheet with `link`, to send it by Messages, AirDrop and so on. */
export function ShareLinkButton({ link, style }: { readonly link: string; readonly style?: CSSProperties }) {
  return (
    <button type="button" onClick={() => share(link)} style={{ ...FILLED_CAPSULE, ...style }}>
      Share link
    </button>
  );
}

// Opens the share sheet with `link`. The person closing the sheet without sharing is no failure, so nothing follows.
function share(link: string): void {
  navigator.share({ url: link }).catch(() => undefined);
}

/** A capsule button saying `label`, tapped to copy the Invite link, as `copy` does. */
export function CopyLinkButton({
  label,
  copy,
  style,
}: {
  readonly label: string;
  readonly copy: () => void;
  readonly style?: CSSProperties;
}) {
  return (
    <button type="button" onClick={copy} style={{ ...PLAIN_CAPSULE, ...style }}>
      {label}
    </button>
  );
}

/** The Phone page's one accent colour, Apple's own blue. */
export const ACCENT = "#007aff";

/** The look every capsule button the Phone page fills with its accent colour shares, as Apple's own apps draw them. */
export const FILLED_CAPSULE: CSSProperties = {
  border: "none",
  borderRadius: 999,
  padding: "0.45em 1em",
  fontSize: "0.9em",
  fontWeight: 600,
  background: ACCENT,
  color: "#fff",
};

/** The look every capsule button the Phone page draws in grey, beside a filled one, shares. */
export const PLAIN_CAPSULE: CSSProperties = {
  ...FILLED_CAPSULE,
  background: "rgba(118,118,128,0.12)",
  color: ACCENT,
};
