/** What only the native app can do. In a plain browser, all of this stays inactive. */
import { init, os, window as win } from "@neutralinojs/lib";
import setupScript from "./setup.sh?raw";

const native = "NL_PORT" in window;
export const available = native;

export function start(onFiles: (paths: string[]) => void, onOpen: () => void, onDaemonExit: () => void): void {
  // Neutralino dispatches its events on window: the full path is in detail.
  // On macOS it only does so for a drop on the title bar, see below for the page.
  window.addEventListener("filesDropped", (e) => {
    const detail = (e as CustomEvent).detail;
    const paths = Array.isArray(detail) ? detail : (detail?.files ?? detail?.paths ?? []);
    onFiles(paths.filter((p: unknown): p is string => typeof p === "string"));
  });
  if (!native) return;
  init();
  // The web view takes the drags over the page before Neutralino sees them. The page gets the
  // drop, but without any path: macOS still has it.
  window.addEventListener("drop", (e) => {
    if (e.dataTransfer?.types.includes("Files")) void draggedPaths().then(onFiles);
  });
  // Closing only hides: quitting would stop the daemon, and therefore the film.
  // Clicking the Dock icon reopens the window; Neutralino takes care of it.
  // No menu bar icon: with one, Neutralino 6.11 crashes on quit (os::cleanupTray).
  window.addEventListener("windowClose", () => void win.hide());
  window.addEventListener("spawnedProcess", (e) => {
    const event = (e as CustomEvent<ProcessEvent>).detail;
    const listener = listeners.get(event.id);
    if (listener) listener(event);
    else early.push(event);
  });
  daemonExit = onDaemonExit;
  window.addEventListener("mainMenuItemClicked", (e) => {
    if ((e as CustomEvent).detail?.id === "open") onOpen();
  });
  window.addEventListener("ready", () => {
    // Without a menu, macOS provides neither ⌘Q nor ⌘C.
    void win.setMainMenu([
      { id: "app", text: "tellyplay", menuItems: [
        { id: "hide", text: "Hide tellyplay", action: "hide:", shortcut: "h" },
        { id: "quit", text: "Quit tellyplay", action: "terminate:", shortcut: "q" },
      ] },
      { id: "file", text: "File", menuItems: [
        { id: "open", text: "Open…", shortcut: "o" },
        { id: "close", text: "Close Window", action: "performClose:", shortcut: "w" },
      ] },
      { id: "edit", text: "Edit", menuItems: [
        { id: "copy", text: "Copy", action: "copy:", shortcut: "c" },
        { id: "all", text: "Select All", action: "selectAll:", shortcut: "a" },
      ] },
    ]).catch(() => undefined);
  });
}

export async function pickFile(): Promise<string | undefined> {
  if (!native) return undefined;
  const files = await os.showOpenDialog("Choose a video", {
    filters: [
      { name: "Videos", extensions: ["mp4", "mkv", "m4v", "mov", "avi", "webm", "ts"] },
      { name: "All files", extensions: ["*"] },
    ],
  });
  return files[0];
}

interface ProcessEvent { id: number; action: "stdOut" | "stdErr" | "exit"; data: unknown }

const listeners = new Map<number, (event: ProcessEvent) => void>();
/** A command that fails right away can finish before its id is known. */
const early: ProcessEvent[] = [];

async function spawn(command: string, onOutput: (text: string) => void, onExit: (code: number) => void): Promise<number> {
  const { id } = await os.spawnProcess(command);
  const listener = ({ action, data }: ProcessEvent) => {
    if (action !== "exit") return onOutput(String(data));
    listeners.delete(id);
    onExit(Number(data));
  };
  listeners.set(id, listener);
  for (const event of early.splice(0)) (event.id === id ? listener(event) : early.push(event));
  return id;
}

const quote = (text: string) => `'${text.replaceAll("'", `'\\''`)}'`;

/** A leading ~/ is the home folder of whoever runs the app. Nothing else in the path is expanded. */
const quoteCommand = (path: string) => (path.startsWith("~/") ? `"$HOME"${quote(path.slice(1))}` : quote(path));

/** Paths of the files of the last drag, kept by macOS on a pasteboard of its own. Constant script. */
async function draggedPaths(): Promise<string[]> {
  const script = `ObjC.import("AppKit");
    const list = $.NSPasteboard.pasteboardWithName($.NSPasteboardNameDrag).propertyListForType("NSFilenamesPboardType");
    JSON.stringify(ObjC.deepUnwrap(list) || [])`;
  let output = "";
  await new Promise<void>((done, fail) => {
    spawn(`exec /usr/bin/osascript -l JavaScript -e ${quote(script)} 2>/dev/null`,
      (text) => (output += text), () => done()).catch(fail);
  });
  return output ? JSON.parse(output) : [];
}

let daemon: number | null = null;
let daemonExit = () => {};

export const ownsDaemon = () => daemon !== null;

/** The daemon lives and dies with the app. Path set at build time: no file name goes through this shell. */
export async function startDaemon(): Promise<void> {
  if (!native || daemon !== null) return;
  let exited = false;
  const id = await spawn(`exec ${quoteCommand(__TELLYPLAY__)} daemon --attached`, () => {}, () => {
    exited = true;
    daemon = null;
    daemonExit();
  });
  if (!exited) daemon = id;
}

export async function stopDaemon(): Promise<void> {
  if (daemon !== null) await os.updateSpawnedProcess(daemon, "exit");
}

/** Why the daemon does not start. See setup.sh. */
export interface Diagnosis {
  problem: "" | "brew" | "python" | "venv" | "repo" | "custom";
  command: string; // what fixes the problem, if there is a command for it
  rebuild: string; // not empty: the command erases the current .venv
  brew: string;
  python: string;
  ffmpeg: string;
  ffprobe: string;
}

/** Only looks. Without the app, nothing can be known about the Mac: null. */
export async function diagnose(): Promise<Diagnosis | null> {
  if (!native) return null;
  const args = [setupScript, "tellyplay-setup", __REPO__, __TELLYPLAY__].map(quote).join(" ");
  let output = "";
  await new Promise<void>((done, fail) => {
    spawn(`exec /bin/sh -c ${args}`, (text) => (output += text), () => done()).catch(fail);
  });
  const found = { problem: "", command: "", rebuild: "", brew: "", python: "", ffmpeg: "", ffprobe: "" };
  for (const line of output.split("\n")) {
    const at = line.indexOf("=");
    const key = line.slice(0, at);
    if (key in found) found[key as keyof typeof found] = line.slice(at + 1);
  }
  return found as Diagnosis;
}

let repair: number | null = null;

/** Run the command shown by the assistant, as is. Return its exit code. */
export async function runRepair(command: string, onOutput: (text: string) => void): Promise<number> {
  try {
    return await new Promise<number>((done, fail) => {
      spawn(command, onOutput, done).then((id) => (repair = id), fail);
    });
  } finally {
    repair = null;
  }
}

export async function cancelRepair(): Promise<void> {
  if (repair !== null) await os.updateSpawnedProcess(repair, "exit");
}

export const BREW_SITE = "https://brew.sh";

/** Open the site in the browser; the app window does not follow external links. */
export async function openBrewSite(): Promise<void> {
  if (native) await spawn(`exec /usr/bin/open ${BREW_SITE}`, () => {}, () => {});
  else window.open(BREW_SITE, "_blank", "noopener");
}
