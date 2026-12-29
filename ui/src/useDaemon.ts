import { useEffect, useRef } from "react";
import { api, Offline, type LogEvent, type Playback, type Recent, type Status } from "./api";
import * as native from "./native";
import { isActive, playbackOf, previewAt, useLiveState } from "./state";

interface DaemonState {
  online: boolean | null; // null: no answer yet
  starting: boolean; // the daemon is starting
  status: Status | null;
  statusAt: number;
  frame: { path: string; at: number }; // reference frame of the playback: the one it started from
  recents: Recent[];
  events: LogEvent[];
  cache: { count: number; bytes: number } | null;
  diagnosis: native.Diagnosis | null; // taken when the daemon could not start
  notice: string; // latest error to show
}

const INITIAL: DaemonState = {
  online: null, starting: true, status: null, statusAt: 0, frame: { path: "", at: 0 },
  recents: [], events: [], cache: null, diagnosis: null, notice: "",
};

const wait = (ms: number) => new Promise((done) => setTimeout(done, ms));

/** What the daemon says, polled every second. Every function reads the current state again: none goes stale. */
export function useDaemon(onEnded: (playback: Playback) => Promise<void>) {
  const { state, get, patch } = useLiveState(INITIAL);
  const boot = useRef<Promise<unknown>>(null);

  /** Run an action; an error becomes a notice, silence from the daemon becomes the stopped state. */
  async function guard(work: () => Promise<unknown>): Promise<boolean> {
    try {
      await work();
      return true;
    } catch (err) {
      if (err instanceof Offline) patch({ online: false });
      else patch({ notice: err instanceof Error ? err.message : String(err) });
      return false;
    }
  }

  function accept(status: Status): void {
    const before = playbackOf(get().status);
    const now = playbackOf(status);
    patch({ status, statusAt: performance.now(), online: true, diagnosis: null });
    if (now.path && now.duration && now.path !== get().frame.path) {
      patch({ frame: { path: now.path, at: previewAt(now.position ?? 0, now.duration) } });
    }
    if (isActive(before) && !isActive(now)) void guard(() => onEnded(now));
  }

  const loadRecents = async () => patch({ recents: await api.recents() });
  const loadCache = async () => patch({ cache: await api.cache() });

  async function loadLog(): Promise<void> {
    const fresh = await api.events(get().events.at(-1)?.id ?? 0);
    const { events } = get(); // another poll may have gone through in the meantime
    const last = events.at(-1)?.id ?? 0;
    const added = fresh.filter((e) => e.id > last);
    if (added.length) patch({ events: [...events, ...added].slice(-500) });
  }

  async function refresh(): Promise<void> {
    const back = !get().online;
    try {
      accept(await api.status());
      if (back) {
        patch({ events: [] });
        await loadRecents();
      }
      await loadLog();
    } catch (err) {
      if (!(err instanceof Offline)) throw err;
      patch({ online: false });
    }
  }

  /** Start the daemon unless there is one already, then wait for its answer. */
  async function start(): Promise<void> {
    patch({ starting: true });
    try {
      await refresh();
      if (!get().online) await native.startDaemon();
      for (let i = 0; i < 40 && !get().online; i++) {
        await wait(250);
        await refresh();
        if (!native.ownsDaemon() && native.available) break; // it stopped right away: no point in waiting
      }
      if (!get().online) patch({ diagnosis: await native.diagnose() });
    } finally {
      patch({ starting: false });
    }
  }

  async function reboot(): Promise<void> {
    patch({ starting: true });
    await native.stopDaemon();
    for (let i = 0; i < 40 && native.ownsDaemon(); i++) await wait(250);
    await start();
  }

  useEffect(() => {
    let mounted = true;
    let timer = 0;
    const loop = async () => {
      await guard(refresh);
      if (mounted) timer = window.setTimeout(loop, 1000);
    };
    // StrictMode mounts twice: the daemon is started only once, only the polling starts over.
    boot.current ??= guard(start);
    void boot.current.then(() => {
      if (mounted) void loop();
    });
    return () => {
      mounted = false;
      clearTimeout(timer);
    };
  }, []);

  return { state, get, patch, guard, accept, loadRecents, loadCache, loadLog, start, reboot };
}
