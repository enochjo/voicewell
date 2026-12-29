import { alike, excepted } from "./excepted.mjs";

export const MAY_SAY = Object.fromEntries(
  `
-webkit-box-orient: vertical
-webkit-tap-highlight-color: transparent
-webkit-text-size-adjust: 100%
align-items: baseline center flex-start
align-self: center stretch
aspect-ratio: count
background: <ground> none
background-image: <ground>
background-position: left right
background-repeat: no-repeat
background-size: <size>
border: <line> none
border-bottom-left-radius: <corner>
border-bottom-right-radius: <corner>
border-radius: <corner> 0
border-top-left-radius: <corner>
border-top-right-radius: <corner>
bottom: <place> 0
box-shadow: <shadow>
box-sizing: border-box
color: <words> inherit
column-gap: <space>
container-type: size
content: <marks>
display: -webkit-box block flex grid inline-block inline-grid
fill: <ground> none
filter: <shadow>
flex: <size> auto count none
flex-direction: column
flex-shrink: count
flex-wrap: wrap
font: inherit
font-family: <font>
font-size: <text> inherit
font-weight: <weight>
gap: <space> 0
grid-area: count
grid-auto-flow: dense
grid-column: count
grid-template-columns: <size> 1fr
height: <size> 100% auto
inset: <place> 0 auto
inset-inline-start: <place>
isolation: isolate
justify-content: center flex-end space-between
left: <place> 0
letter-spacing: <letters>
line-height: <height>
list-style: none
margin: <space> 0
margin-block: <space>
margin-bottom: <space>
margin-inline-start: <space>
margin-left: auto
margin-right: <space>
margin-top: <space> auto
max-height: <size> 100%
max-width: <size> 100%
min-height: <size> 0
min-width: 0 100%
opacity: <strength>
overflow: clip hidden visible
overflow-anchor: none
overflow-wrap: anywhere break-word
overflow-x: clip
overscroll-behavior: none
padding: <space> 0
padding-bottom: <space>
padding-inline-end: <space>
padding-left: <space>
padding-right: <space>
padding-top: <space>
pointer-events: auto
position: absolute relative
right: <place> 0 100%
scroll-padding: <space> 0
stop-color: <ground>
stroke: <line>
stroke-width: <size>
text-align: center end start
text-decoration: none
text-wrap: balance pretty
top: <place> 0
touch-action: none pan-y
transform: <moved> none
transform-origin: <place> left
vertical-align: <place>
white-space: normal
width: <size> 100% auto
word-break: break-all keep-all
z-index: <layer> auto
`
    .trim()
    .split("\n")
    .map((line) => line.split(": "))
    .map(([property, said]) => [property, said.split(" ")]),
);
export const ONLY_AT = excepted("ONLY_AT of lint/page/may_say.mjs", {
  '.row-label::after content: attr(data-strongest) / ""':
    "a label keeps the room it takes once it is strong, so nothing beside it moves, and nobody hears it twice",
  ...alike(
    ".groups-list::-webkit-scrollbar display: none, .menu-list::-webkit-scrollbar display: none, .panel-leaf::-webkit-scrollbar display: none",
    "a list that scrolls inside itself is cut off at its end, which shows that it goes on",
  ),
  ...alike(
    ".menu pointer-events: none, .naming pointer-events: none, .start-up pointer-events: none",
    "it is an empty room over the page, and what stands in it can be tapped again",
  ),
  ".shape pointer-events: none": "a line round a bubble lies over nothing a finger wants, and the bubble is tapped",
  ...alike(
    ".veil opacity: 0, .veil pointer-events: none",
    "the page darkens only while the Menu or a card is over it, by the class shows, and is tapped freely till then",
  ),
  ...alike(
    ".below-invitation.waits opacity: 0, .corrected-glow opacity: 0, .ended-told > .over opacity: 0, .join-label opacity: 0, .naming.shut .naming-card opacity: 0, .original.away opacity: 0, .panel-leaf opacity: 0, .problem.going opacity: 0, .start-up-words.over opacity: 0, .switch-fill opacity: 0",
    "a motion of look/motion.ts fades it in or out from here, as core/ says it comes or goes",
  ),
  ...alike(
    ".row-label::after height: 0, .row-label::after visibility: hidden",
    "it is a second copy of the label, there only to keep its room once it is strong",
  ),
  ".row-line > .answered visibility: hidden": "the answer stands in place of the line, in the room that the line took",
  ".untyped visibility: hidden": "a word being typed keeps the room it will take, so that no line jumps",
  ...alike(
    ".made-name text-overflow: ellipsis, .made-name white-space: nowrap, .row-head white-space: nowrap, .row-label text-overflow: ellipsis",
    "a name somebody made can be of any length, and a row or a button holds one line of it",
  ),
  ".invite-link.over opacity: var(--over-dim)":
    "the link of a session that is over leads nowhere, and is there to see that",
  ".invited > .invited-to -webkit-line-clamp: 3":
    "a Group's name can be long, and the choice of a language must stay in sight",
  ".naming-said -webkit-line-clamp: 2": "the words are there to tell which bubble was tapped, and stand whole in it",
  ".sentence-words white-space: pre": "the space before what is chosen in the sentence is kept, and nothing is cut",
  ".field outline: none": "the line around a field turns blue once somebody types in it, which shows where they are",
  ".groups-list overflow-y: auto": "a person's Groups can be too many for the panel",
  ".menu position: fixed":
    "the Menu is pulled out from anywhere on the page, and ends above Safari's controls (ADR 194)",
  ".menu-list overflow-y: auto": "the Menu is pinned, and its rows can be too many for a short phone",
  ".naming position: fixed": "a Voice is named above the keyboard, over whatever the page shows (ADR 194)",
  ".panel-leaf scroll-behavior: smooth":
    "only the browser can glide a box that it scrolls to bring what was opened into view",
  ".panel-leaf.open overflow-y: auto": "what an open panel holds can be too long for its room",
  ".receipt > .receipt-name text-transform: uppercase": "a paper receipt prints the shop's name in capitals",
});
