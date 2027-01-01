# Account

Someone signed in sees their Credits on Start. Behind them are what they can buy, their latest Receipt, their refund, and the ways to sign out or delete the Account.

## Sub-features

- `account.credits`: the button on Start has the Credits the Front desk keeps.
- `account.buy`: an Account that may buy sees what each payment gives.
- `account.sign-out`: signing out lasts through a reload, and signing in again finds the same Account.
- `account.delete`: deleting it takes the name and the email away, the voices they tapped as theirs, and each Group with no other Member.

## How to get to it (user POV)

- Start, signed in: the button at the top with the Credits.
- Credits alone: also in the Host's Menu in a session, and by Buy Credits when they run low.

## Driving it with verify

Preconditions: the baseline. No session is needed.

`$verify drive <run> account < .claude/skills/verify-voicewell/features/account.steps`

- **Credits (`account.credits`).** `owner runs gift jon@voicewell.test 2.50 for a test`, and after `jon reloads` the button says $7.50.
- **Buy (`account.buy`).** `1-offers` has $5, $10, $20 and $50, each with what it gives. In `2-account`, Jon may not buy yet, so his Credits have no arrow and nothing opens.
- **Sign out (`account.sign-out`).** `jon taps Sign out`, and the sign-in button is still there after `jon reloads`. Signing in again finds $7.50.
- **Delete (`account.delete`).** `jon confirms Delete Account`. `owner runs accounts` has jon@voicewell.test before it. After it, that line is gone and there is a Deleted Account with a number. `owner runs voices` lists Jazz, which has no other Member, before it and not after. The `remembered-people` journey proves that the tapped voices go.

## Gotchas

- The button's name has the Credits in it: `Account, $5.00`. So has the row's, where it opens: `Credits $5.00`. Latest receipt has its total: `Latest receipt $0.00`.
- Only `owner` sees offers, as real payments aren't open in the Faked Voicewell. Tapping one opens a new tab, for a checkout that doesn't exist, and the Phone page stays where it is.
- Whoever signs in anew after deleting gets a new Account, and here a new Gift of $5.00. On voicewell.stream only the owner gives Gifts.
- Latest receipt is there only once the Account has one, Remembered people only while the Group in the heading remembers someone, and Refund only while there is something to refund or a refund is on its way.
- The records of payments and sessions stay, on purpose. A Deleted Account in the owner's list isn't a failure.
