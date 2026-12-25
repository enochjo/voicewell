import { type ReactNode, type Ref, useId, useRef, useState } from "react";
import { creditsRow } from "../account/account";
import { type MenuShown, menuShown } from "../core/menu";
import type { MenuRow, Place, PlaceOf } from "../core/place";
import type { SignInState } from "../core/sign_in";
import { useChanged } from "../look/hooks/changed";
import { useSent } from "../look/hooks/sent";
import { TURNS, timed, useFolds, useKeptUntilGone } from "../look/motion";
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
import { BecomeAMember } from "./become_a_member";
import { drawsInTo } from "./beside_the_tab";
import { usePull } from "./hooks/pull";
import { useWhileItStands } from "./hooks/while_it_stands";
import { InviteLink } from "./invitation";
import { pullsOn } from "./pull";
import type { Dimming } from "./veil";
import "./menu.css";

const SLIDES = timed("--motion-fold", "let-go");
const HALFWAY = 0.5;

interface MenuKept {
  readonly place: PlaceOf<"in_session">;
  readonly shown: MenuShown;
}

export function Menu({
  place,
  under,
  dimming,
  gone,
}: {
  readonly place: Place;
  readonly under: boolean;
  readonly dimming: Dimming;
  readonly gone: () => void;
}) {
  const { happened } = usePage();
  const title = useId();
  const whole = useRef<HTMLDivElement>(null);
  const tab = useRef<HTMLButtonElement>(null);
  const now = menuShown(place);
  const [menu, slidAway] = useKeptUntilGone<MenuKept>(
    place.kind === "in_session" && now !== null ? { place, shown: now } : null,
  );
  const stands = standsAs(now);
  const out = stands === "out";
  const [lifted, setLifted] = useState(out);
  const [pulledPast, setPulledPast] = useState<boolean | null>(null);
  if (out && !lifted) {
    setLifted(true);
  }
  const slides = useChanged(whole, { look: "transform", ...SLIDES }, stands, () => {
    if (!out) {
      setLifted(false);
      gone();
    }
    if (stands === "leaves") {
      slidAway();
    }
  });
  useWhileItStands(drawsInTo, tab, stands !== "leaves");
  usePull(pullsOn, whole, tab, {
    able: !under && stands !== "leaves",
    out,
    moved: (share) => {
      const width = whole.current?.offsetWidth ?? 0;
      slides.at(`translateX(${(1 - share) * width}px)`);
      dimming.at(share);
      setLifted(true);
      setPulledPast(share > HALFWAY);
    },
    letGo: (goesOut) => {
      slides.letGo();
      dimming.letGo();
      setPulledPast(null);
      happened({ kind: "menu_pulled", out: goesOut });
    },
  });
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
        <MenuTab out={out} micOn={menu.shown.micOn} pointsBack={pulledPast ?? out} tab={tab} />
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
  useChanged(arrow, { look: "transform", ...TURNS }, pointsBack);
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
  menu: { place, shown },
  title,
}: {
  readonly out: boolean;
  readonly menu: MenuKept;
  readonly title: string;
}) {
  const { happened, signIn } = usePage();
  const card = useRef<HTMLDivElement>(null);
  const upper = useRef<HTMLDivElement>(null);
  const lower = useRef<HTMLDivElement>(null);
  const held = useRef<HTMLDivElement>(null);
  const folds = useFolds(shown.open, { language: place.speaks });
  const half = () => (card.current?.offsetHeight ?? 0) / 2;
  useSent(
    () => [
      [upper.current, -half()],
      [held.current, -half()],
      [lower.current, half()],
    ],
    folds,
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
            tapped={(row) => happened(row === "mic" ? { kind: "mic_tapped" } : { kind: "menu_row_tapped", row })}
            cards={[shown.rows.flatMap((row) => rowOf(row, place, shown, signIn))]}
          />
        </div>
      </div>
    </div>
  );
}

function rowOf(
  name: MenuRow,
  place: PlaceOf<"in_session">,
  { speaks, micOn, micAsks }: MenuShown,
  signIn: SignInState,
): readonly RowShown<MenuRow>[] {
  const row = (icon: ReactNode, label: string, end: ReactNode, opens: ReactNode) => [
    { name, icon, label, danger: name === "end", end, opens },
  ];
  switch (name) {
    case "language":
      return row(<LanguageIcon />, "My language", speaks, <LanguageChoices speaks={place.speaks} />);
    case "mic":
      return micAsks === null
        ? row(<MicIcon />, "Mic", <MicSwitch on={micOn} />, null)
        : row(<MicIcon />, "Mic", "Off", <TurnOnMic asks={micAsks} />);
    case "invite":
      return row(<InviteIcon />, "Invite people", null, <InviteLink place={place} />);
    case "credits":
      return creditsRow(signIn);
    case "end":
      return row(<EndSessionIcon />, "End session", null, <EndSession />);
    case "member":
      return row(<BecomeMemberIcon />, "Become a Member", null, <BecomeAMember place={place} />);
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
      <MainButton onClick={() => happened({ kind: "turn_on_mic_tapped" })}>Turn on mic</MainButton>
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
