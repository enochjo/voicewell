import { FRONT_DESK, INVITE_LINK, SAMS_SIGN_IN } from "../played_page";
import type { Cast } from "./orders";

const IDA_STARTS = "Ida starts a session with Trial";

const host: Cast = {
  who: "A Host",
  address: FRONT_DESK,
  languages: ["en-GB"],
  kept: { signIn: SAMS_SIGN_IN },
  desk: { isOwnMachine: false, isTranslated: true, sellsCredits: true },
  begins: [],
  orders: 600,
};
const newcomer: Cast = { ...host, who: "Someone new", languages: ["xx-XX"], kept: {}, orders: 400 };
const hostInSession: Cast = {
  ...host,
  who: "A Host in a session",
  begins: [
    "see account: shown",
    "they tap Start session",
    "start session, group 1: started",
    "the session of this phone gets a GPU",
    "the session of this phone goes live",
    "follow start: ready",
    "the session lets them in",
  ],
  orders: 600,
};
const hostWhoMayNotBuy: Cast = {
  ...hostInSession,
  who: "A Host who may not buy Credits, in a session",
  begins: [...hostInSession.begins, "they tap Join session", "they tap the Menu's tab"],
  desk: { ...host.desk, sellsCredits: false },
  orders: 200,
};
const guest: Cast = {
  ...host,
  who: "A Guest",
  address: INVITE_LINK,
  languages: ["ko-KR"],
  kept: {},
  begins: [IDA_STARTS],
  orders: 500,
};
const JOINED = ["follow start: ready", "the session lets them in", "they tap Join session", "they tap the Menu's tab"];
const guestWithAccount: Cast = {
  ...guest,
  who: "A Guest with an Account, in a session",
  kept: { signIn: SAMS_SIGN_IN },
  begins: [
    "see account: shown",
    IDA_STARTS,
    "the session of Ida gets a GPU",
    "the session of Ida goes live",
    ...JOINED,
    "they tap the Menu's row member",
  ],
};
const atTheirAccount: Cast = {
  ...host,
  who: "Someone saying which voice is theirs",
  begins: [
    "see account: shown",
    "they tap the Account",
    "they tap the row delete account",
    "they tap Bob, who is them",
  ],
  orders: 600,
};
const amongThoseRemembered: Cast = {
  ...atTheirAccount,
  who: "Someone among their Remembered people",
  begins: ["see account: shown", "they tap the Account", "they tap the row remembered"],
  orders: 400,
};
const buyingDuringARefund: Cast = {
  ...atTheirAccount,
  who: "Someone who buys Credits while a refund is asked for",
  begins: [
    "see account: shown",
    "they tap the Account",
    "they tap the row credits",
    "they tap Refund $5.00",
    "they tap the red Confirm refund of $5.00",
    "Stripe says they paid for $10 of Credits",
    "see account: shown",
  ],
  orders: 200,
};
const buyingDuringADeletion: Cast = {
  ...atTheirAccount,
  who: "Someone who buys Credits while the deletion of their Account waits for a tap to be kept",
  begins: [...atTheirAccount.begins, "they tap the red Delete Account", "Stripe says they paid for $10 of Credits"],
  orders: 200,
};
const cancellingEarly: Cast = {
  ...host,
  who: "A Host whose Cancel overtakes their start",
  begins: [
    "see account: shown",
    "they tap Start session",
    "they tap Cancel",
    "end or cancel: ended",
    "they tap Start session",
  ],
  orders: 200,
};
const makingAGroup: Cast = {
  ...host,
  who: "Someone who makes a Group while the Account is slow to be told",
  begins: [
    "see account: shown",
    "they tap the Group",
    "the answer is slow to come to: see account",
    "they tap Create Group",
    "they tap Create, named “Choir”",
    "make group, name Choir: made",
  ],
  orders: 200,
};
const SIGNING_IN_AGAIN = ["see account: they are signed out", "they tap Google's button", "sign in: signed in"];
const namingAGroupAfterSigningInAgain: Cast = {
  ...host,
  who: "Someone naming a Group, whose ask before they signed in again is still unanswered",
  begins: [
    "see account: shown",
    "they tap the Group",
    "they tap Create Group",
    "they tap Create, named “Choir”",
    "the answer is slow to come to: make group, name Choir",
    "they tap the Account",
    "they tap Sign out",
    ...SIGNING_IN_AGAIN,
    "they tap the Group",
  ],
  orders: 200,
};
const guestSignedInAgain: Cast = {
  ...guestWithAccount,
  who: "A Guest whose ask to be a Member, before they signed in again, is still unanswered",
  begins: [
    ...guestWithAccount.begins,
    "they tap Become a Member",
    "the answer is slow to come to: become a member",
    "their sign-in runs out",
    "they come back to the page",
    ...SIGNING_IN_AGAIN,
  ],
  orders: 200,
};
const guestOfOwnMachine: Cast = {
  ...guest,
  who: "A Guest of someone's own machine, in a session",
  begins: ["see account: they are signed out", IDA_STARTS, ...JOINED],
  desk: { isOwnMachine: true, isTranslated: false, sellsCredits: false },
  orders: 300,
};
const hostOfOwnMachine: Cast = {
  ...host,
  who: "The Host of their own machine",
  address: `${FRONT_DESK}#host=${SAMS_SIGN_IN}`,
  kept: {},
  desk: { isOwnMachine: true, isTranslated: false, sellsCredits: false },
  orders: 400,
};

export const CASTS = [
  host,
  newcomer,
  hostInSession,
  atTheirAccount,
  amongThoseRemembered,
  buyingDuringARefund,
  buyingDuringADeletion,
  cancellingEarly,
  makingAGroup,
  guest,
  guestWithAccount,
  namingAGroupAfterSigningInAgain,
  guestSignedInAgain,
  hostOfOwnMachine,
  guestOfOwnMachine,
  hostWhoMayNotBuy,
];
