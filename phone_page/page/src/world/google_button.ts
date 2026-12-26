export function googleButtonShown(
  parent: HTMLElement,
  clientId: string,
  signedIn: (idToken: string) => void,
  failed: () => void,
): () => void {
  let wanted = true;
  loadGoogle().then(
    ({ accounts: { id } }) => {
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
    },
    () => {
      if (wanted) {
        failed();
      }
    },
  );
  return () => {
    wanted = false;
  };
}

const WIDEST = 400;

interface GoogleIdentity {
  readonly accounts: {
    readonly id: {
      readonly initialize: (options: { client_id: string; callback: (answer: { credential: string }) => void }) => void;
      readonly renderButton: (
        parent: HTMLElement,
        options: {
          theme: "outline";
          size: "large";
          text: "continue_with";
          shape: "rectangular";
          width: number;
        },
      ) => void;
    };
  };
}

declare const google: GoogleIdentity;

let googleLoaded: Promise<GoogleIdentity> | undefined;
function loadGoogle(): Promise<GoogleIdentity> {
  googleLoaded ??= new Promise((loaded, failed) => {
    const script = document.createElement("script");
    script.src = "https://accounts.google.com/gsi/client";
    script.addEventListener("load", () => loaded(google));
    script.addEventListener("error", () => {
      script.remove();
      googleLoaded = undefined;
      failed(new Error("Google's sign-in script didn't load"));
    });
    document.head.append(script);
  });
  return googleLoaded;
}
