// The Drawing's files: each picture and Motion report written under a name the shell needs no quotes for, and the
// index, phone_page/shots/index.json, listing them with the tree drawn, the Screens, and each phase's seconds.

import { createHash } from "node:crypto";
import { mkdir, rm, writeFile } from "node:fs/promises";
import { env } from "node:process";

// Where the pictures go; the Harness runs from the repository's root.
export const SHOTS = "phone_page/shots";

// One file of the Drawing, as its index lists it: its file name, from SHOTS, what it is, the name a person knows it by,
// and the Screen it is of and the gesture made on it, if any; none for a contact sheet's page.
export interface Pictured {
  readonly file: string;
  readonly kind: "Shot" | "Filmstrip" | "loop's Filmstrip" | "Motion report" | "contact sheet";
  readonly name: string;
  readonly screen: string | null;
  readonly gesture: string | null;
}
// Every file of the Drawing written so far, by its file name, with its contents' digest.
const written = new Map<string, Pictured & { readonly digest: string }>();
// Each kind of file's folder and ending.
const FILED: Readonly<Record<Pictured["kind"], { readonly folder: string; readonly ending: string }>> = {
  Shot: { folder: "", ending: ".png" },
  Filmstrip: { folder: "", ending: ".filmstrip.png" },
  "loop's Filmstrip": { folder: "", ending: ".loop.filmstrip.png" },
  "Motion report": { folder: "", ending: ".motion.json" },
  "contact sheet": { folder: "contact-sheets/", ending: ".png" },
};

/** @public A file of a Screen drawn twice: its kind and name, and whether it came out the same both times. */
export interface Redrawn {
  readonly kind: Pictured["kind"];
  readonly name: string;
  readonly same: boolean;
}
// Every file written again, with the Screen it is of.
const redrawn: (Redrawn & { readonly screen: string | null })[] = [];
// Each file of `screen` written again so far.
export const redrawnOf = (screen: string): readonly Redrawn[] =>
  redrawn.filter((file) => file.screen === screen).map(({ kind, name, same }) => ({ kind, name, same }));

// The Drawing, cleared once on first need, so a Drawing that failed early leaves no pictures of other code.
let cleared: Promise<void> | undefined;
export const drawingCleared = () => {
  cleared ??= (async () => {
    await rm(SHOTS, { recursive: true, force: true });
    await mkdir(`${SHOTS}/${FILED["contact sheet"].folder}`, { recursive: true });
  })();
  return cleared;
};

// `name` in ASCII lowercase, digits and hyphens.
export const plainly = (name: string) =>
  name
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "");

// Writes `contents` as the file `about` is, giving its file name: its name in ASCII lowercase and hyphens, so the
// shell needs no quotes, then some of its hash's digits if letters outside ASCII were dropped or another reads the same.
export async function pictureWritten(about: Omit<Pictured, "file">, contents: Uint8Array | string): Promise<string> {
  const { folder, ending } = FILED[about.kind];
  const unmarked = about.name.normalize("NFKD").replace(/\p{M}/gu, "");
  const plain = plainly(unmarked);
  const hashed = `${plain}-${createHash("sha256").update(about.name).digest("hex").slice(0, 8)}`;
  // A name in another script would otherwise read the same as any other in it, whichever was written first.
  const file = [...(/\P{ASCII}/u.test(unmarked) ? [] : [plain]), hashed]
    .map((name) => `${folder}${name}${ending}`)
    .find((file) => [undefined, about.name].includes(written.get(file)?.name));
  if (file === undefined) {
    throw new Error(`${about.name}: no other name reads the same and hashes the same`);
  }
  const digest = createHash("sha256").update(contents).digest("hex");
  const was = written.get(file);
  if (was !== undefined) {
    redrawn.push({ kind: about.kind, name: about.name, screen: about.screen, same: was.digest === digest });
  }
  written.set(file, { file, ...about, digest });
  await writeFile(`${SHOTS}/${file}`, contents);
  return file;
}

// The file name the file of `kind` named `name` was written under.
export function fileOf(kind: Pictured["kind"], name: string): string {
  const found = [...written.values()].find((file) => file.kind === kind && file.name === name);
  if (found === undefined) {
    throw new Error(`${name}: its ${kind} is written before it is asked for`);
  }
  return found.file;
}

// Each phase's seconds on the machine's clock, so far.
const seconds: Record<string, number> = Object.fromEntries(
  [
    "building the try page",
    "waiting for the memory budget",
    "opening every Screen",
    "testing the Screens",
    "measuring their layout",
    "writing the contact sheets",
  ].map((phase) => [phase, 0]),
);
// The Screens the Drawing draws, and whether that is only some of the list.
let screensDrawn: readonly string[] = [];
let partial = true;
export function screensDrawing(screens: readonly string[], listed: readonly string[]): void {
  screensDrawn = screens;
  partial = screens.length < listed.length;
}

// Does `work`, adding how long it took to `phase`'s seconds, then writes the index, failed or not.
export async function timed<Gives>(phase: string, work: () => Promise<Gives>): Promise<Gives> {
  const from = performance.now();
  try {
    return await work();
  } finally {
    seconds[phase] = (seconds[phase] ?? 0) + (performance.now() - from) / 1000;
    await indexWritten();
  }
}

// The index being written, one write after another, as phases may end at once.
let indexing = Promise.resolve();
// Writes the Drawing's index as it stands: the tree drawn, as the entry command that drew it names it, the Screens,
// whether partial, each phase's seconds so far, and every file written, so a Drawing that failed is indexed too.
async function indexWritten(): Promise<void> {
  // With no Drawing being made, the one there, if any, keeps its index.
  if (cleared === undefined) {
    return;
  }
  indexing = indexing.then(async () => {
    const files = [...written.values()]
      .map(({ digest, ...file }) => file)
      .sort((one, other) => one.file.localeCompare(other.file));
    const counted = (...kinds: Pictured["kind"][]) => files.filter(({ kind }) => kinds.includes(kind)).length;
    await mkdir(SHOTS, { recursive: true });
    await writeFile(
      `${SHOTS}/index.json`,
      `${JSON.stringify(
        {
          tree: env.VOICEWELL_TREE ?? null,
          screens: screensDrawn,
          partial,
          seconds: Object.fromEntries(
            Object.entries(seconds).map(([phase, took]) => [phase, Math.round(took * 10) / 10]),
          ),
          shots: counted("Shot"),
          filmstrips: counted("Filmstrip", "loop's Filmstrip"),
          files,
        },
        null,
        2,
      )}\n`,
    );
  });
  await indexing;
}
