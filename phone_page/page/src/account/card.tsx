import { type ReactNode, type RefObject, useRef } from "react";
import { useGrowsFromButton } from "./hooks/grows_from_button";
import "./card.css";

export function AccountCard({
  open,
  button,
  children,
}: {
  readonly open: boolean;
  readonly button: RefObject<HTMLButtonElement | null>;
  readonly children: ReactNode;
}) {
  const card = useRef<HTMLDivElement>(null);
  const neck = useRef<HTMLDivElement>(null);
  const body = useRef<HTMLDivElement>(null);
  useGrowsFromButton(button, { card, neck, body }, open);
  return (
    <div className={open ? "account-card open" : "account-card"} inert={!open} ref={card}>
      <h1 className="said-aloud">Account</h1>
      <div className="account-neck" ref={neck} />
      <div className="account-body" ref={body}>
        {children}
      </div>
    </div>
  );
}
