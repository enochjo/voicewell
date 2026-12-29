interface Outcomes {
  readonly signedIn: (idToken: string) => void;
  readonly failed: () => void;
}

type ShowsGoogleButton = (parent: HTMLElement, clientId: string) => () => void;

export function googleButtons(outcomes: Outcomes): ShowsGoogleButton {
  const identity = googleOnce();
  return (parent, clientId) => googleButtonShown(identity(), { parent, clientId }, outcomes);
}

interface ButtonWanted {
  readonly parent: HTMLElement;
  readonly clientId: string;
}

function googleButtonShown(
  identity: Promise<GoogleIdentity>,
  { parent, clientId }: ButtonWanted,
  { signedIn, failed }: Outcomes,
): () => void {
  let wanted = true;
  identity.then(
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
      readonly initialize: (options: {
        readonly client_id: string;
        readonly callback: (answer: { readonly credential: string }) => void;
      }) => void;
      readonly renderButton: (
        parent: HTMLElement,
        options: {
          readonly theme: "outline";
          readonly size: "large";
          readonly text: "continue_with";
          readonly shape: "rectangular";
          readonly width: number;
        },
      ) => void;
    };
  };
}

declare const google: GoogleIdentity;

function googleOnce(): () => Promise<GoogleIdentity> {
  let loading: Promise<GoogleIdentity> | null = null;
  return () => {
    loading ??= googleLoaded(() => {
      loading = null;
    });
    return loading;
  };
}

function googleLoaded(failing: () => void): Promise<GoogleIdentity> {
  return new Promise((loaded, failed) => {
    const script = document.createElement("script");
    script.src = "https://accounts.google.com/gsi/client";
    script.addEventListener("load", () => loaded(google));
    script.addEventListener("error", () => {
      script.remove();
      failing();
      failed(new Error("Google's sign-in script didn't load"));
    });
    document.head.append(script);
  });
}
