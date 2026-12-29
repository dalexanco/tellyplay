import { useCallback, useRef, useState } from "react";
import type { Phase, Playback, Status } from "./api";

const BUSY: Phase[] = ["analyzing", "converting", "starting"];
const LIVE: Phase[] = ["playing", "paused"];

/** La lecture se prépare. */
export const isBusy = (p: Playback) => BUSY.includes(p.phase);
/** La vidéo est à l'écran de la TV. */
export const isLive = (p: Playback) => LIVE.includes(p.phase);
export const isActive = (p: Playback) => isBusy(p) || isLive(p);

const IDLE: Playback = { phase: "idle" };
export const playbackOf = (status: Status | null): Playback => status?.playback ?? IDLE;

/** Position estimée entre deux réponses du daemon. */
export function positionOf(p: Playback, statusAt: number): number {
  const since = p.phase === "playing" ? (performance.now() - statusAt) / 1000 : 0;
  return Math.min((p.position ?? 0) + since, p.duration || Infinity);
}

/** Une vidéo commence souvent par du noir : sans position, on prend une image un peu plus loin. */
export const previewAt = (at: number, duration: number) => (at >= 1 ? at : Math.min(300, duration * 0.1));

/** État React qu'une action asynchrone peut relire à jour après une attente. */
export function useLiveState<T extends object>(initial: T) {
  const [state, setState] = useState(initial);
  const ref = useRef(state);
  const get = useCallback(() => ref.current, []);
  const patch = useCallback((change: Partial<T>) => {
    ref.current = { ...ref.current, ...change };
    setState(ref.current);
  }, []);
  return { state, get, patch };
}
