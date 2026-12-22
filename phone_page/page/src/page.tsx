// The Phone page's thin runner: it hands what the pure piece decides to its World and draws the place it gives,
// deciding nothing itself (CODING_STANDARDS.md, functional core, imperative shell).
import { type ReactNode, useEffect, useRef, useState } from "react";
import { createRoot, type Root } from "react-dom/client";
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
import { type Timed, useCameIn } from "./motion";
import { NamingForm, SpeaksRows } from "./panels";
import { Calm, DangerButton, MainButton, PlaceTitle, QuietButton, Row, Rows, TextField } from "./parts";
import { FirstDrawGiven, overThePage, PopUp, useKept } from "./pop_up";
import {
  aboutSession,
  copyLinkLabel,
  endedShown,
  endSessionLine,
  footShown,
  groupChoice,
  type Happening,
  invitedShown,
  inviteShown,
  lostShown,
  type Menu,
  type MenuRow,
  membershipShown,
  menuRows,
  namingCard,
  next,
  nextPopUp,
  nextSignIn,
  opened,
  type Place,
  type PlaceOf,
  type PlacePopUp,
  type PopUpHappening,
  type PopUpOpen,
  popUpOpenAt,
  popUpTitle,
  type ReceiptLine,
  receiptLines,
  refundShown,
  type SignIn,
  type SignInHappening,
  type SignInStep,
  type Step,
  signInMark,
  signInOpened,
  signInShown,
  startShown,
  startTapped,
  unansweredShown,
  WORDS,
  waitingShown,
} from "./pure_piece";
import { circleNamed, SessionView } from "./session_view";
import { MS_PER_SECOND, tokenNumber } from "./token_values";
import type { MakeWorld, World } from "./world";
import "./page.css";

// The page as opened: where it is drawn, the World it is in, and all that decides what it shows, as last taken.
let root: Root;
let world: World;
let place: Place;
let signIn: SignIn;
let popUp: PopUpOpen;
// Whether it is drawn yet: only once its World has played what it opens on.
let drawn: boolean;

function happen(happening: Happening): void {
  take(next(place, happening));
}

function take(step: Step): void {
  const ending = step.place.kind === "session_ended" && place.kind !== "session_ended";
  place = step.place;
  draw();
  if (ending) {
    happenToSignIn({ kind: "session_ended" });
  }
  for (const effect of step.effects) {
    world.carryOut(effect);
  }
}

function happenToPopUp(happening: PopUpHappening): void {
  const step = nextPopUp(popUp, happening);
  popUp = step.popUp;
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
  const signingOut = signIn.kind === "signed_in" && step.signIn.kind !== "signed_in";
  signIn = step.signIn;
  draw();
  if (signingOut) {
    happen({ kind: "signed_out" });
  }
  for (const effect of step.effects) {
    world.carryOut(effect);
  }
}

// Draws the place, the sign-in and what is open, each as last taken.
function draw(): void {
  if (!drawn) {
    return;
  }
  const at = popUpOpenAt(place, signIn, popUp);
  world.shows({ place: place.kind, signIn: signIn.kind, popUp: at });
  root.render(
    <ClockGiven value={world.clock}>
      <FirstDrawGiven>
        <Page place={place} signIn={signIn} />
        <PopUpOfPlace place={place} signIn={signIn} at={at} />
        <PageMenu place={place} signIn={signIn} at={at} />
      </FirstDrawGiven>
    </ClockGiven>,
  );
}

// Whether `at` is a pop-up a place's own row opens, rather than the menu or nothing.
function isOfPlace(at: PopUpOpen): at is PlacePopUp {
  return at === "group" || at === "new_group" || at === "place_language";
}

function Page({ place, signIn }: { readonly place: Place; readonly signIn: SignIn }) {
  // The waiting card stays one place from the first answer until its tap, so it shrinks into the button in place.
  if (waitingShown(place, world.clock.now()) !== null) {
    return <Waiting place={place} />;
  }
  // A page not yet told what to show shows its title alone, rather than a button or card that may vanish.
  const unanswered = unansweredShown(place, signIn);
  if (unanswered !== null) {
    return (
      <main className="start">
        <PlaceTitle line={unanswered.line}>{unanswered.title}</PlaceTitle>
      </main>
    );
  }
  switch (place.kind) {
    case "start":
      return <Start place={place} signIn={signIn} />;
    // Each shows the waiting card or the title alone, above.
    case "starting":
    case "starting_up":
    case "joining":
      return null;
    case "session_ended":
      return <Ended place={place} signIn={signIn} />;
    case "session_lost":
      return <Lost place={place} />;
    case "in_session": {
      if (invitedShown(place) !== null) {
        return <Invited place={place} />;
      }
      const foot = footShown(place);
      return (
        <main className="session">
          <SessionView place={place} tapped={(bubble) => happen({ kind: "circle_tapped", bubble })} glides />
          <SessionFoot
            note={foot?.kind === "note" ? foot.text : null}
            button={foot?.kind === "mic" ? foot.button : null}
            tapped={() => happen({ kind: "record_tapped" })}
          />
          <NamingCard place={place} />
        </main>
      );
    }
  }
}

// The foot of the session, over its feed wherever that is scrolled: a note of how its connection stands, a button to
// carry on with, both, or neither.
function SessionFoot({
  note,
  button,
  tapped,
}: {
  readonly note: string | null;
  readonly button: string | null;
  readonly tapped: () => void;
}) {
  return (
    <div className="session-foot" role="status">
      {note === null && button === null ? null : (
        <FootItem key={note}>
          {note === null ? null : <Calm>{note}</Calm>}
          {button === null ? null : <MainButton onClick={tapped}>{button}</MainButton>}
        </FootItem>
      )}
    </div>
  );
}

// What the foot shows, fading in as it comes.
function FootItem({ children }: { readonly children: ReactNode }) {
  const item = useRef<HTMLDivElement>(null);
  useCameIn(item, { opacity: 0 }, FOOT_COMES);
  return (
    <div className="session-foot-item" ref={item}>
      {children}
    </div>
  );
}
const FOOT_COMES: Timed = { lasts: "--motion-fade-in", waits: [], eases: "slowing" };

// A session the page lost, on the session's place: its feed as it was, then, wherever that is scrolled, why, and Try
// again, which gets back in.
function Lost({ place }: { readonly place: PlaceOf<"session_lost"> }) {
  const shown = lostShown(place);
  return (
    <main className="session">
      {shown.feed === null ? null : <SessionView place={shown.feed} tapped={null} glides={false} />}
      <SessionFoot note={shown.line} button={shown.back} tapped={() => happen({ kind: "back_in_tapped" })} />
    </main>
  );
}

// Start. Signed out: what Voicewell does, and Continue with Google. Signed in: the Group and My language rows, each
// opening its own pop-up, and Start session. Either way, any problem as a calm message above.
function Start({ place, signIn }: { readonly place: PlaceOf<"start">; readonly signIn: SignIn }) {
  const shown = startShown(place, signIn);
  if (shown === null) {
    return null;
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
          name={ROW_OF.group}
          onClick={() => happenToPopUp({ kind: "group_row_tapped" })}
        />
        <LanguageRow speaks={shown.speaks} />
      </Rows>
      <MainButton onClick={() => happen(startTapped(signIn, world.clock.now()))}>{shown.start}</MainButton>
    </main>
  );
}

// The My language row on Start and You're invited, showing the language chosen, by name, and opening its pop-up.
function LanguageRow({ speaks }: { readonly speaks: string | null }) {
  return (
    <Row
      icon={<LanguageIcon />}
      label={WORDS.myLanguage}
      {...(speaks === null ? {} : { value: speaks })}
      end="opens"
      name={ROW_OF.place_language}
      onClick={() => happenToPopUp({ kind: "language_row_tapped" })}
    />
  );
}

// The name of the row each pop-up of a place grows from.
const ROW_OF: { readonly [Shown in PlacePopUp]: string } = {
  group: "group",
  new_group: "group",
  place_language: "place_language",
};

const leftPopUp = () => happenToPopUp({ kind: "pop_up_left" });

// The pop-up a place's own row opens, over the page, while it is open `at` and as it shrinks back into its row.
function PopUpOfPlace({
  place,
  signIn,
  at,
}: {
  readonly place: Place;
  readonly signIn: SignIn;
  readonly at: PopUpOpen;
}) {
  const own = isOfPlace(at) ? { at, title: popUpTitle(place, signIn, at) } : null;
  const [shown, gone, times] = useKept(own);
  if (shown === null) {
    return null;
  }
  return (
    <OverThePage
      key={times}
      from={ROW_OF[shown.at]}
      open={own !== null}
      title={shown.title}
      left={leftPopUp}
      closed={gone}
    >
      {shown.at === "group" ? (
        <GroupRows signIn={signIn} />
      ) : shown.at === "new_group" ? (
        <NewGroupForm />
      ) : place.kind === "start" || place.kind === "in_session" ? (
        <SpeaksRows speaks={place.speaks} chose={(language) => happenToPopUp({ kind: "language_chosen", language })} />
      ) : null}
    </OverThePage>
  );
}

// A pop-up titled `title` over the page, grown from what is named `from`: a tap on the page around it is `left`.
function OverThePage({
  from,
  open,
  title,
  left,
  closed,
  children,
}: {
  readonly from: string;
  readonly open: boolean;
  readonly title: string;
  readonly left: () => void;
  readonly closed: () => void;
  readonly children: ReactNode;
}) {
  return (
    <PopUp
      from={from}
      open={open}
      placed={overThePage}
      title={title}
      back={null}
      veiled
      alsoLive={null}
      left={left}
      closed={closed}
    >
      {children}
    </PopUp>
  );
}

// Start's Groups: the Account's, the chosen one ticked, then New Group, a button that turns them into its form.
function GroupRows({ signIn }: { readonly signIn: SignIn }) {
  const groups = groupChoice(signIn);
  if (groups === null) {
    return <Calm>{WORDS.findingGroups}</Calm>;
  }
  return (
    <>
      <Rows>
        {groups.map(({ id, name, chosen }) => (
          <Row
            key={id}
            label={name}
            end={chosen ? "chosen" : undefined}
            onClick={() => happenToPopUp({ kind: "group_chosen", group: { id, name } })}
          />
        ))}
      </Rows>
      <QuietButton onClick={() => happenToPopUp({ kind: "new_group_tapped" })}>{WORDS.newGroup}</QuietButton>
    </>
  );
}

// Start's New Group form: a name, and Make Group.
function NewGroupForm() {
  return (
    <form
      className="pop-up-form"
      onSubmit={(event) => {
        event.preventDefault();
        const name = String(new FormData(event.currentTarget).get("name") ?? "");
        happenToPopUp({ kind: "group_named", name });
      }}
    >
      <TextField placeholder={WORDS.groupName} name="name" autoCapitalize="words" />
      <MainButton>{WORDS.makeGroup}</MainButton>
    </form>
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

// You're invited: a Guest's way into a running session. Its title, a calm line, the My language row, opening its own
// pop-up, and Join, which joins and starts the mic.
function Invited({ place }: { readonly place: PlaceOf<"in_session"> }) {
  const shown = invitedShown(place);
  if (shown === null) {
    return null;
  }
  return (
    <main className="start">
      <PlaceTitle line={shown.line}>{shown.title}</PlaceTitle>
      <Rows>
        <LanguageRow speaks={shown.speaks} />
      </Rows>
      <MainButton onClick={() => happen({ kind: "join_tapped" })}>{shown.join}</MainButton>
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
            <Row
              label={WORDS.receipt}
              end={shown.receipt.unfolded ? "unfolded" : "folded"}
              onClick={() => happen({ kind: "receipt_tapped" })}
            />
            {shown.receipt.unfolded ? <ReceiptLines receipt={shown.receipt.lines} /> : null}
          </Rows>
        </>
      )}
      <MainButton onClick={() => happen(startTapped(signIn, world.clock.now()))}>{shown.start}</MainButton>
    </main>
  );
}

// The naming card, grown from the tapped Voice circle, which it snaps back onto as it closes.
function NamingCard({ place }: { readonly place: PlaceOf<"in_session"> }) {
  const card = namingCard(place);
  if (card === null) {
    return null;
  }
  return (
    <OverThePage
      key={card.bubble}
      from={circleNamed(card.bubble)}
      open={card.open}
      title={WORDS.whoIsThis}
      left={() => happen({ kind: "naming_closed" })}
      closed={() => happen({ kind: "naming_gone" })}
    >
      <NamingForm said={card.said.join(" ")} name={card.name} saved={(name) => happen({ kind: "name_saved", name })} />
    </OverThePage>
  );
}

// The one menu, on every place: its button, ringed while the mic is on, grown into the rows the place offers, and one
// row's own page grown over them from that row, as open `at`.
function PageMenu({ place, signIn, at }: { readonly place: Place; readonly signIn: SignIn; readonly at: PopUpOpen }) {
  const menu = isOfPlace(at) ? "closed" : at;
  const page = menu === "closed" || menu === "rows" ? null : menu;
  return (
    <MenuShown
      open={menu !== "closed"}
      recording={place.kind === "in_session" && place.recorder.kind === "recording"}
      kept={world.opening.menuPlace}
      keep={world.keepMenuPlace}
      rows={{
        title: popUpTitle(place, signIn, "rows"),
        children: <MenuOpen place={place} signIn={signIn} at="rows" />,
      }}
      page={
        page === null
          ? null
          : {
              key: page,
              from: page,
              title: popUpTitle(place, signIn, page),
              children: <MenuOpen place={place} signIn={signIn} at={page} />,
            }
      }
      back={backInMenu}
      tapped={tappedMenu}
      left={leftPopUp}
    />
  );
}

const tappedMenu = () => happenToPopUp({ kind: "menu_tapped" });
const backInMenu = () => happenToPopUp({ kind: "menu_back_tapped" });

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
                          name={row}
                          onClick={() => happenToPopUp({ kind: "menu_row_tapped", row })}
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
        <SpeaksRows speaks={place.speaks} chose={(language) => happenToPopUp({ kind: "language_chosen", language })} />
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
          <DangerButton onClick={() => happenToPopUp({ kind: "menu_end_confirmed" })}>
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
    case "refund": {
      const refund = refundShown(place, signIn);
      return refund === null ? null : (
        <>
          <Calm>{refund.line}</Calm>
          {refund.offered ? (
            <>
              <DangerButton onClick={() => happenToSignIn({ kind: "refund_tapped" })}>{WORDS.refund}</DangerButton>
              <QuietButton onClick={backInMenu}>{WORDS.cancel}</QuietButton>
            </>
          ) : null}
          {refund.note === null ? null : <Calm>{refund.note}</Calm>}
        </>
      );
    }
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

visibleHeightFollowed();

/** @public
 * Opens the Phone page in `#page`, in the World `makeWorld` makes, first drawing it as that World has it open, once its
 * styles have loaded. One page is open at a time: the function it gives closes it, leaving nothing of it.
 */
export function openPage(makeWorld: MakeWorld): () => void {
  let closed = false;
  // What a World still tells a page once closed is meant for no other.
  const whileOpen =
    <Told,>(happen: (happening: Told) => void) =>
    (happening: Told) => {
      if (!closed) {
        happen(happening);
      }
    };
  let close = () => {};
  const open = whileOpen(() => {
    drawn = false;
    root = createRoot(document.getElementById("page") as HTMLElement);
    world = makeWorld({ happened: whileOpen(happen), signInHappened: whileOpen(happenToSignIn) });
    const { address, languages, keptMark, keptStart, keptSignIn, oldSignIns } = world.opening;
    const signedIn = signInOpened(keptSignIn, keptStart, oldSignIns);
    const placed = opened(address, languages, keptMark, keptStart);
    ({ signIn } = signedIn);
    ({ place } = placed);
    ({ popUp } = world.opening);
    for (const effect of [...signedIn.effects, ...placed.effects]) {
      world.carryOut(effect);
    }
    world.opened(() => {
      drawn = true;
      draw();
    });
    close = () => root.unmount();
  });
  // Built, the page's script may run before its styles have loaded, with no sizes or timings to draw by.
  const styles = document.querySelector<HTMLLinkElement>("link[rel=stylesheet]");
  if (styles !== null && styles.sheet === null) {
    styles.addEventListener("load", open, { once: true });
  } else {
    open(null);
  }
  return () => {
    closed = true;
    close();
  };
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
