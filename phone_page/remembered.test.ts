import { describe, expect, test } from "vitest";
import { accountShown } from "./page/src/core/account";
import type { Asked } from "./page/src/core/front_desk";
import type { Happening } from "./page/src/core/happening";
import type { PageHeld } from "./page/src/core/held";
import { rememberedShown } from "./page/src/core/remembered";
import { type PageStep, pageAfter } from "./page/src/core/whole_page";
import type { GroupId, VoiceInGroup, Whose } from "./page/src/wire/front_desk_asks";
import {
  answered,
  askedEarlier,
  asking,
  bookClub,
  groupId,
  SAMS_SIGN_IN,
  samsAccount,
  seeAccount,
  signedInAsSam,
  something,
  voiceId,
} from "./played_page";

const now = (...voices: readonly VoiceInGroup[]) => samsAccount({ voices });
const remembering = (...voices: readonly VoiceInGroup[]) => answered(seeAccount, now(...voices));

function onAccount(...happenings: readonly Happening[]): PageStep {
  return happenings.reduce<PageStep>((step, happening) => pageAfter(step.page, happening), signedInAsSam());
}

const inGroup = (
  group: number,
  { id, name, whose = "nobodys" }: Pick<VoiceInGroup, "name"> & { readonly id: string; readonly whose?: Whose },
) => ({ kind: "voice_in_group", group: groupId(group), id: voiceId(id), name, whose }) as const;
const ann = inGroup(1, { id: "a", name: "Ann" });
const bob = inGroup(2, { id: "b", name: "Bob" });
const bobsNamesake = inGroup(1, { id: "b", name: "Bob" });

describe("Remembered people", () => {
  const everyone = remembering(ann, bobsNamesake, bob);
  const deleteAnn = { kind: "delete_voice", sign_in: SAMS_SIGN_IN, group: groupId(1), voice: voiceId("a") } as const;
  const tapAnn = { kind: "removal_tapped", of: { kind: "delete_voice", voice: ann } } as const;
  const peopleAfter = (...happenings: readonly Happening[]) => rememberedShown(onAccount(...happenings).page);

  test("only those the chosen Group remembers are listed", () => {
    const chosen = peopleAfter(everyone, { kind: "group_chosen", group: bookClub });

    expect(peopleAfter(everyone).map(({ name }) => name)).toEqual(["Ann", "Bob"]);
    expect(chosen).toMatchObject([{ id: "b", name: "Bob", removal: { stage: "offered" } }]);
    expect(peopleAfter(remembering(bob))).toEqual([]);
  });

  test("the first tap says what it deletes, and the second deletes that voice alone", () => {
    const gone = answered(deleteAnn, samsAccount({ voices: [bobsNamesake, bob] }));

    expect(onAccount(everyone, tapAnn).effects).toEqual([]);
    expect(peopleAfter(everyone, tapAnn)).toMatchObject([
      { name: "Ann", removal: { stage: "waiting", says: expect.stringContaining("Ann") } },
      { name: "Bob", removal: { stage: "offered" } },
    ]);
    expect(onAccount(everyone, tapAnn, tapAnn).effects).toEqual([asking(deleteAnn)]);
    expect(peopleAfter(everyone, tapAnn, tapAnn, gone)).toMatchObject([{ name: "Bob" }]);
  });

  test("of two people deleted at once, neither comes back, whichever answer is first", () => {
    const deleteBob = { ...deleteAnn, voice: bobsNamesake.id };
    const tapBob = { kind: "removal_tapped", of: { kind: "delete_voice", voice: bobsNamesake } } as const;
    const both = [everyone, tapAnn, tapAnn, tapBob, tapBob];
    const [annGone, bothGone] = [now(bobsNamesake, bob), now(bob)];

    expect(peopleAfter(...both, answered(deleteAnn, annGone), askedEarlier(answered(deleteBob, bothGone)))).toEqual([]);
    expect(peopleAfter(...both, answered(deleteBob, bothGone), askedEarlier(answered(deleteAnn, annGone)))).toEqual([]);
  });
});

const askedToDelete = (refundable: string | null) =>
  ({ kind: "delete_account", sign_in: SAMS_SIGN_IN, refundable }) as const;
const deletion = askedToDelete(null);
const deleteAccount = { kind: "delete_account_tapped", refundable: null } as const;
const deletionOf = (page: PageHeld) => accountShown(page)?.deletion;
const ties = ({ group, id }: VoiceInGroup, mine = true) =>
  ({ kind: "say_whose_voice", sign_in: SAMS_SIGN_IN, group, voice: id, mine }) as const;
const tapName = (voice: VoiceInGroup) => ({ kind: "own_voice_tapped", voice }) as const;
const [annIsSams, bobIsSams] = [
  inGroup(1, { id: "a", name: "Ann", whose: "yours" }),
  inGroup(2, { id: "b", name: "Bob", whose: "yours" }),
];
const askedOf = (page: PageHeld) => deletionOf(page)?.whichIsYou;
const askedAfter = (...happenings: readonly Happening[]) =>
  askedOf(onAccount(...happenings).page)?.map(({ heading, people }) => [
    heading,
    ...people.map(({ voice, isYou }) => (isYou ? `${voice.name}, you` : voice.name)),
  ]);

const deletionAfter = (...happenings: readonly Happening[]) => deletionOf(onAccount(...happenings).page);

describe("Saying which one is you", () => {
  test("it asks which one is you only when a Group remembers someone nobody else said they are", () => {
    const cho = inGroup(1, { id: "c", name: "Cho", whose: "someones" });

    expect(askedAfter(remembering())).toEqual([]);
    expect(askedAfter(remembering(cho))).toEqual([]);
    expect(askedAfter(remembering(annIsSams, bobsNamesake, cho))).toEqual([[null, "Ann, you", "Bob"]]);
    expect(askedAfter(remembering(ann, bobsNamesake, bob))).toEqual([
      ["Trial", "Ann", "Bob"],
      ["Book club", "Bob"],
    ]);
  });

  test("a tapped name is you at once, more than one can be, and a second tap takes it back", () => {
    const both = [remembering(ann, bob), tapName(ann), answered(ties(ann), now(annIsSams, bob)), tapName(bob)];
    const bobKept = answered(ties(bob), now(annIsSams, bobIsSams));

    expect(onAccount(remembering(ann, bob), tapName(ann)).effects).toEqual([asking(ties(ann))]);
    expect(onAccount(...both).effects).toEqual([asking(ties(bob))]);
    expect(askedAfter(...both)).toEqual([
      ["Trial", "Ann, you"],
      ["Book club", "Bob, you"],
    ]);
    expect(onAccount(...both, bobKept, tapName(annIsSams)).effects).toEqual([asking(ties(ann, false))]);
    expect(askedAfter(...both, bobKept, tapName(annIsSams))).toEqual([
      ["Trial", "Ann"],
      ["Book club", "Bob, you"],
    ]);
  });

  test("an Account isn't deleted before each tap is kept, and a tap with no answer is asked again", () => {
    const hurried = [remembering(ann), tapName(ann), deleteAccount];
    const lost = [...hurried, answered(ties(ann), null)];
    const kept = answered(ties(ann), now(annIsSams));

    expect(onAccount(...hurried).effects).toEqual([]);
    expect(deletionAfter(...hurried)).toMatchObject({ note: something, ready: false });
    expect(onAccount(...hurried, kept).effects).toContainEqual(asking(deletion));
    expect(onAccount(...lost).effects).toEqual([]);
    expect(deletionAfter(...lost)).toMatchObject({ note: something, ready: true });
    expect(askedAfter(...lost)).toEqual([[null, "Ann, you"]]);
    expect(onAccount(...lost, deleteAccount).effects).toEqual([asking(ties(ann))]);
    expect(onAccount(...lost, deleteAccount, kept).effects).toContainEqual(asking(deletion));
  });

  test("an amount that changes while a tap is kept isn't the one asked to be refunded", () => {
    const shown = answered(seeAccount, samsAccount({ voices: [ann], refundable: "$10.00" }));
    const hurried = [shown, tapName(ann), { ...deleteAccount, refundable: "$10.00" }];
    const kept = answered(ties(ann), samsAccount({ voices: [annIsSams], refundable: "$15.00" }));

    expect(onAccount(...hurried, kept).effects).toContainEqual(asking(askedToDelete("$10.00")));
  });

  test("a tap whose answer was overtaken is kept, and the Account is deleted", () => {
    const hurried = [remembering(ann, bob), tapName(ann), deleteAccount, remembering(ann, bob)];
    const kept = askedEarlier(answered(ties(ann), now(annIsSams)));

    expect(onAccount(...hurried, kept).effects).toContainEqual(asking(deletion));
    expect(askedAfter(...hurried, kept)).toEqual([
      ["Trial", "Ann, you"],
      ["Book club", "Bob"],
    ]);
  });

  test("a name someone else turned out to be stops the deletion and says so", () => {
    const annIsNot = answered(ties(ann), now(inGroup(1, { id: "a", name: "Ann", whose: "someones" }), bob));
    const refused = [remembering(ann, bob), tapName(ann), deleteAccount, annIsNot];

    expect(onAccount(...refused).effects).not.toContainEqual(asking(deletion));
    expect(deletionAfter(...refused)).toMatchObject({ note: something, ready: true });
    expect(askedAfter(...refused)).toEqual([[null, "Bob"]]);
    expect(onAccount(...refused, deleteAccount).effects).toEqual([asking(deletion)]);
  });

  test("a name tapped, then deleted under Remembered people, doesn't hold up the deletion", () => {
    const deleteAnn = { kind: "delete_voice", sign_in: SAMS_SIGN_IN, group: ann.group, voice: ann.id } as const;
    const annIsGone = [remembering(ann, bob), tapName(ann), answered(ties(ann), null), answered(deleteAnn, now(bob))];

    expect(onAccount(...annIsGone, deleteAccount).effects).toEqual([asking(deletion)]);
  });
});

interface Table {
  readonly page: PageHeld;
  readonly waiting: readonly Asked[];
  readonly tied: ReadonlySet<GroupId>;
  readonly meant: ReadonlySet<GroupId>;
}

const bothBobs = [bobsNamesake, bob];

function withOrWithout(
  groups: ReadonlySet<GroupId>,
  { group, isIn }: { readonly group: GroupId; readonly isIn: boolean },
): ReadonlySet<GroupId> {
  const others = [...groups].filter((one) => one !== group);
  return new Set(isIn ? [...others, group] : others);
}

const knownBobs = (tied: ReadonlySet<GroupId>) =>
  bothBobs.map((one) => ({ ...one, whose: tied.has(one.group) ? "yours" : "nobodys" }) as const);

function goesOn(table: Table, happening: Happening): Table {
  const { page, effects } = pageAfter(table.page, happening);
  const asked = effects.flatMap((effect) => (effect.kind === "ask_front_desk" ? [effect.asked] : []));
  return { ...table, page, waiting: [...table.waiting, ...asked] };
}

const peopleAsked = ({ page }: Table) => (askedOf(page) ?? []).flatMap(({ people }) => people);
const isOffered = ({ page }: Table) => deletionOf(page)?.ready === true;

function tapped(table: Table, voice: VoiceInGroup): Table {
  const { meant } = table;
  const means = isOffered(table) ? withOrWithout(meant, { group: voice.group, isIn: !meant.has(voice.group) }) : meant;
  return { ...goesOn(table, tapName(voice)), meant: means };
}

function answeredOn(table: Table): readonly Table[] {
  const [next, ...waiting] = table.waiting;
  if (next?.kind !== "say_whose_voice") {
    return [];
  }
  const kept = { ...table, waiting, tied: withOrWithout(table.tied, { group: next.group, isIn: next.mine }) };
  return [
    goesOn(kept, answered(next, now(...knownBobs(kept.tied)))),
    goesOn(kept, answered(next, null)),
    goesOn({ ...table, waiting }, answered(next, null)),
  ];
}

const whatMayHappen = (table: Table): readonly Table[] => [
  ...peopleAsked(table).map(({ voice }) => tapped(table, voice)),
  ...(isOffered(table) ? [goesOn(table, deleteAccount)] : []),
  ...answeredOn(table),
];

function opensWith(...tied: readonly GroupId[]): Table {
  const already = new Set(tied);
  return { page: onAccount(remembering(...knownBobs(already))).page, waiting: [], tied: already, meant: already };
}

const isDeleted = ({ waiting }: Table) => waiting.some(({ kind }) => kind === "delete_account");
const inOrder = (groups: ReadonlySet<GroupId>) => bothBobs.map(({ group }) => groups.has(group));
const shownAsYou = (table: Table) => peopleAsked(table).map(({ isYou }) => isYou);

test("in every order of taps, answers and losses, an Account is deleted with exactly the voices tapped", () => {
  let going: readonly Table[] = [opensWith(), opensWith(bobsNamesake.group)];
  const deleted: Table[] = [];
  for (let happened = 0; happened < 7; happened += 1) {
    const after = going.flatMap(whatMayHappen);
    deleted.push(...after.filter(isDeleted));
    going = after.filter((table) => !isDeleted(table));
  }
  const meant = deleted.map((table) => inOrder(table.meant));

  expect(deleted.length).toBeGreaterThan(1000);
  expect(deleted.map((table) => inOrder(table.tied))).toEqual(meant);
  expect(deleted.map(shownAsYou)).toEqual(meant);
});
