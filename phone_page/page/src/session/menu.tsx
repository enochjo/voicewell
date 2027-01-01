import { type Ref, useId, useRef } from "react";
import { creditsRow } from "../account/account";
import { type MenuRowShown, type MenuShown, menuShown } from "../core/menu";
import { useChanged } from "../look/hooks/changed";
import { useKeptUntilGone } from "../look/hooks/kept_until_gone";
import { useSent } from "../look/hooks/sent";
import { TURNS, timed, useFolding } from "../look/motion";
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
import { DangerButton, LanguageChoices, Switch } from "../parts/parts";
import { type RowShown, Rows, type TappableRow } from "../parts/rows";
import { usePage } from "../world/page_given";
import { BecomeAMember } from "./become_a_member";
import { drawsInTo } from "./beside_the_tab";
import { useLifted } from "./hooks/lifted";
import { usePull } from "./hooks/pull";
import { useWhileItStands } from "./hooks/while_it_stands";
import { InviteLink } from "./invitation";
import { pullsOn } from "./pull";
import type { Dimming } from "./veil";
import "./menu.css";

const SLIDES = timed("--motion-slide", "--ease-let-go");

export function Menu({
  under,
  dimming,
  gone,
}: {
  readonly under: boolean;
  readonly dimming: Dimming;
  readonly gone: () => void;
}) {
  const { happened, page } = usePage();
  const title = useId();
  const whole = useRef<HTMLDivElement>(null);
  const tab = useRef<HTMLButtonElement>(null);
  const now = menuShown(page);
  const [menu, slidAway] = useKeptUntilGone(now);
  const stands = standsAs(now);
  const out = stands === "out";
  const { lifted, pulledPast, pulled, letGo, landed } = useLifted(out);
  const there = () => {
    if (!out) {
      landed();
      gone();
    }
    if (stands === "leaves") {
      slidAway();
    }
  };
  const slides = useChanged(whole, { look: "transform", ...SLIDES, there }, stands);
  useWhileItStands(drawsInTo, tab, stands !== "leaves");
  usePull(
    pullsOn,
    { menu: whole, tab },
    {
      able: !under && stands !== "leaves",
      out,
      moved: (share, farEnough) => {
        const width = whole.current?.offsetWidth ?? 0;
        slides.at(`translateX(${(1 - share) * width}px)`);
        dimming.at(share);
        pulled(farEnough);
      },
      letGo: (goesOut) => {
        slides.letGo();
        dimming.letGo();
        letGo();
        happened({ kind: "menu_pulled", out: goesOut });
      },
    },
  );
  if (menu === null) {
    return null;
  }
  return (
    <div className={under ? "menu under" : "menu"} inert={under || stands === "leaves"}>
      <div
        className={`menu-whole ${stands}${lifted ? " lifted" : ""}`}
        role="dialog"
        aria-modal={out ? true : undefined}
        aria-labelledby={title}
        ref={whole}
      >
        <MenuTab out={out} micOn={menu.micOn} pointsBack={pulledPast ?? out} tab={tab} />
        <MenuCard out={out} menu={menu} title={title} />
      </div>
    </div>
  );
}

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
  readonly pointsBack: boolean;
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
      onClick={() => happened({ kind: "menu_pulled", out: !out })}
      ref={tab}
    >
      <span className={micOn ? "menu-tab-shape mic-on" : "menu-tab-shape"}>
        {micOn ? <TabMicIcon /> : <TabMicOffIcon />}
        <span className={pointsBack ? "menu-arrow back" : "menu-arrow"} ref={arrow}>
          <TabArrowIcon />
        </span>
      </span>
    </button>
  );
}

function MenuCard({
  out,
  menu: { group, status, speaks, micOn, rows, open },
  title,
}: {
  readonly out: boolean;
  readonly menu: MenuShown;
  readonly title: string;
}) {
  const card = useRef<HTMLDivElement>(null);
  const upper = useRef<HTMLDivElement>(null);
  const lower = useRef<HTMLDivElement>(null);
  const held = useRef<HTMLDivElement>(null);
  const { folds } = useFolding(open, { language: speaks });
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
            {group}
          </h2>
          <p className="quiet-line menu-status">{status}</p>
          <Rows
            open={open}
            folds={folds}
            cards={rows.map((together) => together.map((row) => rowOf(row, { speaks, micOn })))}
          />
        </div>
      </div>
    </div>
  );
}

function rowOf(
  shown: MenuRowShown,
  { speaks, micOn }: Pick<MenuShown, "speaks" | "micOn">,
): RowShown<MenuRowShown["name"]> {
  if (shown.name === "credits") {
    return creditsRow(shown);
  }
  const { name, tapped } = shown;
  const row = (drawn: Pick<TappableRow<MenuRowShown["name"]>, "icon" | "label" | "end" | "opens">) => ({
    ...drawn,
    name,
    danger: name === "end",
    tapped,
  });
  switch (shown.name) {
    case "language":
      return row({
        icon: <LanguageIcon />,
        label: "Language",
        end: speaks,
        opens: <LanguageChoices languages={shown.languages} />,
      });
    case "mic":
      return row({ icon: <MicIcon />, label: "Mic", end: <MicSwitch on={micOn} />, opens: null });
    case "invite":
      return row({ icon: <InviteIcon />, label: "Invite", end: null, opens: <InviteLink invite={shown.invite} /> });
    case "end":
      return row({ icon: <EndSessionIcon />, label: "End session", end: null, opens: <EndSession /> });
    case "member":
      return row({
        icon: <BecomeMemberIcon />,
        label: "Become a Member",
        end: null,
        opens: <BecomeAMember membership={shown.membership} />,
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

function EndSession() {
  const { happened } = usePage();
  return <DangerButton onClick={() => happened({ kind: "end_confirmed" })}>End for everyone</DangerButton>;
}
