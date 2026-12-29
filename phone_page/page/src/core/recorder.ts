import { type Beginning, type Into, machine, type StateOf } from "./machine";

export type WhyOff = "not_allowed" | "failed" | "stopped";

type RecorderStands =
  | { readonly kind: "waiting" }
  | { readonly kind: "reading" }
  | { readonly kind: "ready" }
  | { readonly kind: "record_starting" }
  | { readonly kind: "off_but_wanted"; readonly why: WhyOff }
  | { readonly kind: "recording" };

interface RecorderLeadsTo {
  readonly waiting: "reading" | "record_starting";
  readonly reading: "record_starting";
  readonly ready: "record_starting";
  readonly record_starting: "recording" | "off_but_wanted";
  readonly off_but_wanted: "record_starting";
  readonly recording: "ready" | "off_but_wanted";
}

export type RecorderPart = StateOf<RecorderStands>;

export type RecorderAt<Kind extends RecorderPart["kind"]> = Extract<RecorderPart, { readonly kind: Kind }>;

export const isUnasked = ({ kind }: RecorderPart): boolean => kind === "waiting";

type LeadsRecorderTo<Kind extends RecorderPart["kind"]> = RecorderAt<Into<RecorderLeadsTo, Kind>>;

const { begins, goes } = machine<RecorderStands, RecorderLeadsTo, "waiting">();

export const recorderWaiting: Beginning<RecorderAt<"waiting">> = begins({ kind: "waiting" });

export const recorderExplained = (was: LeadsRecorderTo<"reading">): RecorderAt<"reading"> =>
  goes(was, { kind: "reading" });

export const recorderAsked = (was: LeadsRecorderTo<"record_starting">): RecorderAt<"record_starting"> =>
  goes(was, { kind: "record_starting" });

export const recorderStarted = (was: LeadsRecorderTo<"recording">): RecorderAt<"recording"> =>
  goes(was, { kind: "recording" });

export const recorderSwitchedOff = (was: LeadsRecorderTo<"ready">): RecorderAt<"ready"> => goes(was, { kind: "ready" });

export const recorderFailed = (was: LeadsRecorderTo<"off_but_wanted">, why: WhyOff): RecorderAt<"off_but_wanted"> =>
  goes(was, { kind: "off_but_wanted", why });
