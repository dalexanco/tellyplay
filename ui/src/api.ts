export type Phase =
  | "idle" | "analyzing" | "converting" | "starting" | "playing" | "paused"
  | "finished" | "stopped" | "cut" | "rejected" | "error";

export interface Device { ip: string; name: string; model: string }

export interface Playback {
  phase: Phase;
  path?: string;
  title?: string;
  device?: Device;
  position?: number;
  duration?: number;
  progress?: number;
  attempt?: number;
  message?: string;
}

/** An installation, run by the daemon (ffmpeg) or by the app (what the daemon needs). */
export interface Install {
  command: string | null; // exactly what will be run; null: Homebrew is missing
  state: "idle" | "running" | "failed" | "done";
  error: string;
  lines: string[];
}

export interface Status {
  tools: Record<string, boolean>;
  install?: Install; // missing from a daemon older than the app
  device: Device | null;
  devices: Device[];
  scanning: boolean;
  playback: Playback;
}

export interface Check { name: string; found: string; fix: string; blocking: boolean }
export interface Track { index: number; language: string; title: string; codec: string; channels: number }

export interface Analysis {
  path: string;
  title: string;
  size: number;
  duration: number;
  verdict: "compatible" | "convert" | "unsupported";
  checks: Check[];
  audio: Track[];
  audio_index: number;
  position: number;
  ready: boolean;
}

export interface Recent {
  path: string;
  title: string;
  position: number;
  duration: number;
  watched?: number;
  exists: boolean;
  ready: boolean;
}

export interface LogEvent { id: number; time: number; level: "info" | "warn" | "error"; message: string; detail: string }

/** Error returned by the daemon, readable as is. */
export class ApiError extends Error {}
/** The daemon does not answer. */
export class Offline extends Error {}

async function call<T>(method: string, route: string, body?: object): Promise<T> {
  let answer: Response;
  try {
    answer = await fetch(__DAEMON__ + route, {
      method,
      headers: body ? { "Content-Type": "application/json" } : {},
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new Offline("The daemon is not responding");
  }
  const data = await answer.json();
  if (!answer.ok) throw new ApiError(data.error ?? `Error ${answer.status}`);
  return data as T;
}

export const api = {
  status: () => call<Status>("GET", "/status"),
  recents: () => call<{ files: Recent[] }>("GET", "/recents").then((r) => r.files),
  forget: (path: string) => call<{ files: Recent[] }>("DELETE", "/recents", { path }).then((r) => r.files),
  events: (since: number) => call<{ events: LogEvent[] }>("GET", `/events?since=${since}`).then((r) => r.events),
  analyze: (path: string, audio?: number) => call<Analysis>("POST", "/analyze", { path, audio }),
  play: (options: { path: string; at?: number; audio?: number; convert?: boolean }) =>
    call<Status>("POST", "/play", options),
  control: (action: string, value?: number) => call<Status>("POST", "/control", { action, value }),
  device: (ip: string) => call<Status>("POST", "/device", { ip }),
  rescan: () => call<Status & { found: number }>("POST", "/rescan", {}),
  install: () => call<Status>("POST", "/install", {}),
  cancelInstall: () => call<Status>("DELETE", "/install", {}),
  cache: () => call<{ count: number; bytes: number }>("GET", "/cache"),
  clearCache: () => call<{ count: number; bytes: number }>("DELETE", "/cache", {}),
  frame: (path: string, at: number) =>
    `${__DAEMON__}/frame?path=${encodeURIComponent(path)}&at=${Math.floor(at)}`,
};
