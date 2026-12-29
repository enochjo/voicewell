const figures = new Intl.NumberFormat("en-US");

export const figure = (count: number): string => figures.format(Math.round(count));

export function counted(count: number, { one, many }: { readonly one: string; readonly many: string }): string {
  return `${figure(count)} ${Math.round(count) === 1 ? one : many}`;
}
