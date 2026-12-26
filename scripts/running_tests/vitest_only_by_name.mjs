import { readFileSync } from "node:fs";

const { setting, refusal, status } = JSON.parse(readFileSync(new URL("only_by_name.json", import.meta.url), "utf8"));

export default function refuseUnlessNamed() {
  if (!process.env[setting]) {
    console.error(refusal);
    process.exit(status);
  }
}
