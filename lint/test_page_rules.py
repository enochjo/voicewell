import os
import re
import shutil
import subprocess
from collections.abc import Mapping
from pathlib import Path

import pytest
from checkout import ROOT

from lint.between_files import PAGE

_ANY_PLACE = 'import type { Place } from "./place";\n'
_AT_PLACE = 'import type { Place, PlaceOf } from "./place";\n'
_STEP = 'import { type AtPlaces, onlyHappensAt } from "./step";\n'
_IN = '"in_session", address: "", audioKey: "", here: 0'
_BUBBLE = 'import type { TurnId, VoiceNumber } from "../wire/session_messages";\n'
_REF = 'import { type RefObject, useRef } from "react";\n'

_REFUSED: Mapping[str, tuple[str, str, str]] = {
    "a move no Place makes": (
        "core",
        "TS2322",
        f'{_STEP}import {{ inSession }} from "./place";\n'
        "export const PLANTED: AtPlaces<readonly []> = { start: (place) => ({ to: inSession(place, place), effects: [] }) };",
    ),
    "two moves made as one": (
        "core",
        "TS2322",
        f'{_STEP}import {{ atStart, startingUp }} from "./place";\n'
        "export const PLANTED: AtPlaces<readonly []> = { in_session: (place) => "
        '({ to: atStart(startingUp(place, { key: "", speaks: "", session: "kept_key" }), null), effects: [] }) };',
    ),
    "a Place written out": (
        "core",
        "TS2322",
        f"{_AT_PLACE}export const PLANTED: Place = "
        '{ kind: "start", speaks: null, problem: null, open: null, row: null, member: null, cancelling: null };',
    ),
    "a copy with another kind": (
        "core",
        "machines.copied",
        f'{_AT_PLACE}export const planted = (place: PlaceOf<"start">): Place => ({{ ...place, kind: {_IN} }});',
    ),
    "a copy with a kind that is quoted": (
        "core",
        "machines.copied",
        f'{_AT_PLACE}export const planted = (place: PlaceOf<"start">) => ({{ ...place, "kind": "joining" }});',
    ),
    "a copy with a kind that is worked out": (
        "core",
        "machines.copied",
        f'{_AT_PLACE}const KIND = "kind";\nexport const planted = (place: Place) => ({{ ...place, [KIND]: "joining" }});',
    ),
    "a copy whose kind comes in with another": (
        "core",
        "machines.copied",
        f'{_AT_PLACE}const moved = {{ kind: "joining" }} as const;\n'
        "export const planted = (place: Place) => ({ ...place, ...moved });",
    ),
    "a copy of any Place at all": (
        "core",
        "machines.copied",
        f"{_AT_PLACE}export const planted = <Here extends Place>(place: Here): Here => "
        '({ ...place, kind: "in_session" });',
    ),
    "a kind assigned": (
        "core",
        "TS2540",
        f'{_AT_PLACE}export function planted(place: Place) {{\n  place.kind = "start";\n}}',
    ),
    "a kind assigned through a looser type": (
        "core",
        "core.changes",
        f'{_AT_PLACE}export function planted(place: Place) {{\n  const loose: {{ kind: string }} = place;\n  loose.kind = "start";\n}}',
    ),
    "Object.assign": (
        "core",
        "types.unchecked",
        f'{_AT_PLACE}export const planted = (place: Place): PlaceOf<"joining"> => Object.assign({{}}, place, {{ kind: "joining" as const }});',
    ),
    "assign under another name": (
        "core",
        "types.unchecked",
        f'{_AT_PLACE}const {{ assign }} = Object;\nexport const planted = (place: Place) => assign(place, {{ kind: "start" }});',
    ),
    "Reflect": (
        "core",
        "types.unchecked",
        f'{_AT_PLACE}export const planted = (place: Place) => Reflect.set(place, "kind", "start");',
    ),
    "as": ("core", "types.asserted", f'{_AT_PLACE}export const PLANTED = {{ kind: "start" }} as unknown as Place;'),
    "as never": ("core", "types.asserted", f'{_AT_PLACE}export const PLANTED: Place = {{ kind: "start" }} as never;'),
    "a value said not to be missing": (
        "core",
        "types.asserted",
        f"{_AT_PLACE}let made!: Place;\nexport const planted = () => made;",
    ),
    "a guard that lies": (
        "core",
        "types.guard",
        f"{_AT_PLACE}export const isPlanted = (one: object): one is Place => one !== null;",
    ),
    "a guard that lies by asserting": (
        "core",
        "types.guard",
        f"{_AT_PLACE}export function assertPlanted(one: object): asserts one is Place {{}}",
    ),
    "a Place read from text": (
        "core",
        "types.any",
        f"{_AT_PLACE}export const planted = (text: string): Place => JSON.parse(text);",
    ),
    "a Place caught": (
        "core",
        "types.heard",
        f"{_AT_PLACE}export const planted = (then: (place: Place) => void) => new Promise<never>(() => undefined).catch((place: Place) => then(place));",
    ),
    "a Place an overload promises": (
        "core",
        "types.overloaded",
        f"{_AT_PLACE}export function planted(one: string): Place;\nexport function planted(one: unknown): unknown {{\n  return one;\n}}",
    ),
    "a Place declared": (
        "core",
        "types.declared",
        f"{_AT_PLACE}declare const made: Place;\nexport const planted = () => made;",
    ),
    "a table of moves widened": (
        "core",
        "types.declared",
        'declare module "./place" {\n  interface Planted {\n    readonly gone: "start";\n  }\n}\nexport {};',
    ),
    "a method that takes less than it says": (
        "core",
        "types.method",
        f'{_AT_PLACE}export interface Planted {{\n  takes(place: PlaceOf<"start">): void;\n}}',
    ),
    "a Place read as the page's own record": (
        "core",
        "ids.read",
        f'{_AT_PLACE}import {{ oneOf, read }} from "../wire/read";\n'
        'export const planted = () => read("{}", oneOf<PlaceOf<"start">>({}, ["start"]));',
    ),
    "a machine of one's own": (
        "core",
        "machines.own",
        'import { machine } from "./machine";\n'
        'export const PLANTED = machine<{ readonly kind: "start" }, { readonly start: "start" }, "start">();',
    ),
    "a machine under another name": (
        "core",
        "machines.own",
        'import { machine as made } from "./machine";\nexport const planted = [made];',
    ),
    "a recorder moved from elsewhere": (
        "core",
        "machines.moved",
        f'{_AT_PLACE}import {{ standing }} from "./machine";\nimport {{ recorderSwitchedOff }} from "./recorder";\n'
        'export const planted = (place: PlaceOf<"in_session">) => '
        '({ ...place, recorder: recorderSwitchedOff(standing(place.recorder, "recording")) });',
    ),
    "a recorder moved from elsewhere under another name": (
        "core",
        "machines.moved",
        'import { recorderWaiting as calm } from "./recorder";\nexport const planted = () => calm;',
    ),
    "a recorder move handed on": ("core", "state.loaded", 'export { recorderSwitchedOff } from "./recorder";'),
    "a recorder set back to its start": (
        "core",
        "machines.skipped",
        'import type { PlaceOf } from "./place";\nimport { recorderWaiting } from "./recorder";\n'
        'export const planted = (place: PlaceOf<"in_session">) => ({ ...place, recorder: recorderWaiting });',
    ),
    "a recorder set back by another name": (
        "core",
        "machines.skipped",
        'import type { PlaceOf } from "./place";\nimport { recorderWaiting } from "./recorder";\n'
        'export function planted(place: PlaceOf<"in_session">) {\n  const recorder = recorderWaiting;\n  return { ...place, recorder };\n}',
    ),
    "a recorder moved twice at once": (
        "core",
        "machines.skipped",
        'import { recorderAsked, recorderStarted, recorderWaiting } from "./recorder";\n'
        "export function planted() {\n  const asked = recorderAsked(recorderWaiting);\n  return recorderStarted(asked);\n}",
    ),
    "a recorder written out": (
        "core",
        "TS2322",
        f'{_AT_PLACE}export const planted = (place: PlaceOf<"in_session">): Place => ({{ ...place, recorder: {{ kind: "recording" }} }});',
    ),
    "a recorder move that isn't one": (
        "core",
        "TS2345",
        'import { recorderStarted, recorderWaiting } from "./recorder";\nexport const planted = () => recorderStarted(recorderWaiting);',
    ),
    "a membership given unasked": (
        "core",
        "TS2345",
        'import { membershipGiven, membershipOffered } from "./offer";\nexport const planted = () => membershipGiven(membershipOffered, "");',
    ),
    "a receipt that is slow once it has come": (
        "core",
        "TS2345",
        'import { type ReceiptPart, receiptSlow } from "./receipt";\n'
        'export const planted = (come: Extract<ReceiptPart, { readonly kind: "come" }>) => receiptSlow(come);',
    ),
    "a sign-in skipped": (
        "core",
        "TS2345",
        'import { type Account, type SignInAt, signedInTo } from "./sign_in";\n'
        'export const planted = (out: SignInAt<"signed_out">, account: Account) => signedInTo(out, account);',
    ),
    "a Place in a view": (
        "session",
        "machines.outside",
        'import { atStart, type Place } from "../core/place";\nexport const planted = (place: Place) => atStart(place, null);',
    ),
    "a Place in a hook": (
        "session/hooks",
        "machines.outside",
        'import type { Place } from "../../core/place";\nexport const planted = (place: Place) => place.kind;',
    ),
    "a Place in world": (
        "world",
        "machines.outside",
        'import { openedAtStart as opens } from "../core/place";\nexport const planted = () => opens(null);',
    ),
    "a sealed page opened in world": (
        "world",
        "views.sealed",
        'import { pageIn as opens } from "../core/held";\nexport const planted = opens;',
    ),
    "a sealed page opened whole": (
        "world",
        "state.loaded",
        'import * as held from "../core/held";\nexport const planted = held;',
    ),
    "a sealed page handed on": ("world", "state.loaded", 'export { pageIn } from "../core/held";'),
    "useState": (
        "session",
        "state.react",
        'import { useState } from "react";\nexport const usePlanted = () => useState(0);',
    ),
    "useReducer in a hook": (
        "session/hooks",
        "state.react",
        'import { useReducer as useIt } from "react";\nexport const usePlanted = () => useIt((n: number) => n + 1, 0);',
    ),
    "React whole": (
        "session",
        "state.react",
        'import * as all from "react";\nexport const usePlanted = () => all.useState(0);',
    ),
    "React by default": (
        "session",
        "state.react",
        'import React from "react";\nexport const usePlanted = () => React.useState(0);',
    ),
    "React handed on": ("session", "state.loaded", 'export { useState as useDrawn } from "react";'),
    "React loaded late": (
        "session",
        "state.loaded",
        'export const planted = async () => (await import("react")).useState(0);',
    ),
    "useMemo as a box": (
        "session",
        "state.react",
        'import { useMemo } from "react";\nexport const usePlanted = () => useMemo(() => ({ open: { is: false } }), []);',
    ),
    "a context of one's own": (
        "session",
        "state.react",
        'import { createContext } from "react";\nexport const Planted = createContext({ open: false });',
    ),
    "a component that is a class": (
        "session",
        "state.react",
        'import { Component } from "react";\nexport class Planted extends Component {\n  override state = { open: false };\n}',
    ),
    "a ref that knows": ("session", "state.ref", f"{_REF}export const usePlanted = () => useRef(false);"),
    "a ref that knows, in a hook": (
        "session/hooks",
        "state.ref",
        f"{_REF}export const usePlanted = () => useRef(false);",
    ),
    "a ref that knows, called by another name": (
        "session/hooks",
        "state.ref",
        'import { useRef as useKept } from "react";\nexport const usePlanted = () => useKept(new Map<string, number>());',
    ),
    "a closure kept by React": (
        "session",
        "state.ref",
        'import { useCallback } from "react";\nconst keeper = () => {\n  let open = false;\n  return () => {\n    open = !open;\n  };\n};\n'
        "export const usePlanted = () => useCallback(keeper(), []);",
    ),
    "a hook that knows the page": (
        "session/hooks",
        "state.hook",
        'import { usePage } from "../../world/page_given";\nexport const usePlanted = () => usePage().page;',
    ),
    "a ref set in a view": (
        "session",
        "state.set",
        f"{_REF}export const planted = (open: RefObject<boolean>) => {{\n  open.current = !open.current;\n}};",
    ),
    "a page drawn again by a view": (
        "session",
        "state.drawn-again",
        'import { usePage } from "../world/page_given";\nexport function usePlanted() {\n  const { drawAgain } = usePage();\n  return () => drawAgain();\n}',
    ),
    "a page drawn again under another name": (
        "session",
        "state.drawn-again",
        'import { usePage } from "../world/page_given";\nexport function usePlanted() {\n  const { drawAgain: again } = usePage();\n  return again;\n}',
    ),
    "a page drawn again off the whole": (
        "session",
        "state.drawn-again",
        'import { usePage } from "../world/page_given";\nexport const usePlanted = () => usePage()["drawAgain"];',
    ),
    "a let of the whole file": (
        "session",
        "state.module",
        "let open = false;\nexport const planted = () => {\n  open = !open;\n};",
    ),
    "a Map of the whole file": (
        "session",
        "state.module",
        "const OPEN = new Map<string, boolean>();\nexport const planted = () => OPEN;",
    ),
    "a box of the whole file": (
        "core",
        "state.module",
        "const open = { is: false };\nexport const planted = () => open;",
    ),
    "a keeper made as the file loads": (
        "session",
        "state.module",
        "function keeper() {\n  let open = false;\n  return () => {\n    open = !open;\n    return open;\n  };\n}\nexport const planted = keeper();",
    ),
    "a keeper made two calls down": (
        "session",
        "state.module",
        "const kept = () => new Set<string>();\nconst keeper = () => {\n  const all = kept();\n  return (one: string) => all.add(one);\n};\n"
        "export const PLANTED: (one: string) => ReadonlySet<string> = keeper();",
    ),
    "a function that runs at once": (
        "session",
        "state.run-at-once",
        "export const planted = (() => {\n  let open = false;\n  return () => {\n    open = !open;\n  };\n})();",
    ),
    "a function that counts on itself": (
        "session",
        "state.shared",
        "export function planted() {\n  planted.times += 1;\n}\nplanted.times = 0;",
    ),
    "a class that keeps": ("session", "state.class", "export class Planted {\n  static open = false;\n}"),
    "chance": ("core", "core.chance", "export const planted = () => Math.random();"),
    "chance taken apart": ("core", "core.chance", "const { random } = Math;\nexport const planted = () => random();"),
    "chance by its name": ("core", "core.chance", 'export const planted = () => Math["random"]();'),
    "the page's document": ("core", "core.pure", "export const planted = () => document.title;"),
    "crypto": ("core", "core.pure", "export const planted = () => crypto.randomUUID();"),
    "console": ("core", "core.pure", 'export const planted = () => console.log("");'),
    "everything global": ("core", "core.pure", "export const planted = () => globalThis;"),
    "a phone's own time zone": (
        "core",
        "core.where",
        'export const planted = (at: number) => new Intl.DateTimeFormat("en").format(at);',
    ),
    "a phone's own time zone, given as nothing": (
        "core",
        "core.where",
        'export const planted = (at: number) => new Intl.DateTimeFormat("en", { timeZone: undefined }).format(at);',
    ),
    "a phone's own language": ("core", "core.where", "export const planted = (at: number) => at.toLocaleString();"),
    "Intl under another name": (
        "core",
        "core.where",
        "const { NumberFormat } = Intl;\nexport const planted = () => new NumberFormat();",
    ),
    "what was handed in, changed": (
        "core",
        "core.changes",
        "export const planted = (all: Set<string>) => all.clear();",
    ),
    "what was handed in, changed in place": (
        "core",
        "core.changes",
        'export function planted(all: string[]) {\n  const same = all;\n  same[0] = "";\n}',
    ),
    "what was handed in, changed by taking apart": (
        "core",
        "core.changes",
        'export function planted(all: string[]) {\n  [all[0]] = [""];\n}',
    ),
    "what was handed in, changed by a loop": (
        "core",
        "core.changes",
        "export function planted(all: { at: number }) {\n  for (all.at of [1, 2]) {\n    all.at.toFixed();\n  }\n}",
    ),
    "what was handed in, sorted": ("core", "core.changes", "export const planted = (all: string[]) => all.sort();"),
    "what is inside what was handed in, changed": (
        "core",
        "core.changes",
        'export function planted(all: string[]) {\n  const held = [all];\n  held[0]?.push("");\n}',
    ),
    "a voice passed as a bubble": (
        "core",
        "TS2345",
        f"{_BUBBLE}const shown = (bubble: TurnId) => bubble;\nexport const planted = (voice: VoiceNumber) => shown(voice);",
    ),
    "a bare number passed as a bubble": ("core", "TS2322", f"{_BUBBLE}export const PLANTED: TurnId = 4;"),
    "a bubble worked out": (
        "core",
        "TS2322",
        f"{_BUBBLE}export const planted = (bubble: TurnId): TurnId => bubble + 1;",
    ),
    "a voice compared with a bubble": (
        "core",
        "TS2367",
        f"{_BUBBLE}export const planted = (bubble: TurnId, voice: VoiceNumber) => bubble === voice;",
    ),
    "an id read where nothing comes in": (
        "session",
        "ids.read",
        'import { asks } from "../wire/front_desk_asks";\nimport { isOne } from "../wire/read";\n'
        "export const planted = (one: unknown) => isOne(one, asks.see_receipt.asked);",
    ),
    "a default": (
        "core",
        "kinds.default",
        'export function planted(one: "a" | "b") {\n  switch (one) {\n    case "a":\n      return 1;\n    default:\n      return 2;\n  }\n}',
    ),
    "a kind left out": (
        "session",
        "kinds.left-out",
        'export function planted(one: "a" | "b" | "c") {\n  switch (one) {\n    case "a":\n    case "b":\n      return 1;\n  }\n  return 2;\n}',
    ),
    "an else for the rest": (
        "core",
        "kinds.compared",
        f"{_AT_PLACE}export function planted({{ kind }}: Place) {{\n"
        '  if (kind === "start") {\n    return 1;\n  }\n  return kind === "joining" ? 2 : 3;\n}',
    ),
    "a list of some kinds": (
        "core",
        "kinds.compared",
        f'{_AT_PLACE}export const planted = (place: Place) => ["start", "joining"].includes(place.kind);',
    ),
    "a set of some kinds": (
        "core",
        "kinds.compared",
        f'{_AT_PLACE}export const planted = (place: Place) => new Set(["start", "joining"]).has(place.kind);',
    ),
    "a pattern for some kinds": (
        "core",
        "kinds.compared",
        f"{_AT_PLACE}export const planted = (place: Place) => /^(start|joining)$/.test(place.kind);",
    ),
    "a kind told by its letters": (
        "core",
        "kinds.compared",
        f'{_AT_PLACE}export const planted = (place: Place) => place.kind.startsWith("start");',
    ),
    "a switch on what is true": (
        "core",
        "kinds.compared",
        f'{_AT_PLACE}export function planted(place: Place) {{\n  switch (true) {{\n    case place.kind === "start":\n      return 1;\n  }}\n  return 2;\n}}',
    ),
    "a kind told by its shape": (
        "core",
        "kinds.shape",
        f'{_AT_PLACE}export const planted = (place: Place) => "invited" in place;',
    ),
    "a flag": (
        "core",
        "flags.passed",
        'const ends = (key: string, here: boolean) => [key, here];\nexport const planted = () => ends("", true);',
    ),
    "a flag turned over": (
        "session",
        "flags.passed",
        "const ends = (here: boolean) => here;\nexport const planted = () => ends(!0);",
    ),
    "a flag given a name": (
        "core",
        "flags.named",
        "const HERE = true;\nexport const planted = (ends: (here: boolean) => void) => ends(HERE);",
    ),
    "a flag spread": (
        "core",
        "flags.passed",
        "const ends = (...here: readonly boolean[]) => here;\nexport const planted = () => ends(...[true]);",
    ),
    "a flag handed round the back": (
        "core",
        "flags.handed-on",
        "const ends = (here: boolean) => here;\nexport const planted = () => ends.call(null, true);",
    ),
    "a flag for a function handed in": (
        "session",
        "flags.passed",
        "export const planted = ({ letGo }: { readonly letGo: (out: boolean) => void }) => letGo(false);",
    ),
    "two flags": (
        "core",
        "records.flags",
        "export interface Planted {\n  readonly open: boolean;\n  readonly shut: boolean;\n}",
    ),
    "two flags, one inherited": (
        "core",
        "records.flags",
        "interface Opens {\n  readonly open: boolean | null;\n}\nexport interface Planted extends Opens {\n  readonly shut: boolean;\n}",
    ),
    "two flags of a type": (
        "core",
        "records.flags",
        "export type Planted = { readonly open: boolean; readonly shut: boolean } | null;",
    ),
    "two flags put together": (
        "core",
        "records.flags",
        "export type Planted = { readonly open: boolean } & { readonly shut: boolean };",
    ),
    "two flags in a Record": (
        "core",
        "records.flags",
        'export type Planted = Readonly<Record<"open" | "shut", boolean>>;',
    ),
    "words shown compared": (
        "core",
        "words.compared",
        'export const planted = (line: string) => line === "The session has ended.";',
    ),
    "words shown compared by name": (
        "session",
        "words.compared",
        'import { ENDED_LINE } from "../core/ending";\nexport const planted = (line: string) => line === ENDED_LINE;',
    ),
    "words shown looked for": (
        "core",
        "words.compared",
        'export const planted = (line: string) => line.startsWith("Ending the");',
    ),
    "words shown matched": (
        "core",
        "words.compared",
        "export const planted = (line: string) => /session has/.test(line);",
    ),
    "words shown switched on": (
        "core",
        "words.compared",
        'export function planted(line: string) {\n  switch (line) {\n    case "Choose one":\n      return 1;\n  }\n  return 2;\n}',
    ),
    "a look's token borrowed by code": (
        "session",
        "looks.token",
        'export const PLANTED = "calc(var(--bubble-r) * 2)";',
    ),
}

_LET_BE: Mapping[str, tuple[str, str]] = {
    "a change within one kind": (
        "core",
        f'{_AT_PLACE}export const planted = (place: PlaceOf<"start">): Place => ({{ ...place, open: null }});',
    ),
    "a machine's own state, read": ("core", f"{_ANY_PLACE}export const planted = (place: Place) => place.speaks;"),
    "one kind asked after": ("core", f'{_ANY_PLACE}export const planted = (place: Place) => place.kind === "start";'),
    "a yes or no for the browser": (
        "session",
        'export const planted = (part: Element) => part.classList.toggle("open", true);',
    ),
    "a yes or no with a name": (
        "core",
        "const ends = ({ here }: { readonly here: boolean }) => here;\nexport const planted = () => ends({ here: true });",
    ),
    "a ref to what is drawn": (
        "session",
        'import { useRef } from "react";\nexport const usePlanted = () => useRef<HTMLDivElement>(null);',
    ),
    "a table that never changes": ("core", "export const PLANTED = { open: 1, shut: 2 } as const;"),
    "a copy, changed where it was made": (
        "core",
        'export function planted(all: readonly string[]) {\n  const next = [...all];\n  next.push("");\n  return next;\n}',
    ),
    "a time zone handed in": (
        "core",
        'export const planted = (at: number, timeZone: string) => new Intl.DateTimeFormat("en", { timeZone }).format(at);',
    ),
    "every kind named": (
        "core",
        'export function planted(one: "a" | "b") {\n  switch (one) {\n    case "a":\n      return 1;\n    case "b":\n      return 2;\n  }\n}',
    ),
    "flags worked out for a view": (
        "core",
        "export interface PlantedShown {\n  readonly open: boolean;\n  readonly over: boolean;\n}",
    ),
    "a word of the code's own": ("core", 'export const planted = (one: string) => one === "open";'),
}


def _path(folder: str, name: str) -> str:
    return f"{PAGE}/{folder}/planted_{re.sub(r'[^a-z]+', '_', name.lower())}.ts"


@pytest.fixture(scope="module")
def said(tmp_path_factory: pytest.TempPathFactory) -> str:
    top = tmp_path_factory.mktemp("page")
    shutil.copytree(ROOT / "phone_page/page", top / "phone_page/page")
    shutil.copy(ROOT / "tsconfig.base.json", top)
    (top / "node_modules").symlink_to(ROOT / "node_modules")
    planted = [(folder, name, body) for name, (folder, _, body) in _REFUSED.items()]
    for folder, name, body in [*planted, *((folder, name, body) for name, (folder, body) in _LET_BE.items())]:
        (top / _path(folder, name)).write_text(f"{body}\n")
    patterns = ["scan", f"--config={ROOT}/lint/sgconfig.yml", "--report-style=short", "--filter=^views\\.sealed$"]
    commands = (
        ["node", str(ROOT / "lint/page.mjs"), str(top)],
        [str(ROOT / "node_modules/.bin/tsc"), "-p", "phone_page/page", "--outDir", str(top / "types")],
        [str(ROOT / "node_modules/.bin/ast-grep"), *patterns, "phone_page"],
    )
    ran = [
        subprocess.run(each, cwd=top, env=os.environ, capture_output=True, text=True, check=False) for each in commands
    ]
    assert [each.stderr for each in ran[:2]] == ["", ""]
    return "".join(each.stdout for each in ran)


@pytest.mark.parametrize("name", _REFUSED)
def test_a_way_round_a_rule_of_the_page_is_refused(said: str, name: str) -> None:
    folder, rule, _ = _REFUSED[name]
    here = [line for line in said.splitlines() if line.startswith(_path(folder, name))]
    assert any(re.search(rf"\b{re.escape(rule)}\b", line) for line in here), here


@pytest.mark.parametrize("name", _LET_BE)
def test_good_code_near_a_rule_of_the_page_is_let_be(said: str, name: str) -> None:
    assert [line for line in said.splitlines() if line.startswith(_path(_LET_BE[name][0], name))] == []


def test_the_page_itself_keeps_every_rule(said: str) -> None:
    assert [line for line in said.splitlines() if line.startswith(PAGE) and "/planted_" not in line] == []
