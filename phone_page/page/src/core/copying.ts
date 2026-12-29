import type { Effect } from "./effect";
import { type Beginning, type Into, machine, type StateOf, type StepTo, stays } from "./machine";

type CopyingStands = { readonly kind: "untold" } | { readonly kind: "copied" } | { readonly kind: "failed" };

interface CopyingLeadsTo {
  readonly untold: "copied" | "failed";
  readonly copied: "untold" | "failed";
  readonly failed: "untold" | "copied";
}

export type Copying = StateOf<CopyingStands>;

type CopyingAt<Kind extends Copying["kind"]> = Extract<Copying, { readonly kind: Kind }>;

type LeadsCopyingTo<Kind extends Copying["kind"]> = CopyingAt<Into<CopyingLeadsTo, Kind>>;

const { begins, goes } = machine<CopyingStands, CopyingLeadsTo, "untold">(null);

export const nothingCopied: Beginning<CopyingAt<"untold">> = begins({ kind: "untold" }, []);

const TOLD_FOR_SECONDS = 2;

const untoldLater: Effect = { kind: "later", seconds: TOLD_FOR_SECONDS, happening: { kind: "copied_over" } };

export function copyingWorked(was: Copying): StepTo<Copying> {
  switch (was.kind) {
    case "untold":
    case "failed":
      return goes(was, { kind: "copied" }, [untoldLater]);
    case "copied":
      return stays(was, [untoldLater]);
  }
}

export function copyingFailed(was: Copying): StepTo<Copying> {
  switch (was.kind) {
    case "untold":
    case "copied":
      return goes(was, { kind: "failed" }, [untoldLater]);
    case "failed":
      return stays(was, [untoldLater]);
  }
}

export function copyingOver(was: Copying): StepTo<Copying> {
  switch (was.kind) {
    case "copied":
    case "failed":
      return untold(was);
    case "untold":
      return stays(was, []);
  }
}

const untold = (was: LeadsCopyingTo<"untold">): StepTo<CopyingAt<"untold">> => goes(was, { kind: "untold" }, []);

export function copyLabelFor({ kind }: Copying): string {
  switch (kind) {
    case "copied":
      return "Copied";
    case "failed":
      return "Couldn't copy";
    case "untold":
      return COPY_LINK;
  }
}

export const COPY_LINK = "Copy link";
