import { createContext, useContext, useEffect, useReducer, useRef } from "react";
import { api, type Analysis, type Playback } from "./api";
import * as native from "./native";
import { isBusy, isLive, playbackOf, positionOf, useLiveState } from "./state";
import { useDaemon } from "./useDaemon";
import { useSetup } from "./useSetup";

export type Tab = "main" | "log";

interface ScreenState {
  tab: Tab;
  file: Analysis | null; // file being prepared on screen
  loading: string | null; // path being analyzed
  outcome: Playback | null; // abnormal end of the last playback, for this file
  sentRaw: boolean;
  details: boolean;
  devicesOpen: boolean;
  scanning: boolean;
  problemsOnly: boolean;
}

const INITIAL: ScreenState = {
  tab: "main", file: null, loading: null, outcome: null, sentRaw: false,
  details: false, devicesOpen: false, scanning: false, problemsOnly: false,
};

/** The whole state of the window and the available actions. */
export function useTellyplay() {
  const { state: screen, get, patch } = useLiveState(INITIAL);
  const daemon = useDaemon(ended);
  const setup = useSetup(daemon);
  const { guard, accept } = daemon;
  const request = useRef(0); // only the last requested analysis counts
  const listening = useRef(false);
  const current = () => playbackOf(daemon.get().status);

  async function prepare(path: string, audio?: number): Promise<void> {
    const mine = ++request.current;
    const latest = () => mine === request.current;
    if (get().file?.path !== path) patch({ details: false });
    patch({ tab: "main", loading: path, outcome: null });
    daemon.patch({ notice: "" });
    try {
      const file = await api.analyze(path, audio);
      if (latest()) patch({ file });
    } catch (err) {
      if (latest()) patch({ file: null });
      throw err;
    } finally {
      if (latest()) patch({ loading: null });
    }
  }

  /** A playback has just ended: show what to do next. */
  async function ended(p: Playback): Promise<void> {
    await daemon.loadRecents();
    const { file, loading } = get();
    const elsewhere = loading ?? file?.path; // another file is on screen, or about to be
    if (p.phase === "finished" || !p.path || (elsewhere && elsewhere !== p.path)) return;
    await prepare(p.path);
    const abnormal = p.phase === "cut" || p.phase === "rejected" || p.phase === "error";
    if (abnormal && get().file?.path === p.path) patch({ outcome: p });
  }

  /** Leave the prepared file, even if its analysis is still running. */
  function leaveFile(): void {
    request.current++;
    patch({ file: null, loading: null, outcome: null });
  }

  async function scan(): Promise<void> {
    patch({ scanning: true });
    try {
      const status = await api.rescan();
      accept(status);
      if (!status.device && status.devices.length) patch({ devicesOpen: true });
      if (!status.found) {
        daemon.patch({ notice: "Aucune TV trouvée. Vérifie qu'elle est allumée et sur le même réseau." });
      }
    } finally {
      patch({ scanning: false });
    }
  }

  async function pick(): Promise<void> {
    const path = await native.pickFile();
    if (path) await prepare(path);
  }

  const control = (action: string, value?: number) => guard(async () => accept(await api.control(action, value)));

  const actions = {
    selectTab: (tab: Tab) => {
      patch({ tab });
      if (daemon.get().online) void guard(daemon.loadLog);
    },
    toggleDevices: () => patch({ devicesOpen: !get().devicesOpen }),
    closeDevices: () => patch({ devicesOpen: false }),
    chooseDevice: (ip: string) => guard(async () => {
      accept(await api.device(ip));
      patch({ devicesOpen: false });
    }),
    scan: () => guard(scan),
    open: () => guard(pick),
    prepare: (path: string, audio?: number) => guard(() => prepare(path, audio)),
    forget: (path: string) => guard(async () => daemon.patch({ recents: await api.forget(path) })),
    play: (path: string, options: { at?: number; convert?: boolean } = {}) => guard(async () => {
      const { file } = get();
      patch({ sentRaw: options.convert === false });
      const status = await api.play({ path, audio: file?.path === path ? file.audio_index : undefined, ...options });
      patch({ file: null, outcome: null });
      daemon.patch({ notice: "" });
      accept(status);
    }),
    back: () => {
      leaveFile();
      void guard(daemon.loadRecents);
    },
    showPlayback: () => {
      leaveFile();
      patch({ tab: "main" });
    },
    toggleDetails: () => patch({ details: !get().details }),
    togglePause: () => control(current().phase === "paused" ? "resume" : "pause"),
    skip: (seconds: number) => control("skip", seconds),
    seek: (position: number) => control("seek", position),
    stop: () => control("stop"),
    start: () => guard(daemon.start),
    reboot: () => guard(daemon.reboot),
    loadCache: () => guard(daemon.loadCache),
    clearCache: () => guard(async () => {
      daemon.patch({ cache: await api.clearCache() });
      const { file } = get();
      if (file) patch({ file: await api.analyze(file.path, file.audio_index) });
    }),
    showProblems: (problemsOnly: boolean) => patch({ problemsOnly }),
    copyLog: () => guard(() => {
      const lines = daemon.get().events.map((e) => [new Date(e.time * 1000).toISOString(), e.level, e.message, e.detail].join("\t"));
      return navigator.clipboard.writeText(lines.join("\n"));
    }),
    dismiss: () => daemon.patch({ notice: "" }),
  };

  useEffect(() => {
    if (listening.current) return; // StrictMode mounts twice, and native.start cannot be undone
    listening.current = true;
    native.start(
      ([path]) => {
        if (path && !isBusy(current())) void actions.prepare(path);
      },
      () => void actions.open(),
      () => daemon.patch({ online: false }),
    );
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as Element).tagName;
      if (e.metaKey || e.ctrlKey || e.altKey || e.repeat || !isLive(current()) || /INPUT|SELECT/.test(tag)) return;
      if (e.key === " " && tag !== "BUTTON") {
        e.preventDefault();
        void actions.togglePause();
      } else if (e.key === "ArrowLeft") void actions.skip(-30);
      else if (e.key === "ArrowRight") void actions.skip(30);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);

  return { ...daemon.state, ...screen, ...actions, guard, setup, playback: playbackOf(daemon.state.status) };
}

export const Tellyplay = createContext<ReturnType<typeof useTellyplay> | null>(null);

export function useApp() {
  const app = useContext(Tellyplay);
  if (!app) throw new Error("useApp hors de <App>");
  return app;
}

/** Playback position, moving forward between two answers from the daemon. */
export function usePosition(): number {
  const { playback, statusAt } = useApp();
  const [, tick] = useReducer((n: number) => n + 1, 0);
  useEffect(() => {
    const timer = setInterval(tick, 500);
    return () => clearInterval(timer);
  }, []);
  return positionOf(playback, statusAt);
}
