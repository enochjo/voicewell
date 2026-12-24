// The Phone page's thin runner: it hands what the core decides to its World and draws the place it gives,
// deciding nothing itself (CODING_STANDARDS.md, functional core, imperative shell).
import { createRoot, type Root } from "react-dom/client";
import { invitedShown, unansweredShown } from "./core/joining";
import type { Place } from "./core/place";
import { type Happened, type PageStep, pageAfter, pageOpened, type WholePage } from "./core/whole_page";
import { SentencePlace } from "./parts/sentence";
import { Session } from "./session/session";
import { Invited } from "./start/invited";
import { Start } from "./start/start";
import { PageGivenTo } from "./world/page_given";
import { followVisibleHeight } from "./world/visible_height";
import { type World, worldOf } from "./world/world";
import "./page.css";

// Where the page is drawn, the World it is in, and all that decides what it shows, as last taken.
let root: Root;
let world: World;
let page: WholePage;

const happened: Happened = (happening) => take(pageAfter(page, happening));

function take(step: PageStep): void {
  page = step.page;
  root.render(
    <PageGivenTo value={{ happened, world, signIn: page.signIn }}>
      <Page place={page.place} />
    </PageGivenTo>,
  );
  for (const effect of step.effects) {
    world.carryOut(effect);
  }
}

function Page({ place }: { readonly place: Place }) {
  // A page on its way into a session shows nothing until told, rather than a Bubble that may vanish.
  const unanswered = unansweredShown(place);
  if (unanswered !== null) {
    return <SentencePlace line={unanswered.line} />;
  }
  if (place.kind === "start") {
    return <Start place={place} />;
  }
  const invited = invitedShown(place);
  // One part all the while, from a session still starting to one that is ready, so nothing on it moves.
  return invited === null ? <Session place={place} /> : <Invited shown={invited} speaks={place.speaks} />;
}

function open(): void {
  followVisibleHeight();
  root = createRoot(document.getElementById("page") as HTMLElement);
  world = worldOf(happened);
  take(pageOpened(world.opening));
}

// The page's script may run before its styles have loaded, with no sizes or timings to draw by.
const styles = document.querySelector<HTMLLinkElement>("link[rel=stylesheet]");
if (styles !== null && styles.sheet === null) {
  styles.addEventListener("load", open, { once: true });
} else {
  open();
}
