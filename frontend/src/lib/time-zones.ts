/** Business time zones as people say them. Stored as IANA names ("America/Chicago"). */

const longName = (zone: string) => {
  try {
    return new Intl.DateTimeFormat("en-US", { timeZone: zone, timeZoneName: "longGeneric" }).formatToParts(new Date())
      .find((p) => p.type === "timeZoneName")?.value ?? "";
  } catch {
    return "";
  }
};

/** "America/Chicago" -> "Central Time (Chicago)" */
export function zoneLabel(zone: string): string {
  if (!zone) return "no time zone yet";
  const city = zone.split("/").pop()!.replace(/_/g, " ");
  const name = longName(zone);
  return name && !name.startsWith("GMT") ? `${name} (${city})` : `${city} time`;
}

/** The day it is there, or the day a moment falls on there: 2026-12-27. */
export const today = (zone: string, at?: string) => (at ? new Date(at) : new Date()).toLocaleDateString("en-CA", { timeZone: zone || undefined });

/** Whether two clocks (the second: this device's, unless given) show something else now or half a year from now. */
export function zoneOffsetsDiffer(a: string, b?: string): boolean {
  if (!a) return false;
  const shown = (zone: string | undefined, at: number) => new Date(at).toLocaleString("en-US", { timeZone: zone || undefined });
  return [Date.now(), Date.now() + 182 * 864e5].some((at) => shown(a, at) !== shown(b, at));
}
