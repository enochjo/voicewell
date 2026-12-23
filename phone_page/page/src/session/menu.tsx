// A session's Menu: a card of its choices, pulled out by a narrow tab in the page's right margin. The tab shows whether
// the mic is on. Its look is menu.css.
import { type ReactNode, type RefObject, useEffect, useId, useRef, useState } from "react";
import { creditsRow } from "../account/account";
import { type Timed, TURNS, useChanged, useFolds, useKeptUntilGone, useSent } from "../look/motion";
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
import { RowSays, type RowShown, Rows } from "../parts/rows";
import { type MenuShown, menuShown } from "../pure_piece/menu";
import type { MenuRow, Place, PlaceOf } from "../pure_piece/place";
import type { SignIn } from "../pure_piece/sign_in";
import { usePage } from "../world/page_given";
import { BecomeAMember } from "./become_a_member";
import { InviteLink } from "./invitation";
import { usePull } from "./pull";
import type { Dimming } from "./veil";
import "./menu.css";

const SLIDES: Timed = { lasts: "--motion-fold", eases: "let-go" };
// How far out, of 1, its arrow turns to point back; guessed.
const HALFWAY = 0.5;

/** The Menu, while `place` has one, then until it has slid away. `under` something else, it can't be reached. A finger
 * pulling it dims the page by `veil`. `gone` is called each time it is back in. */
export function Menu({
  place,
  under,
  veil,
  gone,
}: {
  readonly place: Place;
  readonly under: boolean;
  readonly veil: RefObject<Dimming | null>;
  readonly gone: () => void;
}) {
  const { happened, signIn } = usePage();
  const title = useId();
  // Its tab and card, which move as one.
  const whole = useRef<HTMLDivElement>(null);
  const tab = useRef<HTMLButtonElement>(null);
  const arrow = useRef<HTMLSpanElement>(null);
  const card = useRef<HTMLDivElement>(null);
  const upper = useRef<HTMLDivElement>(null);
  const lower = useRef<HTMLDivElement>(null);
  const held = useRef<HTMLDivElement>(null);
  const now = menuShown(place);
  const [menu, slidAway] = useKeptUntilGone(place.kind === "in_session" && now !== null ? { place, shown: now } : null);
  const leaves = now === null;
  const out = now?.out === true;
  // Whether any of it is out past the page's edge, so it casts a shadow.
  const [lifted, setLifted] = useState(out);
  // Whether a finger has it past halfway; null while none pulls it.
  const [pulledPast, setPulledPast] = useState<boolean | null>(null);
  if (out && !lifted) {
    setLifted(true);
  }
  const slides = useChanged(whole, "transform", SLIDES, [out, leaves], () => {
    if (!out) {
      setLifted(false);
      setPulledPast(null);
      gone();
    }
    if (leaves) {
      slidAway();
    }
  });
  usePull(whole, tab, {
    able: !under && !leaves,
    out,
    moved: (share) => {
      const width = whole.current?.offsetWidth ?? 0;
      slides.at(`translateX(${(1 - share) * width}px)`);
      veil.current?.at(share);
      setLifted(true);
      setPulledPast(share > HALFWAY);
    },
    letGo: (goesOut) => {
      slides.letGo();
      veil.current?.letGo();
      setPulledPast(null);
      happened({ kind: "menu_pulled", out: goesOut });
    },
  });
  // Its session may end under the finger. Pulled from shut, the page never came to be dimmed, so nothing else lets it go.
  useEffect(() => {
    if (leaves) {
      veil.current?.letGo();
    }
  }, [leaves, veil]);
  const pointsBack = pulledPast ?? out;
  useChanged(arrow, "transform", TURNS, [pointsBack]);
  const open = menu?.shown.open ?? null;
  const folds = useFolds(open, { language: menu?.shown.speaks ?? null });
  // As a row opens, the card's middle stays put: its two ends keep their size and move apart.
  const half = () => (card.current?.offsetHeight ?? 0) / 2;
  useSent(
    () => [
      [upper.current, -half()],
      [held.current, -half()],
      [lower.current, half()],
    ],
    folds,
  );
  if (menu === null) {
    return null;
  }
  const { shown } = menu;
  return (
    <div className={under ? "menu under" : "menu"} inert={under || leaves}>
      <div
        className={["menu-whole", ...(leaves ? ["leaves"] : out ? ["out"] : []), ...(lifted ? ["lifted"] : [])].join(
          " ",
        )}
        role="dialog"
        aria-modal={out ? true : undefined}
        aria-labelledby={title}
        ref={whole}
      >
        <button
          type="button"
          className="menu-tab"
          aria-label="Menu"
          aria-description={shown.micOn ? "Mic on" : "Mic off"}
          aria-expanded={out}
          onClick={() => happened({ kind: "menu_pulled", out: !out })}
          ref={tab}
        >
          <span className={shown.micOn ? "menu-tab-shape mic-on" : "menu-tab-shape"}>
            {shown.micOn ? <TabMicIcon /> : <TabMicOffIcon />}
            <span className={pointsBack ? "menu-arrow back" : "menu-arrow"} ref={arrow}>
              <TabArrowIcon />
            </span>
          </span>
        </button>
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
                open={open}
                folds={folds}
                tapped={(row) => happened(row === "mic" ? { kind: "mic_tapped" } : { kind: "menu_row_tapped", row })}
                rows={shown.rows.flatMap((row) => rowOf(row, menu.place, shown, signIn))}
              />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

// The row `name` of the Menu on `place`; none for Credits until the Account is known.
function rowOf(
  name: MenuRow | "mic",
  place: PlaceOf<"in_session">,
  { speaks, micOn }: MenuShown,
  signIn: SignIn,
): readonly RowShown<MenuRow | "mic">[] {
  const row = (icon: ReactNode, label: string, end: ReactNode, opens: ReactNode) => [
    { name, icon, label, danger: name === "end", end, opens },
  ];
  switch (name) {
    case "language":
      return row(<LanguageIcon />, "My language", speaks, <LanguageChoices speaks={place.speaks} />);
    case "mic":
      return row(<MicIcon />, "Mic", <Switch on={micOn} />, null);
    case "invite":
      return row(<InviteIcon />, "Invite people", null, <InviteLink place={place} />);
    case "credits":
      return creditsRow(signIn);
    case "end":
      return row(<EndSessionIcon />, "End session", null, <EndSession />);
    case "member":
      return row(<BecomeMemberIcon />, "Become a Member", null, <BecomeAMember place={place} then={null} />);
  }
}

function EndSession() {
  const { happened } = usePage();
  return (
    <RowSays line="This ends it for everyone." note={null}>
      <DangerButton onClick={() => happened({ kind: "end_confirmed" })}>End for everyone</DangerButton>
    </RowSays>
  );
}
