# Account

Someone signed in sees their Credits on Start. Behind them are what they can buy or have refunded, their latest Receipt, and the ways to sign out or delete the Account.

## Sub-features

- `account.credits`: the button on Start has the Credits the Front desk keeps.
- `account.buy`: an Account that may buy sees what each payment gives, and pays at Stripe in a new tab.
- `account.refund`: what is left of what they bought is refunded, with two taps.
- `account.sign-out`: signing out lasts through a reload, and signing in again finds the same Account.
- `account.delete`: deleting it takes the name and the email away, the voices they tapped as theirs, and each Group with no other Member. What is left of the Credits they bought is refunded.

## How to get to it (user POV)

- Start, signed in: the button at the top with the Credits.
- Credits alone: also in the Host's Menu in a session, and by Buy Credits when they run low.

## Driving it with verify

Preconditions: the baseline. No session is needed.

`$verify drive <run> account < .claude/skills/verify-voicewell/features/account.steps`

- **Credits (`account.credits`).** `owner runs gift jon@voicewell.test 2.50 for a test`, and after `jon reloads` the button says $7.50.
- **Buy (`account.buy`).** `1-offers` has $6, $12, $24 and $60, each with the Credits it gives: $5, $10, $20 and $50. A tap on one opens a new tab at the faked Stripe, which has only Pay and Back. In `1-not-paid`, Back has led to a small page that says nothing was paid, and in `1-paid`, Pay has led to one that says the payment is made. Once that tab is closed, the first page shows the new Credits by itself. In `2-account`, Jon may not buy yet, so his Credits have no arrow and nothing opens.
- **Refund (`account.refund`).** The owner has bought $10.00 of Credits. In `1-refund-offered`, a red button under the amounts says `Refund $10.00`, and in `1-refund-second-tap` it says `Confirm refund of $10.00`. `owner runs accounts` still has $15.00 then, as one tap asks for nothing. Shutting Credits puts the first tap back. After both taps, `1-refunded` says how much was refunded and how long it can take, and `owner runs accounts` has $5.00.
- **Sign out (`account.sign-out`).** `jon taps Sign out`, and the sign-in button is still there after `jon reloads`. Signing in again finds $7.50.
- **Delete (`account.delete`).** `jon confirms Delete Account`. `owner runs accounts` has jon@voicewell.test before it. After it, that line is gone and there is a Deleted Account with a number. `owner runs voices` lists Jazz, which has no other Member, before it and not after. The `remembered-people` journey proves that the tapped voices go. The owner then buys $10.00 again, and `7-deleting-refunds` says that it will be refunded. `owner runs accounts` has the owner's $15.00 before, and a Deleted Account with $5.00 after.

## Gotchas

- The button's name has the Credits in it: `Account, $5.00`. So has the row's, where it opens: `Credits $5.00`. Latest receipt has its total: `Latest receipt $0.00`.
- Only `owner` sees offers, as real payments aren't open in the Faked Voicewell. Close the new tab before the owner's next step on the Phone page, which stays where it was.
- A driven browser counts every tab as in view, so `closes the tab` itself tells the page that it is seen again. Close the tab by hand in a browser of your own to prove that the browser does.
- Whoever signs in anew after deleting gets a new Account, and here a new Gift of $5.00. On voicewell.stream only the owner gives Gifts.
- Latest receipt is there only once the Account has one, and Remembered people only while the Group in the heading remembers someone.
- Credits open only when there is something to buy, to refund or to read about a refund. In a session, the Menu's Credits never have a refund.
- The records of payments and sessions stay, on purpose. A Deleted Account in the owner's list isn't a failure.
