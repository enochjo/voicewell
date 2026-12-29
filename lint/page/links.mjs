const OUR_OWN = new Set(["/", "/about/"]);

export function wrongLink(address, ids) {
  if (address.startsWith("#")) {
    return ids.has(address.slice(1)) ? null : `Nothing on this page has the id ${address.slice(1)}`;
  }
  if (address.startsWith("/")) {
    return OUR_OWN.has(address.replace(/#.*/, "")) ? null : `Voicewell has no page at ${address}`;
  }
  return /^(?:https:\/\/[\w.-]+\.[a-z]+(?:\/|$)|mailto:support@[\w.]+$)/.test(address)
    ? null
    : `${address} leads out of Voicewell, and not by https. Whoever writes to Voicewell writes to its support address`;
}
