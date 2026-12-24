// Google's own sign-in button, drawn by Google's script (developers.google.com/identity/gsi/web/reference/js-reference).

/** Shows the button for the client `clientId` in `parent`, once its script has loaded, unless the function returned is
 * called first. Tapped, it calls `signedIn` with the person's ID token. */
export function googleButtonShown(
  parent: HTMLElement,
  clientId: string,
  signedIn: (idToken: string) => void,
): () => void {
  let wanted = true;
  void loadGoogle().then(({ accounts: { id } }) => {
    id.initialize({ client_id: clientId, callback: ({ credential }) => signedIn(credential) });
    if (wanted) {
      id.renderButton(parent, {
        theme: "outline",
        size: "large",
        text: "continue_with",
        shape: "rectangular",
        width: Math.min(parent.clientWidth, WIDEST),
      });
    }
  });
  return () => {
    wanted = false;
  };
}

// The widest Google draws the button, in pixels: Google's limit, not the page's look.
const WIDEST = 400;

// What of Google's script the page uses.
interface GoogleIdentity {
  readonly accounts: {
    readonly id: {
      initialize(options: { client_id: string; callback: (answer: { credential: string }) => void }): void;
      renderButton(
        parent: HTMLElement,
        options: {
          theme: "outline";
          size: "large";
          text: "continue_with";
          shape: "rectangular";
          width: number;
        },
      ): void;
    };
  };
}

// Defined by the script, once it has loaded.
declare const google: GoogleIdentity;

// The script, loaded once, the first time the page offers the button.
let googleLoaded: Promise<GoogleIdentity> | undefined;
function loadGoogle(): Promise<GoogleIdentity> {
  googleLoaded ??= new Promise((loaded, failed) => {
    const script = document.createElement("script");
    script.src = "https://accounts.google.com/gsi/client";
    script.addEventListener("load", () => loaded(google));
    script.addEventListener("error", failed);
    document.head.append(script);
  });
  return googleLoaded;
}
