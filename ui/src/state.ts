import { useCallback, useRef, useState } from "react";
import type { Phase, Playback, Status } from "./api";

const BUSY: Phase[] = ["analyzing", "converting", "starting"];
const LIVE: Phase[] = ["playing", "paused"];

/** Playback is being prepared. */
export const isBusy = (p: Playback) => BUSY.includes(p.phase);
/** The video is on the TV screen. */
export const isLive = (p: Playback) => LIVE.includes(p.phase);
export const isActive = (p: Playback) => isBusy(p) || isLive(p);

const IDLE: Playback = { phase: "idle" };
export const playbackOf = (status: Status | null): Playback => status?.playback ?? IDLE;

/** Estimated position between two answers from the daemon. */
export function positionOf(p: Playback, statusAt: number): number {
  const since = p.phase === "playing" ? (performance.now() - statusAt) / 1000 : 0;
  return Math.min((p.position ?? 0) + since, p.duration || Infinity);
}

/** Videos often start with black: without a position, take a frame a little further in. */
export const previewAt = (at: number, duration: number) => (at >= 1 ? at : Math.min(300, duration * 0.1));

/** React state that an async action can read again, up to date, after waiting. */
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
