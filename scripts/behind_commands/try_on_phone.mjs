import { renderUnicodeCompact } from "uqr";
import { createServer } from "vite";

// Serves the try page to the local network until stopped, reloading it on every edit, and prints where to open it,
// with the address as a QR code. Plain JavaScript: the Phone page's type check knows only the browser's names.
const server = await createServer({
  configFile: "vite.try.config.ts",
  server: { host: true },
  // The served page's own entry, from the page's folder; the build's input is named from the repository's root.
  optimizeDeps: { entries: ["try.html"] },
  logLevel: "warn",
});
await server.listen();
// A home Wi-Fi hands out private addresses; a VPN's, such as Tailscale's 100.x, a phone on the Wi-Fi can't reach.
const onWifi = (server.resolvedUrls?.network ?? []).find((url) =>
  /^http:\/\/(10|192\.168|172\.(1[6-9]|2\d|3[01]))\./.test(url),
);
if (onWifi === undefined) {
  throw new Error("The Mac is on no Wi-Fi a phone could reach it through; join the one the phone is on");
}
const tryPage = new URL("try.html", onWifi).href;
// Light modules on dark, whatever the terminal's colours, so a phone's camera reads the code.
const lightOnDark = (line) => `\x1b[97;40m${line}\x1b[0m`;
console.log(renderUnicodeCompact(tryPage, { border: 2 }).split("\n").map(lightOnDark).join("\n"));
console.log(`\nOn a phone on the same Wi-Fi, scan the code or open ${tryPage}, then pick a Screen. Ctrl-C stops it.`);
