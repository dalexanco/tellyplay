/** Ce que seule l'app native sait faire. Dans un simple navigateur, tout reste inactif. */
import { init, os, window as win } from "@neutralinojs/lib";

const native = "NL_PORT" in window;

export function start(onFiles: (paths: string[]) => void, onOpen: () => void, onDaemonExit: () => void): void {
  // Neutralino transmet ses événements à window : le chemin complet est dans detail.
  window.addEventListener("filesDropped", (e) => {
    const detail = (e as CustomEvent).detail;
    const paths = Array.isArray(detail) ? detail : (detail?.files ?? detail?.paths ?? []);
    onFiles(paths.filter((p: unknown): p is string => typeof p === "string"));
  });
  if (!native) return;
  init();
  // Fermer ne fait que masquer : quitter arrêterait le daemon, donc le film.
  // Un clic sur l'icône du Dock rouvre la fenêtre, Neutralino s'en charge.
  // Pas d'icône de barre de menus : avec elle, Neutralino 6.11 plante en quittant (os::cleanupTray).
  window.addEventListener("windowClose", () => void win.hide());
  window.addEventListener("spawnedProcess", (e) => {
    const { id, action } = (e as CustomEvent).detail ?? {};
    if (id !== daemon || action !== "exit") return;
    daemon = null;
    onDaemonExit();
  });
  window.addEventListener("mainMenuItemClicked", (e) => {
    if ((e as CustomEvent).detail?.id === "open") onOpen();
  });
  window.addEventListener("ready", () => {
    // Sans menu, macOS n'offre ni ⌘Q ni ⌘C.
    void win.setMainMenu([
      { id: "app", text: "tvcast", menuItems: [
        { id: "hide", text: "Masquer tvcast", action: "hide:", shortcut: "h" },
        { id: "quit", text: "Quitter tvcast", action: "terminate:", shortcut: "q" },
      ] },
      { id: "file", text: "Fichier", menuItems: [
        { id: "open", text: "Ouvrir…", shortcut: "o" },
        { id: "close", text: "Fermer la fenêtre", action: "performClose:", shortcut: "w" },
      ] },
      { id: "edit", text: "Édition", menuItems: [
        { id: "copy", text: "Copier", action: "copy:", shortcut: "c" },
        { id: "all", text: "Tout sélectionner", action: "selectAll:", shortcut: "a" },
      ] },
    ]).catch(() => undefined);
  });
}

export async function pickFile(): Promise<string | undefined> {
  if (!native) return undefined;
  const files = await os.showOpenDialog("Choisir une vidéo", {
    filters: [
      { name: "Vidéos", extensions: ["mp4", "mkv", "m4v", "mov", "avi", "webm", "ts"] },
      { name: "Tous les fichiers", extensions: ["*"] },
    ],
  });
  return files[0];
}

let daemon: number | null = null;

export const ownsDaemon = () => daemon !== null;

/** Le daemon vit et meurt avec l'app. Chemin fixé à la compilation : aucun nom de fichier ne passe par ce shell. */
export async function startDaemon(): Promise<void> {
  if (!native || daemon !== null) return;
  const quoted = `'${__TVCAST__.replaceAll("'", `'\\''`)}'`;
  daemon = (await os.spawnProcess(`exec ${quoted} daemon --attached`)).id;
}

export async function stopDaemon(): Promise<void> {
  if (daemon !== null) await os.updateSpawnedProcess(daemon, "exit");
}
