const pad = (n: number) => String(n).padStart(2, "0");

export function clock(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  const h = Math.floor(s / 3600);
  return `${h ? `${h}:${pad(Math.floor((s % 3600) / 60))}` : Math.floor(s / 60)}:${pad(s % 60)}`;
}

export function length(seconds: number): string {
  const m = Math.max(1, Math.round(seconds / 60));
  return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${pad(m % 60)}`;
}

export function size(bytes: number): string {
  const [value, unit] = bytes >= 1e9 ? [bytes / 1e9, "Go"] : [bytes / 1e6, "Mo"];
  return `${value.toLocaleString("fr-FR", { maximumFractionDigits: unit === "Go" ? 1 : 0 })} ${unit}`;
}

export function day(epoch: number, now = new Date()): string {
  const date = new Date(epoch * 1000);
  const midnight = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const days = Math.round((midnight(now) - midnight(date)) / 864e5);
  if (days <= 0) return "aujourd'hui";
  if (days === 1) return "hier";
  if (days < 7) return date.toLocaleDateString("fr-FR", { weekday: "long" });
  return `le ${date.toLocaleDateString("fr-FR", { day: "numeric", month: "long" })}`;
}

// Codes ISO 639-2/B des conteneurs, qu'Intl ne connaît pas.
const CODES: Record<string, string> = { fre: "fr", ger: "de", chi: "zh", dut: "nl", gre: "el", cze: "cs", rum: "ro" };
const names = new Intl.DisplayNames("fr", { type: "language" });

export function language(code: string): string {
  if (!code || code === "und") return "";
  try {
    const name = names.of(CODES[code] ?? code) ?? code;
    return name.charAt(0).toUpperCase() + name.slice(1);
  } catch {
    return code;
  }
}

/** Minuscule initiale, sauf pour un sigle comme MP4. */
export const lower = (text: string) => (/^.[A-Z0-9]/.test(text) ? text : text.charAt(0).toLowerCase() + text.slice(1));

export const esc = (text: string) => text.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
export const fileName = (path: string) => path.slice(path.lastIndexOf("/") + 1);
