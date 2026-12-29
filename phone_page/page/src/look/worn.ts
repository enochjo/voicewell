export const worn = (...classes: readonly (string | null)[]): string =>
  classes.filter((each) => each !== null).join(" ");
