// Each journey is told as the steps a person takes. A failure names the step it failed at, and after each step a
// screenshot of the screen is kept for the owner to review (ADRs 52, 53), named by its journey, browser and step.
import { type Page, test } from "@playwright/test";

export function stepsOn(page: Page): (name: string, takeStep: () => Promise<void>) => Promise<void> {
  let taken = 0;
  return async (name, takeStep) => {
    await test.step(name, takeStep);
    taken += 1;
    await page.screenshot({ path: test.info().outputPath(`${taken} ${name}.png`) });
  };
}
