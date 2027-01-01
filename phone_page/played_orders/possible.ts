export interface Possible {
  readonly sort: string;
  readonly says: string;
  readonly how: "helps" | "may" | "seldom";
  readonly happens: () => void;
}

export const may = (what: Pick<Possible, "sort" | "says">, happens: () => void): Possible => ({
  ...what,
  how: "may",
  happens,
});
export const helps = (possible: Possible): Possible => ({ ...possible, how: "helps" });
export const seldom = (possible: Possible): Possible => ({ ...possible, how: "seldom" });
