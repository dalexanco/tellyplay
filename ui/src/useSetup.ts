import { useEffect, useRef, useState } from "react";
import { api, type Install } from "./api";
import * as native from "./native";
import { isActive, playbackOf, useLiveState } from "./state";
import type { useDaemon } from "./useDaemon";

/** Le premier manque à régler ; "" : tout est là. */
export type Need = "ffmpeg" | native.Diagnosis["problem"];

const IDLE: Install = { command: null, state: "idle", error: "", lines: [] };
const DONE_MS = 2500; // le temps de lire « Tout est prêt »

/** L'assistant : ce qui manque pour lire une vidéo, et son installation si on la demande. */
export function useSetup(daemon: ReturnType<typeof useDaemon>) {
  const { online, starting, status, diagnosis } = daemon.state;
  // Tant que le daemon ne démarre pas, l'app installe elle-même ; ensuite c'est lui.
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

  /** Regarde à nouveau ce qui manque ; relance le daemon dès que plus rien ne l'en empêche. */
  async function check(): Promise<void> {
    if (daemon.get().online || daemon.get().starting) return;
    const before = daemon.get().diagnosis?.problem;
    const found = await native.diagnose();
    if (!found || daemon.get().online) return;
    if (found.problem !== before) patch(IDLE); // l'erreur affichée concernait l'étape précédente
    daemon.patch({ diagnosis: found });
    if (!found.problem) await daemon.start();
  }

  // Le daemon est déjà sondé chaque seconde ; sans lui, c'est ici qu'on voit arriver ce qui manquait.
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
