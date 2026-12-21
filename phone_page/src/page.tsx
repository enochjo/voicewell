// The Phone page's thin runner: it hands what the pure piece decides to its World and draws the place it gives,
// deciding nothing itself (CODING_STANDARDS.md, functional core, imperative shell).
import { type ReactNode, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { ClockGiven } from "./clock";
import {
  BecomeMemberIcon,
  BuyIcon,
  CreditsIcon,
  EndSessionIcon,
  GroupIcon,
  InviteIcon,
  LanguageIcon,
  MicIcon,
  ReceiptIcon,
  RefundIcon,
  SignOutIcon,
  TrashIcon,
} from "./icons";
import { InviteContent, WaitingCard } from "./inviting";
import { Menu as MenuShown } from "./menu";
import { NamingForm, SpeaksRows } from "./panels";
import {
  Calm,
  DangerButton,
  MainButton,
  overThePage,
  PlaceTitle,
  PopUp,
  QuietButton,
  Row,
  Rows,
  TextField,
  useKept,
} from "./parts";
import {
  aboutSession,
  copyLinkLabel,
  endedShown,
  endSessionLine,
  groupChoice,
  type Happening,
  invitedShown,
  inviteShown,
  lostShown,
  type Menu,
  type MenuHappening,
  type MenuRow,
  membershipShown,
  menuOpenAt,
  menuRows,
  menuTitle,
  namingCard,
  next,
  nextMenu,
  nextSignIn,
  opened,
  type Place,
  type PlaceOf,
  type ReceiptLine,
  receiptLines,
  type SignIn,
  type SignInHappening,
  type SignInStep,
  type Step,
  signInMark,
  signInOpened,
  signInShown,
  startShown,
  startTapped,
  WORDS,
  waitingShown,
} from "./pure_piece";
import { SessionView } from "./session_view";
import { MS_PER_SECOND, tokenNumber } from "./token_values";
import type { MakeWorld, World } from "./world";
import "./page.css";

const root = createRoot(document.getElementById("page") as HTMLElement);
let world: World;
let place: Place;
let signIn: SignIn;
let menu: Menu = "closed";

function happen(happening: Happening): void {
  take(next(place, happening));
}

function take(step: Step): void {
  const ending = step.place.kind === "session_ended" && place?.kind !== "session_ended";
  place = step.place;
  draw();
  if (ending) {
    happenToSignIn({ kind: "session_ended" });
  }
  for (const effect of step.effects) {
    world.carryOut(effect);
  }
}

function happenToMenu(happening: MenuHappening): void {
  const step = nextMenu(menu, happening);
  menu = step.menu;
  draw();
  if (step.happening !== null) {
    happen(step.happening);
  }
  if (step.signInHappening !== null) {
    happenToSignIn(step.signInHappening);
  }
}

function happenToSignIn(happening: SignInHappening): void {
  takeSignIn(nextSignIn(signIn, happening));
}

function takeSignIn(step: SignInStep): void {
  signIn = step.signIn;
  draw();
  for (const effect of step.effects) {
    world.carryOut(effect);
  }
}

// Draws the place, the sign-in and the menu, each as last taken; nothing is drawn before the place and sign-in are.
function draw(): void {
  if (place !== undefined && signIn !== undefined) {
    world.shows({ place: place.kind, signIn: signIn.kind, menu: menuOpenAt(place, signIn, menu) });
    root.render(
      <ClockGiven value={world.clock}>
        <Page place={place} signIn={signIn} />
        <PageMenu place={place} signIn={signIn} menu={menu} />
      </ClockGiven>,
    );
  }
}

function Page({ place, signIn }: { readonly place: Place; readonly signIn: SignIn }) {
  // The waiting card stays one place from the first answer until its tap, so it shrinks into the button in place.
  if (waitingShown(place, world.clock.now()) !== null) {
    return <Waiting place={place} />;
  }
  switch (place.kind) {
    case "start":
      return <Start place={place} signIn={signIn} />;
    // A page not yet told whether the session it waits on is ready shows nothing rather than a card that may vanish.
    case "starting":
    case "starting_up":
    case "joining":
      return <main className="session" />;
    case "session_ended":
      return <Ended place={place} signIn={signIn} />;
    case "session_lost":
      return <Lost place={place} />;
    case "in_session":
      if (invitedShown(place) !== null) {
        return <Invited place={place} />;
      }
      return (
        <main className="session">
          <SessionView
            place={place}
            tapped={(bubble, from) => {
              namingFrom = from;
              happen({ kind: "circle_tapped", bubble });
            }}
            glides
          />
          <NamingCard place={place} />
        </main>
      );
  }
}

// A session the page lost, on the session's place: its feed as it was, then why, and Try again, which gets back in.
function Lost({ place }: { readonly place: PlaceOf<"session_lost"> }) {
  const shown = lostShown(place);
  return (
    <main className="session">
      {shown.feed === null ? null : <SessionView place={shown.feed} tapped={null} glides={false} />}
      <div className="lost" role="status">
        <Calm>{shown.line}</Calm>
        <MainButton onClick={() => happen({ kind: "back_in_tapped" })}>{shown.back}</MainButton>
      </div>
    </main>
  );
}

// Start. Signed out: what Voicewell does, and Continue with Google. Signed in: the Group and My language rows, each
// growing its own pop-up, and Start session. Either way, any problem as a calm message above.
function Start({ place, signIn }: { readonly place: PlaceOf<"start">; readonly signIn: SignIn }) {
  const popUp = usePoppedUp<"group" | "speaks">();
  const shown = startShown(place, signIn);
  if (shown === null) {
    return <main className="start" />;
  }
  const problem = shown.problem === null ? null : <Calm>{shown.problem}</Calm>;
  if (shown.kind === "signed_out") {
    return (
      <main className="start">
        <PlaceTitle line={shown.line}>{shown.title}</PlaceTitle>
        {problem}
        <GoogleButton clientId={shown.googleClientId} />
      </main>
    );
  }
  return (
    <main className="start">
      <PlaceTitle line={shown.problem}>{shown.title}</PlaceTitle>
      <Rows>
        <Row
          icon={<GroupIcon />}
          label={WORDS.group}
          {...(shown.group === null ? {} : { value: shown.group })}
          end="opens"
          onClick={(from) => {
            happenToSignIn({ kind: "group_row_tapped" });
            popUp.show("group", from);
          }}
        />
        <Row
          icon={<LanguageIcon />}
          label={WORDS.myLanguage}
          {...(shown.speaks === null ? {} : { value: shown.speaks })}
          end="opens"
          onClick={(from) => popUp.show("speaks", from)}
        />
      </Rows>
      <MainButton onClick={() => happen(startTapped(signIn, world.clock.now()))}>{shown.start}</MainButton>
      {popUp.shown === null ? null : popUp.shown.asks === "group" ? (
        <GroupPopUp key={popUp.shown.times} signIn={signIn} row={popUp.shown} />
      ) : (
        <SpeaksPopUp key={popUp.shown.times} speaks={place.speaks} row={popUp.shown} />
      )}
    </main>
  );
}

// A pop-up over the page as it is shown: the element it grows `from`, whether it is still `open`, how it is told to
// `close`, and `closed`, told once it has shrunk away.
interface OverThePageShown {
  readonly from: HTMLElement;
  readonly open: boolean;
  readonly close: () => void;
  readonly closed: () => void;
}

/**
 * A pop-up a place grows from one of its rows, as it `asks`: `shown`, kept while it closes, with how many `times` it
 * has been shown afresh, so one shown again while closing grows anew; null once gone. `show` grows it from the row.
 */
function usePoppedUp<Asks>(): {
  readonly shown: (OverThePageShown & { readonly asks: Asks; readonly times: number }) | null;
  readonly show: (asks: Asks, from: HTMLElement) => void;
} {
  const [asking, setAsking] = useState<{ readonly asks: Asks; readonly from: HTMLElement } | null>(null);
  const [kept, gone, times] = useKept(asking);
  return {
    shown: kept === null ? null : { ...kept, times, open: asking !== null, close: () => setAsking(null), closed: gone },
    show: (asks, from) => setAsking({ asks, from }),
  };
}

// A pop-up over the page, as `shown`, titled `title`: a tap on the page around it closes it.
function OverThePage({
  shown,
  title,
  children,
}: {
  readonly shown: OverThePageShown;
  readonly title: string;
  readonly children: ReactNode;
}) {
  return (
    <PopUp
      from={shown.from}
      open={shown.open}
      placed={overThePage(shown.from)}
      title={title}
      back={null}
      veiled
      alsoLive={null}
      left={shown.close}
      closed={shown.closed}
    >
      {children}
    </PopUp>
  );
}

// The My language pop-up grown from a My language row, on Start and You're invited, as the menu's is: choosing a
// language makes it My language, and the pop-up closes.
function SpeaksPopUp({ speaks, row }: { readonly speaks: string | null; readonly row: OverThePageShown }) {
  return (
    <OverThePage shown={row} title={WORDS.myLanguage}>
      <SpeaksRows
        speaks={speaks}
        chose={(language) => {
          happen({ kind: "speaks_chosen", language });
          row.close();
        }}
      />
    </OverThePage>
  );
}

// Start's Group pop-up: the Account's Groups, the chosen one ticked, then New Group, a button that turns it into the
// New Group form; an Account with none opens straight to the form.
function GroupPopUp({ signIn, row }: { readonly signIn: SignIn; readonly row: OverThePageShown }) {
  const choice = groupChoice(signIn);
  const [making, setMaking] = useState(choice.making);
  return (
    <OverThePage shown={row} title={making ? WORDS.newGroup : WORDS.group}>
      {making ? (
        <form
          className="pop-up-form"
          onSubmit={(event) => {
            event.preventDefault();
            happenToSignIn({ kind: "group_named", name: String(new FormData(event.currentTarget).get("name") ?? "") });
            row.close();
          }}
        >
          <TextField placeholder={WORDS.groupName} name="name" autoCapitalize="words" />
          <MainButton>{WORDS.makeGroup}</MainButton>
        </form>
      ) : choice.groups === null ? (
        <Calm>{WORDS.findingGroups}</Calm>
      ) : (
        <>
          <Rows>
            {choice.groups.map((group) => (
              <Row
                key={group.id}
                label={group.name}
                end={group.chosen ? "chosen" : undefined}
                onClick={() => {
                  happenToSignIn({ kind: "group_chosen", group: { id: group.id, name: group.name } });
                  row.close();
                }}
              />
            ))}
          </Rows>
          <QuietButton onClick={() => setMaking(true)}>{WORDS.newGroup}</QuietButton>
        </>
      )}
    </OverThePage>
  );
}

// Google's sign-in button where a Guest is asked to sign in; nothing once signed in, or while the page waits.
function SignInPart({ signIn }: { readonly signIn: SignIn }) {
  const shown = signInShown(signIn);
  return shown?.kind === "google_button" ? <GoogleButton clientId={shown.googleClientId} /> : null;
}

// Google's sign-in button for the client `clientId`, as the World shows it, whose ID token comes back as
// google_signed_in.
function GoogleButton({ clientId }: { readonly clientId: string }) {
  const parent = useRef<HTMLDivElement>(null);
  useEffect(() => world.showGoogleButton(parent.current as HTMLDivElement, clientId), [clientId]);
  return <div ref={parent} className="google-button" />;
}

// The waiting place on `place`: the waiting card centred, redrawn every --bar-step as it fills, which its fill slides
// over; once ready, Start session or Join, whose tap starts the session and the mic.
function Waiting({ place }: { readonly place: Place }) {
  const [, redrawn] = useState(0);
  const waiting = waitingShown(place, world.clock.now());
  const filling = waiting?.kind === "filling";
  useEffect(() => {
    if (!filling) {
      return;
    }
    const every = tokenNumber(document.documentElement, "--bar-step");
    return world.clock.every(every / MS_PER_SECOND, () => redrawn((times) => times + 1));
  }, [filling]);
  if (waiting === null) {
    return null;
  }
  const link = inviteShown(place, world.opening.address);
  return (
    <main className="waiting-place">
      <WaitingCard
        waiting={waiting}
        link={link}
        copyLabel={copyLinkLabel(place)}
        share={() => (link === null ? undefined : happen({ kind: "share_link_tapped", link }))}
        copy={() => (link === null ? undefined : happen({ kind: "copy_link_tapped", link }))}
        tapped={() => happen({ kind: "record_tapped" })}
      />
    </main>
  );
}

// You're invited: a Guest's way into a running session. Its title, a calm line, the My language row, growing its own
// pop-up, and Join, which joins and starts the mic.
function Invited({ place }: { readonly place: PlaceOf<"in_session"> }) {
  const popUp = usePoppedUp<"speaks">();
  const shown = invitedShown(place);
  if (shown === null) {
    return null;
  }
  return (
    <main className="start">
      <PlaceTitle line={shown.line}>{shown.title}</PlaceTitle>
      <Rows>
        <Row
          icon={<LanguageIcon />}
          label={WORDS.myLanguage}
          {...(shown.speaks === null ? {} : { value: shown.speaks })}
          end="opens"
          onClick={(from) => popUp.show("speaks", from)}
        />
      </Rows>
      <MainButton onClick={() => happen({ kind: "join_tapped" })}>{shown.join}</MainButton>
      {popUp.shown === null ? null : <SpeaksPopUp key={popUp.shown.times} speaks={place.speaks} row={popUp.shown} />}
    </main>
  );
}

// One Receipt, a short line per figure, its total bold.
function ReceiptLines({ receipt }: { readonly receipt: readonly ReceiptLine[] }) {
  return (
    <>
      {receipt.map((line) =>
        line.kind === "note" ? (
          <Row key={line.label} label={line.label} />
        ) : (
          <Row
            key={line.label}
            label={line.label}
            value={line.value}
            {...(line.kind === "total" ? { look: "total" } : {})}
          />
        ),
      )}
    </>
  );
}

// Ended. The Host's: what this session cost and the Credits left, then its whole Receipt, folded, then Start another
// session. A Guest's: that it has ended, and Become a Member unless the Guest is a Member already.
function Ended({ place, signIn }: { readonly place: PlaceOf<"session_ended">; readonly signIn: SignIn }) {
  const [unfolded, setUnfolded] = useState(false);
  const shown = endedShown(place);
  if (shown.kind === "guest") {
    return (
      <main className="ended" role="status">
        <PlaceTitle line={shown.line}>{shown.title}</PlaceTitle>
        {shown.becomeMember ? <BecomeAMember place={place} signIn={signIn} /> : null}
      </main>
    );
  }
  return (
    <main className="ended" role="status">
      <PlaceTitle>{shown.title}</PlaceTitle>
      {shown.receipt === null ? null : (
        <>
          <Rows>
            <Row icon={<ReceiptIcon />} label={WORDS.sessionCost} value={shown.receipt.cost} />
            <Row icon={<CreditsIcon />} label={WORDS.creditsLeft} value={shown.receipt.creditsLeft} />
          </Rows>
          <Rows>
            <Row label={WORDS.receipt} end={unfolded ? "unfolded" : "folded"} onClick={() => setUnfolded(!unfolded)} />
            {unfolded ? <ReceiptLines receipt={shown.receipt.lines} /> : null}
          </Rows>
        </>
      )}
      <MainButton onClick={() => happen(startTapped(signIn, world.clock.now()))}>{shown.start}</MainButton>
    </main>
  );
}

// The Voice circle last tapped, which the naming card grows from and snaps back onto.
let namingFrom: HTMLElement | null = null;

// The naming card, grown from the tapped Voice circle; the name saved, if any, is told once it has snapped back.
function NamingCard({ place }: { readonly place: PlaceOf<"in_session"> }) {
  const card = namingCard(place);
  if (card === null || namingFrom === null) {
    return null;
  }
  return <NamingPopUp key={place.naming?.id} from={namingFrom} said={card.said.join(" ")} name={card.name} />;
}

function NamingPopUp({
  from,
  said,
  name,
}: {
  readonly from: HTMLElement;
  readonly said: string;
  readonly name: string;
}) {
  // The pure piece keeps the card until it is told, once the card has shrunk away, so the card closes on its own.
  const [open, setOpen] = useState(true);
  const saved = useRef<string | null>(null);
  const shown: OverThePageShown = {
    from,
    open,
    close: () => setOpen(false),
    closed: () =>
      happen(saved.current === null ? { kind: "naming_closed" } : { kind: "name_saved", name: saved.current }),
  };
  return (
    <OverThePage shown={shown} title={WORDS.whoIsThis}>
      <NamingForm
        said={said}
        name={name}
        saved={(name) => {
          saved.current = name;
          shown.close();
        }}
      />
    </OverThePage>
  );
}

// The row of the open menu last tapped, which its own page grows from and shrinks back into.
let menuPageFrom: HTMLElement | null = null;

// The one menu, on every place: its button, ringed while the mic is on, grown into the rows the place offers, and one
// row's own page grown over them from that row.
function PageMenu({ place, signIn, menu }: { readonly place: Place; readonly signIn: SignIn; readonly menu: Menu }) {
  const at = menuOpenAt(place, signIn, menu);
  const page = at === "closed" || at === "rows" ? null : at;
  return (
    <MenuShown
      open={at !== "closed"}
      recording={place.kind === "in_session" && place.recorder.kind === "recording"}
      kept={world.opening.menuPlace}
      keep={world.keepMenuPlace}
      rows={{
        title: menuTitle(place, signIn, "rows"),
        children: <MenuOpen place={place} signIn={signIn} at="rows" />,
      }}
      page={
        page === null || menuPageFrom === null
          ? null
          : {
              key: page,
              from: menuPageFrom,
              title: menuTitle(place, signIn, page),
              children: <MenuOpen place={place} signIn={signIn} at={page} />,
            }
      }
      back={backInMenu}
      tapped={tappedMenu}
      left={leftMenu}
    />
  );
}

const tappedMenu = () => happenToMenu({ kind: "menu_tapped" });
const leftMenu = () => happenToMenu({ kind: "menu_left" });
const backInMenu = () => happenToMenu({ kind: "menu_back_tapped" });

// Each row's icon: every row of the menu has one.
const ROW_ICONS: { readonly [Shown in MenuRow]: () => ReactNode } = {
  my_language: LanguageIcon,
  mic: MicIcon,
  invite_people: InviteIcon,
  become_member: BecomeMemberIcon,
  end_session: EndSessionIcon,
  credits: CreditsIcon,
  buy_credits: BuyIcon,
  receipts: ReceiptIcon,
  refund: RefundIcon,
  sign_out: SignOutIcon,
  delete_account: TrashIcon,
};

// What the open menu shows: the rows the place offers, the session's over the Account's, or a calm line if none; or
// one row's own page.
function MenuOpen({ place, signIn, at }: { readonly place: Place; readonly signIn: SignIn; readonly at: Menu }) {
  const shown = signInShown(signIn);
  const account = shown?.kind === "signed_in" ? shown : null;
  switch (at) {
    case "closed":
    case "rows": {
      const { session, account: accountRows, calm } = menuRows(place, signIn);
      return (
        <>
          {place.kind === "in_session" && session.length > 0 ? <Calm>{aboutSession(place)}</Calm> : null}
          {calm !== null ? (
            <Calm>{calm}</Calm>
          ) : (
            <div className="row-groups">
              {[session, accountRows].map((rows) =>
                rows.length === 0 ? null : (
                  <Rows key={rows[0]?.row}>
                    {rows.map(({ row, label, value, end, danger }) => {
                      const Icon = ROW_ICONS[row];
                      return (
                        <Row
                          key={row}
                          icon={<Icon />}
                          label={label}
                          {...(value === null ? {} : { value })}
                          end={end ?? undefined}
                          {...(danger ? { look: "danger" } : {})}
                          onClick={(from) => {
                            menuPageFrom = from;
                            happenToMenu({ kind: "menu_row_tapped", row });
                          }}
                        />
                      );
                    })}
                  </Rows>
                ),
              )}
            </div>
          )}
        </>
      );
    }
    case "my_language":
      return place.kind !== "in_session" ? null : (
        <SpeaksRows
          speaks={place.speaks}
          chose={(language) => happenToMenu({ kind: "menu_language_chosen", language })}
        />
      );
    case "invite_people": {
      const link = inviteShown(place, world.opening.address);
      if (link === null) {
        return null;
      }
      return (
        <InviteContent
          link={link}
          copyLabel={copyLinkLabel(place)}
          share={() => happen({ kind: "share_link_tapped", link })}
          copy={() => happen({ kind: "copy_link_tapped", link })}
        />
      );
    }
    case "end_session":
      return (
        <>
          <Calm>{endSessionLine(place)}</Calm>
          <DangerButton onClick={() => happenToMenu({ kind: "menu_end_confirmed" })}>
            {WORDS.endForEveryone}
          </DangerButton>
          <QuietButton onClick={backInMenu}>{WORDS.cancel}</QuietButton>
        </>
      );
    case "become_member":
      return place.kind !== "in_session" ? null : <BecomeAMember place={place} signIn={signIn} />;
    case "credits":
      return account === null ? null : (
        <>
          <Calm>You have {account.credits}.</Calm>
          {account.history.length === 0 ? null : (
            <Rows>
              {account.history.map((line, index) => (
                // The history is shown whole, newest first, so a line's place names it.
                <Row key={index} label={line} />
              ))}
            </Rows>
          )}
        </>
      );
    case "buy_credits":
      return account === null ? null : (
        <>
          <Calm>
            You have {account.credits}.{" "}
            {account.buys.length === 0
              ? "Buying Credits isn't open to your Account yet."
              : "Each offer opens its payment in a tab of its own."}
          </Calm>
          {account.buys.length === 0 ? null : (
            <Rows>
              {account.buys.map((offer, index) => (
                <Row
                  key={offer}
                  label={offer}
                  end="opens"
                  onClick={() => happenToSignIn({ kind: "buy_tapped", offer: index })}
                />
              ))}
            </Rows>
          )}
          {account.buyNote === null ? null : <Calm>{account.buyNote}</Calm>}
        </>
      );
    case "receipts":
      return account === null ? null : account.receipts.length === 0 ? (
        <Calm>{WORDS.noReceipts}</Calm>
      ) : (
        <>
          {account.receipts.map((receipt, index) => (
            // The Receipts are shown whole, newest first, so a Receipt's place names it.
            <Rows key={index} card>
              <ReceiptLines receipt={receiptLines(receipt)} />
            </Rows>
          ))}
        </>
      );
    case "refund":
      return account === null ? null : (
        <>
          <Calm>{WORDS.refundLine}</Calm>
          <DangerButton onClick={() => happenToSignIn({ kind: "refund_tapped" })}>{WORDS.refund}</DangerButton>
          <QuietButton onClick={backInMenu}>{WORDS.cancel}</QuietButton>
          {account.refundNote === null ? null : <Calm>{account.refundNote}</Calm>}
        </>
      );
    case "delete_account":
      return account === null ? null : (
        <>
          <Calm>{WORDS.deleteLine}</Calm>
          <DangerButton onClick={() => happenToSignIn({ kind: "delete_account_tapped" })}>
            {WORDS.deleteAccount}
          </DangerButton>
          <QuietButton onClick={backInMenu}>{WORDS.cancel}</QuietButton>
          {account.deleteNote === null ? null : <Calm>{account.deleteNote}</Calm>}
        </>
      );
  }
}

// Become a Member, on its own page in the menu and on a Guest's Ended alike: the offer, or why it was refused, with
// Google's button while signed out, else Become a Member; or that it is joining, or a Member now.
function BecomeAMember({
  place,
  signIn,
}: {
  readonly place: PlaceOf<"in_session" | "session_ended">;
  readonly signIn: SignIn;
}) {
  const shown = membershipShown(place);
  if (shown === null) {
    return null;
  }
  const mark = signInMark(signIn);
  const asks = shown.kind === "offered" || shown.kind === "refused";
  return (
    <div className="together">
      <Calm>{shown.text}</Calm>
      {!asks ? null : mark === null ? (
        <SignInPart signIn={signIn} />
      ) : (
        <MainButton onClick={() => happen({ kind: "become_member_tapped", signInMark: mark })}>
          {WORDS.becomeMember}
        </MainButton>
      )}
    </div>
  );
}

/** Opens the Phone page in `#page`, in the World `makeWorld` makes; a page opens once. */
export function openPage(makeWorld: MakeWorld): void {
  visibleHeightFollowed();
  world = makeWorld({ happened: happen, signInHappened: happenToSignIn });
  const { address, languages, keptMark, keptStart, keptSignIn } = world.opening;
  takeSignIn(signInOpened(keptSignIn, keptStart));
  take(opened(address, languages, keptMark, keptStart));
}

// Keeps --visible-height to what Safari's visual viewport shows of the page, which the keyboard shrinks while the
// layout viewport stays whole; at its own scale, so zooming in lays nothing out again.
function visibleHeightFollowed(): void {
  const viewport = window.visualViewport;
  if (viewport === null) {
    return;
  }
  const followed = () =>
    document.documentElement.style.setProperty("--visible-height", `${viewport.height * viewport.scale}px`);
  followed();
  viewport.addEventListener("resize", followed);
}
