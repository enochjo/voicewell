import { type Ref, useId, useRef } from "react";
import { creditsRow } from "../account/account";
import type { PageHeld } from "../core/held";
import { languageShown } from "../core/languages";
import { type MenuRowShown, type MenuShown, menuShown, micOnShown } from "../core/menu";
import { TURN_ON_MIC_SHOWN } from "../core/mic";
import { useChanged } from "../look/hooks/changed";
import { useKeptUntilGone } from "../look/hooks/kept";
import { allOnceThere, isSo, type OnceThere, type Whether } from "../look/hooks/looks";
import { useSent } from "../look/hooks/sent";
import { TURNS, timed, useFolds } from "../look/motion";
import { worn } from "../look/worn";
import {
  BecomeMemberIcon,
  EndSessionIcon,
  InviteIcon,
  LanguageIcon,
  MicIcon,
  TabArrowIcon,
  TabMicIcon,
  TabMicOffIcon,
} from "../parts/icons";
import { DangerButton, LanguageChoices, MainButton, Switch } from "../parts/parts";
import { RowSays, type RowShown, Rows } from "../parts/rows";
import { usePage } from "../world/page_given";
import { BECOME_A_MEMBER, BecomeAMember } from "./become_a_member";
import { useLifted } from "./hooks/lifted";
import { usePull } from "./hooks/pull";
import { useSessionMotions } from "./hooks/session_motions";
import { useWhileItStands } from "./hooks/while_it_stands";
import { InviteLink } from "./invitation";
import { pullsOn } from "./pull";
import type { Dimming } from "./veil";
import "./menu.css";

const SLIDES = timed("--motion-slide", "--ease-let-go");

interface MenuDrawn {
  readonly page: PageHeld;
  readonly shown: MenuShown;
}

export function Menu({
  under,
  dimming,
  gone,
}: {
  readonly under: boolean;
  readonly dimming: Dimming;
  readonly gone: OnceThere;
}) {
  const { happened, page, drawAgain } = usePage();
  const { drawsInTo } = useSessionMotions().tab;
  const title = useId();
  const whole = useRef<HTMLDivElement>(null);
  const tab = useRef<HTMLButtonElement>(null);
  const now = menuShown(page);
  const [menu, slidAway] = useKeptUntilGone<MenuDrawn>(now === null ? null : { page, shown: now }, drawAgain);
  const leaves = now === null;
  const out = now?.out === true;
  const stands = standsAs(now);
  const { lifted, pointsBack, pulled, letGo, landed } = useLifted(out, drawAgain);
  const there = allOnceThere(out ? null : landed, out ? null : gone, leaves ? slidAway : null);
  const slides = useChanged(whole, { look: "transform", ...SLIDES, there }, stands);
  useWhileItStands(drawsInTo, tab, !leaves);
  usePull(
    pullsOn,
    { menu: whole, tab },
    {
      able: !(under || leaves),
      out,
      moved: (share, farEnough) => {
        const width = whole.current?.offsetWidth ?? 0;
        slides.at(`translateX(${(1 - share) * width}px)`);
        dimming.at(share);
        pulled(farEnough);
      },
      letGo: () => {
        slides.letGo();
        dimming.letGo();
        letGo();
      },
      tapped: ({ out: goesOut }) => happened({ kind: "menu_pulled", out: goesOut }),
    },
  );
  if (menu === null) {
    return null;
  }
  return (
    <div className={under ? "menu under" : "menu"} inert={under || leaves}>
      <div
        className={worn("menu-whole", LOOKS_AS[stands], isSo(lifted) ? "lifted" : null)}
        role="dialog"
        aria-modal={out ? true : undefined}
        aria-labelledby={title}
        ref={whole}
      >
        <MenuTab out={out} micOn={micOnShown(menu.shown)} pointsBack={pointsBack} tab={tab} />
        <MenuCard out={out} menu={menu} title={title} />
      </div>
    </div>
  );
}

const LOOKS_AS = { in: null, out: "out", leaves: "leaves" } as const;

function standsAs(menu: MenuShown | null): "leaves" | "out" | "in" {
  if (menu === null) {
    return "leaves";
  }
  return menu.out ? "out" : "in";
}

function MenuTab({
  out,
  micOn,
  pointsBack,
  tab,
}: {
  readonly out: boolean;
  readonly micOn: boolean;
  readonly pointsBack: Whether;
  readonly tab: Ref<HTMLButtonElement>;
}) {
  const { happened } = usePage();
  const arrow = useRef<HTMLSpanElement>(null);
  useChanged(arrow, { look: "transform", ...TURNS, there: null }, pointsBack);
  return (
    <button
      type="button"
      className="menu-tab"
      aria-label="Menu"
      aria-description={micOn ? "Mic on" : "Mic off"}
      aria-expanded={out}
      onClick={() => happened({ kind: "menu_tab_tapped" })}
      ref={tab}
    >
      <span className="menu-tab-shape">
        <span className={micOn ? "menu-mic mic-on" : "menu-mic"}>{micOn ? <TabMicIcon /> : <TabMicOffIcon />}</span>
        <span className={worn("menu-arrow", isSo(pointsBack) ? "back" : null)} ref={arrow}>
          <TabArrowIcon />
        </span>
      </span>
    </button>
  );
}

function MenuCard({
  out,
  menu: { page: drawnFrom, shown },
  title,
}: {
  readonly out: boolean;
  readonly menu: MenuDrawn;
  readonly title: string;
}) {
  const { page } = usePage();
  const card = useRef<HTMLDivElement>(null);
  const upper = useRef<HTMLDivElement>(null);
  const lower = useRef<HTMLDivElement>(null);
  const held = useRef<HTMLDivElement>(null);
  const folds = useFolds(shown.open, { language: languageShown(drawnFrom) });
  const half = () => (card.current?.offsetHeight ?? 0) / 2;
  useSent(
    () => [
      { part: upper.current, line: -half(), cuts: null },
      { part: held.current, line: -half(), cuts: null },
      { part: lower.current, line: half(), cuts: null },
    ],
    folds,
    null,
  );
  return (
    <div className="menu-card" inert={!out} ref={card}>
      <div className="menu-surface">
        <div className="menu-upper" ref={upper} />
        <div className="menu-between" />
        <div className="menu-lower" ref={lower} />
      </div>
      <div className="menu-list">
        <div className="menu-held" ref={held}>
          <h2 className="made-name" id={title}>
            {shown.group}
          </h2>
          <p className="menu-status">{shown.status}</p>
          <Rows
            open={shown.open}
            folds={folds}
            cards={[shown.rows.flatMap((row) => rowOf(row, shown, { drawnFrom, now: page }))]}
          />
        </div>
      </div>
    </div>
  );
}

function rowOf(
  { name, danger, tapped }: MenuRowShown,
  { speaks, mic }: MenuShown,
  { drawnFrom, now }: { readonly drawnFrom: PageHeld; readonly now: PageHeld },
): readonly RowShown<MenuRowShown["name"]>[] {
  const row = (drawn: Pick<RowShown<MenuRowShown["name"]>, "icon" | "label" | "end" | "opens">) => [
    { ...drawn, name, danger, tapped },
  ];
  switch (name) {
    case "language":
      return row({
        icon: <LanguageIcon />,
        label: "My language",
        end: speaks,
        opens: <LanguageChoices page={drawnFrom} />,
      });
    case "mic":
      return mic.kind === "switch"
        ? row({ icon: <MicIcon />, label: "Mic", end: <MicSwitch on={mic.on} />, opens: null })
        : row({ icon: <MicIcon />, label: "Mic", end: "Off", opens: <TurnOnMic asks={mic.asks} /> });
    case "invite":
      return row({ icon: <InviteIcon />, label: "Invite people", end: null, opens: <InviteLink page={drawnFrom} /> });
    case "credits":
      return creditsRow(now, tapped);
    case "end":
      return row({ icon: <EndSessionIcon />, label: "End session", end: null, opens: <EndSession /> });
    case "member":
      return row({
        icon: <BecomeMemberIcon />,
        label: BECOME_A_MEMBER,
        end: null,
        opens: <BecomeAMember page={drawnFrom} />,
      });
  }
}

function MicSwitch({ on }: { readonly on: boolean }) {
  return (
    <span role="img" aria-label={on ? "On" : "Off"}>
      <Switch on={on} />
    </span>
  );
}

function TurnOnMic({ asks }: { readonly asks: string }) {
  const { happened } = usePage();
  return (
    <RowSays line={asks} note={null}>
      <MainButton onClick={() => happened({ kind: "turn_on_mic_tapped" })}>{TURN_ON_MIC_SHOWN}</MainButton>
    </RowSays>
  );
}

function EndSession() {
  const { happened } = usePage();
  return (
    <RowSays line="This ends it for everyone." note={null}>
      <DangerButton onClick={() => happened({ kind: "end_confirmed" })}>End for everyone</DangerButton>
    </RowSays>
  );
}
