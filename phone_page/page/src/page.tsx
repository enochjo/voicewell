import { createRoot, type Root } from "react-dom/client";
import type { Happened } from "./core/happening";
import { invitedShown, unansweredShown } from "./core/joining";
import type { Place } from "./core/place";
import { type PageStep, pageAfter, pageOpened, type WholePage } from "./core/whole_page";
import { SentencePlace } from "./parts/sentence";
import { Session } from "./session/session";
import { Invited } from "./start/invited";
import { Start } from "./start/start";
import { PageGivenTo } from "./world/page_given";
import { followVisibleHeight } from "./world/visible_height";
import { type World, worldOf } from "./world/world";
import "./page.css";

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
  const unanswered = unansweredShown(place);
  if (unanswered !== null) {
    return <SentencePlace corner={null} sentence={null} line={unanswered.line} button={null} />;
  }
  if (place.kind === "start") {
    return <Start place={place} />;
  }
  const invited = invitedShown(place);
  return invited === null ? <Session place={place} /> : <Invited shown={invited} speaks={place.speaks} />;
}

function open(): void {
  followVisibleHeight();
  const drawnIn = document.getElementById("page");
  if (drawnIn === null) {
    throw new Error("index.html has nowhere to draw the page");
  }
  root = createRoot(drawnIn);
  world = worldOf(happened);
  take(pageOpened(world.opening));
}

const styles = document.querySelector<HTMLLinkElement>("link[rel=stylesheet]");
if (styles !== null && styles.sheet === null) {
  styles.addEventListener("load", open, { once: true });
} else {
  open();
}
