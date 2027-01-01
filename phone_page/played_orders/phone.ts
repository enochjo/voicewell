import type { Happened, Happening } from "../page/src/core/happening";
import type { PageHeld } from "../page/src/core/held";
import { type Kept, keeping, keptAfter } from "../page/src/core/kept";
import type { Effect } from "../page/src/core/step";
import { type PageStep, pageAfter, pageOpened } from "../page/src/core/whole_page";
import type { HostKey } from "../page/src/wire/keys";
import { named } from "../page/src/wire/read";
import type { LanguageCode } from "../page/src/wire/session_messages";
import { AsksWaiting } from "./asks_waiting";
import { ConnectionsHeld } from "./connections_held";
import type { PlayedFrontDesk } from "./front_desk";
import { may, type Possible, seldom } from "./possible";
import type { BubbleRead } from "./session";
import { type Tap, tapsOn } from "./taps";

export interface PhoneNow {
  readonly page: PageHeld;
  readonly micIsOpen: boolean;
  readonly sessionReadsIn: LanguageCode | null;
  readonly toldBySession: readonly BubbleRead[] | null;
  readonly namesHeard: number;
  readonly checkoutIsBlank: boolean;
  readonly refundsAsked: number;
  readonly shutBeforeAnEnd: boolean;
}

export interface JustHappened {
  readonly before: PageHeld;
  readonly happening: Happening;
  readonly effects: readonly Effect[];
  readonly phone: PhoneNow;
}

export interface OpenedAgain {
  readonly before: PageHeld;
  readonly now: PageHeld;
}

export interface Opening {
  readonly address: string;
  readonly languages: readonly string[];
  readonly kept: Partial<Kept>;
}

interface Watched {
  readonly sees: (just: JustHappened) => void;
  readonly seesOpenedAgain: (pages: OpenedAgain) => void;
}

const SELDOM_TAPPED: ReadonlySet<string> = new Set<Happening["kind"]>([
  "sign_out_tapped",
  "cancel_tapped",
  "end_confirmed",
]);

export class PlayedPhone {
  readonly #opening: Opening;
  readonly #desk: PlayedFrontDesk;
  readonly #watched: Watched;
  readonly #asks: AsksWaiting;
  readonly #connections: ConnectionsHeld;
  #page: PageHeld;
  #address: string;
  #kept: string;
  #starts = 0;
  #checkoutIsBlank = false;
  #refundsAsked = 0;
  #links: readonly Extract<Effect, { readonly kind: "copy" | "share" }>[] = [];

  constructor(opening: Opening, desk: PlayedFrontDesk, watched: Watched) {
    this.#opening = opening;
    this.#desk = desk;
    this.#watched = watched;
    this.#asks = new AsksWaiting(desk, this.#happened);
    this.#connections = new ConnectionsHeld(desk.sessions, { happened: this.#happened, now: () => this.#asks.now });
    this.#address = opening.address;
    this.#kept = keptAfter(null, keeping(opening.kept));
    const step = this.#opened();
    this.#page = step.page;
    this.#take(step);
  }

  get now(): PhoneNow {
    const { micIsOpen, sessionReadsIn, toldBySession, namesHeard } = this.#connections;
    return {
      page: this.#page,
      micIsOpen,
      sessionReadsIn,
      toldBySession,
      namesHeard,
      checkoutIsBlank: this.#checkoutIsBlank,
      refundsAsked: this.#refundsAsked,
      shutBeforeAnEnd: this.#asks.shutBeforeAnEnd,
    };
  }

  mayHappen(): readonly Possible[] {
    return [
      ...this.#desk.mayHappen(),
      ...this.#taps(),
      ...this.#asks.mayHappen(),
      ...this.#connections.mayHappen(),
      ...this.#links.flatMap((each) => this.#linkMayGo(each)),
      seldom(may({ sort: "the page opens again", says: "they open the page again" }, () => this.#opensAgain())),
    ];
  }

  happens(possible: Possible): void {
    possible.happens();
    this.#connections.deliver();
  }

  readonly #happened: Happened = (happening) => {
    const before = this.#page;
    const step = pageAfter(before, happening);
    this.#take(step);
    this.#watched.sees({ before, happening, effects: step.effects, phone: this.now });
  };

  #opened(): PageStep {
    return pageOpened({ address: this.#address, languages: this.#opening.languages, kept: this.#kept });
  }

  #opensAgain(): void {
    const before = this.#page;
    this.#asks.shut();
    this.#connections.letGo("audio");
    this.#connections.letGo("text");
    this.#links = [];
    this.#checkoutIsBlank = false;
    this.#refundsAsked = 0;
    this.#take(this.#opened());
    this.#watched.seesOpenedAgain({ before, now: this.#page });
  }

  #take(step: PageStep): void {
    this.#page = step.page;
    for (const effect of step.effects) {
      this.#carryOut(effect);
    }
  }

  #carryOut(effect: Effect): void {
    switch (effect.kind) {
      case "ask_front_desk":
        this.#checkoutIsBlank ||= effect.asked.kind === "buy";
        this.#refundsAsked += effect.asked.kind === "refund" ? 1 : 0;
        this.#asks.ask(effect);
        return;
      case "later":
        this.#asks.later(effect.seconds, effect.happening);
        return;
      case "keep":
      case "forget_key":
        this.#kept = keptAfter(this.#kept, effect);
        return;
      case "leave_link":
        this.#address = new URL("/", this.#address).href;
        return;
      case "open_checkout":
      case "close_checkout":
        this.#checkoutIsBlank = false;
        return;
      case "connect":
        this.#connections.connect(effect);
        return;
      case "record":
        this.#connections.record();
        return;
      case "tell_session":
      case "send_audio":
        this.#connections.send(effect);
        return;
      case "let_go":
        this.#connections.letGo(effect.connection);
        return;
      case "copy":
      case "share":
        this.#links = [...this.#links, effect];
        return;
    }
  }

  #taps(): readonly Possible[] {
    const newKey = named<HostKey>(`host-key-${this.#starts + 1}`);
    const taps = tapsOn({ page: this.#page, address: this.#address, newKey, now: this.#asks.now });
    const isGooglesShown = taps.some(({ happenings }) => happenings.some(({ kind }) => kind === "google_signed_in"));
    const fails = may({ sort: "Google's button fails", says: "Google's button doesn't load" }, () =>
      this.#happened({ kind: "google_button_failed" }),
    );
    return [...taps.map((tap) => this.#tapped(tap)), ...(isGooglesShown ? [seldom(fails)] : [])];
  }

  #tapped({ says, happenings }: Tap): Possible {
    const kind = happenings.at(-1)?.kind ?? "";
    const tap = may({ sort: `taps ${kind}`, says: `they tap ${says}` }, () => {
      this.#starts += kind === "start_tapped" ? 1 : 0;
      happenings.forEach(this.#happened);
    });
    return SELDOM_TAPPED.has(kind) ? seldom(tap) : tap;
  }

  #linkMayGo(each: Extract<Effect, { readonly kind: "copy" | "share" }>): readonly Possible[] {
    const goes = (says: string, happening: Happening | null) =>
      may({ sort: "a link goes", says }, () => {
        this.#links = this.#links.filter((other) => other !== each);
        if (happening !== null) {
          this.#happened(happening);
        }
      });
    return each.kind === "copy"
      ? [
          goes("the link is copied", { kind: "link_copied" }),
          goes("the link isn't copied", { kind: "link_not_copied" }),
        ]
      : [
          goes("the link is shared", null),
          goes("the phone can't share the link", { kind: "link_not_shared", link: each.link }),
        ];
  }
}
