import type { Analysis, LogEvent, Phase, Playback, Recent, Status } from "./api";

export const BUSY: Phase[] = ["analyzing", "converting", "starting"];
export const LIVE: Phase[] = ["playing", "paused"];

export interface State {
  online: boolean | null; // null : pas encore de réponse
  status: Status | null;
  statusAt: number;
  recents: Recent[];
  events: LogEvent[];
  cache: { count: number; bytes: number } | null;
  tab: "main" | "log";
  file: Analysis | null; // fichier préparé à l'écran
  outcome: Playback | null; // fin anormale de la dernière lecture, pour ce fichier
  sentRaw: boolean;
  loading: string | null; // chemin en cours d'analyse
  details: boolean;
  devicesOpen: boolean;
  scanning: boolean;
  problemsOnly: boolean;
  starting: boolean; // le daemon démarre
  notice: string;
}

export const state: State = {
  online: null, status: null, statusAt: 0, recents: [], events: [], cache: null, tab: "main", file: null,
  outcome: null, sentRaw: false, loading: null, details: false, devicesOpen: false, scanning: false,
  problemsOnly: false, starting: true, notice: "",
};

export const playback = (): Playback => state.status?.playback ?? { phase: "idle" };

/** Position estimée entre deux réponses du daemon. */
export function position(): number {
  const p = playback();
  const since = p.phase === "playing" ? (performance.now() - state.statusAt) / 1000 : 0;
  return Math.min((p.position ?? 0) + since, p.duration || Infinity);
}
