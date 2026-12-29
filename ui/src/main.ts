import { api, Offline, type Status } from "./api";
import { clock, length } from "./format";
import * as native from "./native";
import { BUSY, LIVE, playback, position, state } from "./state";
import * as view from "./view";

const $ = (id: string) => document.getElementById(id)!;
const shown = new Map<string, string>();
let seeking = false;
let request = 0; // seule la dernière analyse demandée compte

function put(id: string, html: string): void {
  if (shown.get(id) === html) return;
  shown.set(id, html);
  $(id).innerHTML = html;
}

function render(): void {
  view.pinFrame();
  const focus = document.activeElement?.id;
  put("bar", view.bar());
  put("devices", view.devices());
  $("devices").hidden = !state.devicesOpen || !state.online;
  put("content", view.content());
  put("foot", view.foot());
  if (focus && document.activeElement?.id !== focus) document.getElementById(focus)?.focus({ preventScroll: true });
  tick();
}

/** Seules les valeurs qui bougent chaque seconde : le reste du document n'est pas touché. */
function tick(): void {
  const p = playback();
  if (!LIVE.includes(p.phase)) return;
  const at = position();
  const slider = document.getElementById("seek") as HTMLInputElement | null;
  if (slider && !seeking) {
    slider.value = String(Math.floor(at));
    slider.style.setProperty("--done", `${(at / (p.duration || 1)) * 100}%`);
  }
  if (!seeking) for (const el of document.querySelectorAll("[data-now]")) el.textContent = clock(at);
  for (const el of document.querySelectorAll("[data-left]")) el.textContent = length((p.duration ?? at) - at);
}

function accept(status: Status): void {
  const before = playback();
  state.status = status;
  state.statusAt = performance.now();
  state.online = true;
  const now = status.playback;
  const wasActive = [...BUSY, ...LIVE].includes(before.phase);
  if (wasActive && !BUSY.includes(now.phase) && !LIVE.includes(now.phase)) void ended();
}

/** Une lecture vient de finir : montrer la suite à donner. */
async function ended(): Promise<void> {
  const p = playback();
  state.recents = await api.recents();
  if (p.phase === "finished" || !p.path || (state.file && state.file.path !== p.path)) return render();
  await openFile(p.path);
  if (["cut", "rejected", "error"].includes(p.phase)) state.outcome = p;
  render();
}

async function guard(work: () => Promise<void>): Promise<void> {
  try {
    await work();
  } catch (err) {
    if (err instanceof Offline) state.online = false;
    else state.notice = err instanceof Error ? err.message : String(err);
  }
  render();
}

async function openFile(path: string, audio?: number): Promise<void> {
  const mine = ++request;
  Object.assign(state, { tab: "main", loading: path, outcome: null, notice: "" });
  if (state.file?.path !== path) state.details = false;
  render();
  try {
    const file = await api.analyze(path, audio);
    if (mine === request) state.file = file;
  } catch (err) {
    if (mine === request) state.file = null;
    throw err;
  } finally {
    if (mine === request) state.loading = null;
  }
}

async function play(path: string, options: { at?: number; convert?: boolean } = {}): Promise<void> {
  const audio = state.file?.path === path ? state.file.audio_index : undefined;
  state.sentRaw = options.convert === false;
  const status = await api.play({ path, audio, ...options });
  Object.assign(state, { file: null, outcome: null, notice: "" });
  accept(status);
}

async function loadLog(): Promise<void> {
  const fresh = await api.events(state.events.at(-1)?.id ?? 0);
  if (fresh.length) state.events = [...state.events, ...fresh].slice(-500);
  if (state.tab === "log") state.cache = await api.cache();
}

async function refresh(): Promise<void> {
  const back = !state.online;
  try {
    accept(await api.status());
    if (back) {
      state.events = [];
      state.recents = await api.recents();
    }
    await loadLog();
  } catch (err) {
    if (!(err instanceof Offline)) throw err;
    state.online = false;
  }
}

/** Lance le daemon s'il n'y en a pas déjà un, puis attend sa réponse. */
async function startDaemon(): Promise<void> {
  state.starting = true;
  render();
  try {
    await refresh();
    if (!state.online) await native.startDaemon();
    for (let i = 0; i < 40 && !state.online; i++) {
      await new Promise((done) => setTimeout(done, 250));
      await refresh();
    }
  } finally {
    state.starting = false;
  }
}

async function reboot(): Promise<void> {
  state.starting = true;
  await native.stopDaemon();
  for (let i = 0; i < 40 && native.ownsDaemon(); i++) await new Promise((done) => setTimeout(done, 250));
  await startDaemon();
}

async function open(): Promise<void> {
  const path = await native.pickFile();
  if (path) await openFile(path);
}

const actions: Record<string, (value: string) => Promise<void> | void> = {
  tab: async (value) => {
    state.tab = value as "main" | "log";
    if (state.online) await loadLog();
  },
  devices: () => void (state.devicesOpen = !state.devicesOpen),
  device: async (ip) => {
    accept(await api.device(ip));
    state.devicesOpen = false;
  },
  scan: async () => {
    state.scanning = true;
    render();
    try {
      accept(await api.rescan());
      const found = state.status!.devices;
      if (!state.status!.device && found.length) state.devicesOpen = true;
      if (!found.length) state.notice = "Aucune TV trouvée. Vérifie qu'elle est allumée et sur le même réseau.";
    } finally {
      state.scanning = false;
    }
  },
  open,
  file: (path) => openFile(path),
  forget: async (path) => void (state.recents = await api.forget(path)),
  play: (path) => play(path),
  resume: (path) => play(path),
  restart: (path) => play(path, { at: 0 }),
  raw: (path) => play(path, { convert: false }),
  back: async () => {
    request++;
    Object.assign(state, { file: null, loading: null, outcome: null });
    state.recents = await api.recents();
  },
  now: () => {
    request++;
    Object.assign(state, { file: null, loading: null, outcome: null, tab: "main" });
  },
  details: () => void (state.details = !state.details),
  toggle: async () => accept(await api.control(playback().phase === "paused" ? "resume" : "pause")),
  skip: async (value) => accept(await api.control("skip", Number(value))),
  stop: async () => accept(await api.control("stop")),
  start: startDaemon,
  reboot,
  purge: async () => {
    state.cache = await api.clearCache();
    if (state.file) state.file = await api.analyze(state.file.path, state.file.audio_index);
  },
  filter: (value) => void (state.problemsOnly = value === "problems"),
  copy: async () => {
    const lines = state.events.map((e) => [new Date(e.time * 1000).toISOString(), e.level, e.message, e.detail].join("\t"));
    await navigator.clipboard.writeText(lines.join("\n"));
    shown.delete("content"); // le libellé est changé à la main, le prochain rendu le remet
    $("b-copy").textContent = "Copié";
    await new Promise((done) => setTimeout(done, 1200));
  },
  dismiss: () => void (state.notice = ""),
};

document.addEventListener("click", (e) => {
  const target = e.target as Element;
  const el = target.closest<HTMLButtonElement>("[data-do]");
  if (state.devicesOpen && !target.closest("#devices, #device")) state.devicesOpen = false;
  if (!el) return render();
  void guard(async () => actions[el.dataset.do!]!(el.dataset.value ?? ""));
});

document.addEventListener("input", (e) => {
  const el = e.target as HTMLInputElement;
  if (el.id !== "seek") return;
  seeking = true;
  el.style.setProperty("--done", `${(Number(el.value) / Number(el.max)) * 100}%`);
  for (const now of document.querySelectorAll("[data-now]")) now.textContent = clock(Number(el.value));
});

document.addEventListener("change", (e) => {
  const el = e.target as HTMLInputElement | HTMLSelectElement;
  if (el.id === "seek") {
    void guard(async () => {
      try {
        accept(await api.control("seek", Number(el.value)));
      } finally {
        seeking = false;
      }
    });
  } else if (el.id === "audio" && state.file) {
    const path = state.file.path;
    void guard(() => openFile(path, Number(el.value)));
  }
});

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && state.devicesOpen) {
    state.devicesOpen = false;
    render();
    $("device").focus();
    return;
  }
  const tag = (e.target as Element).tagName;
  if (e.metaKey || e.ctrlKey || e.altKey || e.repeat || !LIVE.includes(playback().phase) || /INPUT|SELECT/.test(tag)) return;
  if (e.key === " " && tag !== "BUTTON") {
    e.preventDefault();
    void guard(async () => actions.toggle!(""));
  } else if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
    void guard(async () => actions.skip!(e.key === "ArrowLeft" ? "-30" : "30"));
  }
});

native.start(
  (paths) => {
    if (paths[0] && !BUSY.includes(playback().phase)) void guard(() => openFile(paths[0]!));
  },
  () => void guard(open),
  () => {
    state.online = false;
    render();
  },
);
// Sans cela, un fichier déposé remplacerait la page.
for (const type of ["dragover", "drop"]) document.addEventListener(type, (e) => e.preventDefault());
document.addEventListener("dragover", () => document.body.classList.add("dropping"));
for (const type of ["dragleave", "drop", "filesDropped"]) window.addEventListener(type, () => document.body.classList.remove("dropping"));

async function loop(): Promise<void> {
  await guard(refresh);
  setTimeout(() => void loop(), 1000);
}
setInterval(tick, 500);
void guard(startDaemon).then(loop);
