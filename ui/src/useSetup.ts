import { useEffect, useRef, useState } from "react";
import { api, type Install } from "./api";
import * as native from "./native";
import { isActive, playbackOf, useLiveState } from "./state";
import type { useDaemon } from "./useDaemon";

/** The first missing thing to fix; "": everything is there. */
export type Need = "ffmpeg" | native.Diagnosis["problem"];

const IDLE: Install = { command: null, state: "idle", error: "", lines: [] };
const DONE_MS = 2500; // long enough to read the "all set" message

/** The setup assistant: what is missing to play a video, and its installation when asked for. */
export function useSetup(daemon: ReturnType<typeof useDaemon>) {
  const { online, starting, status, diagnosis } = daemon.state;
  // As long as the daemon does not start, the app installs things itself; after that, the daemon does.
  const { state: repair, get, patch } = useLiveState(IDLE);
  const cancelled = useRef(false);
  const [open, setOpen] = useState(false);

  const missing = Object.entries(status?.tools ?? {}).filter(([, found]) => !found).map(([name]) => name);
  const need: Need = !online ? (diagnosis?.problem ?? "")
    : !status?.install || !missing.length || isActive(playbackOf(status)) ? ""
    : status.install.command || status.install.state === "running" ? "ffmpeg" : "brew";
  const install: Install = online ? (status?.install ?? IDLE) : { ...repair, command: diagnosis?.command || null };

  useEffect(() => {
    if (need) return setOpen(true);
    if (!open || !online) return;
    const timer = setTimeout(() => setOpen(false), DONE_MS);
    return () => clearTimeout(timer);
  }, [need, open, online]);

  /** Check again what is missing; restart the daemon once nothing prevents it. */
  async function check(): Promise<void> {
    if (daemon.get().online || daemon.get().starting) return;
    const before = daemon.get().diagnosis?.problem;
    const found = await native.diagnose();
    if (!found || daemon.get().online) return;
    if (found.problem !== before) patch(IDLE); // the error on screen was about the previous step
    daemon.patch({ diagnosis: found });
    if (!found.problem) await daemon.start();
  }

  // The daemon is already polled every second; without it, this is where missing things are seen arriving.
  const waiting = !online && !starting && !!need && repair.state !== "running";
  useEffect(() => {
    if (!waiting) return;
    let timer = 0;
    let mounted = true;
    const loop = async () => {
      await daemon.guard(check);
      if (mounted) timer = window.setTimeout(loop, 3000);
    };
    timer = window.setTimeout(loop, 3000);
    return () => {
      mounted = false;
      clearTimeout(timer);
    };
  }, [waiting]);

  async function run(): Promise<void> {
    if (daemon.get().online) return daemon.accept(await api.install());
    const { command, problem } = daemon.get().diagnosis ?? {};
    if (!command || get().state === "running") return;
    cancelled.current = false;
    patch({ state: "running", error: "", lines: [] });
    let text = "";
    try {
      const code = await native.runRepair(command, (added) => {
        text = (text + added).slice(-20_000);
        patch({ lines: text.split(/[\r\n]+/).filter((line) => line.trim()).slice(-200) });
      });
      if (cancelled.current) return patch(IDLE);
      if (code) return patch({ state: "failed", error: `La commande s'est arrêtée avec le code ${code}` });
      await check();
      if (daemon.get().diagnosis?.problem === problem) {
        patch({ state: "failed", error: "La commande a terminé, mais il manque toujours la même chose" });
      } else patch(IDLE);
    } catch (err) {
      patch({ state: "failed", error: err instanceof Error ? err.message : "La commande n'a pas pu être lancée" });
    }
  }

  async function cancel(): Promise<void> {
    if (daemon.get().online) return daemon.accept(await api.cancelInstall());
    cancelled.current = true;
    await native.cancelRepair();
  }

  return {
    need, install, missing, diagnosis,
    visible: need !== "" || (open && (!!online || starting)),
    run: () => daemon.guard(run),
    cancel: () => daemon.guard(cancel),
    close: () => setOpen(false),
  };
}
