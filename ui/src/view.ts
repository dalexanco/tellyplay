import { api, type Analysis, type Recent } from "./api";
import { clock, day, esc, fileName, language, length, lower, size } from "./format";
import { ownsDaemon } from "./native";
import { BUSY, LIVE, playback, state } from "./state";

const button = (action: string, label: string, kind = "", value = "", disabled = false) =>
  `<button id="b-${action}${value ? `-${hash(value)}` : ""}" class="${kind}" data-do="${action}" data-value="${esc(value)}"${disabled ? " disabled" : ""}>${label}</button>`;

/** Identifiant stable, pour rendre le focus au même bouton après un nouveau rendu. */
const hash = (text: string) => [...text].reduce((h, c) => (Math.imul(h, 31) + c.charCodeAt(0)) | 0, 7).toString(36);

const image = (path: string, at: number) =>
  `<span class="frame"><img src="${esc(api.frame(path, at))}" alt="" onerror="this.remove()"></span>`;

export function bar(): string {
  const device = state.status?.device;
  const tab = (id: string, label: string) =>
    `<button id="t-${id}" data-do="tab" data-value="${id}" aria-pressed="${state.tab === id}">${label}</button>`;
  return `<nav class="seg">${tab("main", "Lecteur")}${tab("log", "Activité")}</nav>
    <button id="device" class="device" data-do="devices" aria-expanded="${state.devicesOpen}"${state.online ? "" : " disabled"}>
      <i class="dot ${device ? "" : "off"}"></i><span>${device ? esc(device.name) : "Choisir une TV"}</span>
      <svg width="10" height="7" viewBox="0 0 10 7" aria-hidden="true"><path d="m1 1 4 4 4-4"/></svg></button>`;
}

export function devices(): string {
  const { status, scanning } = state;
  const active = [...BUSY, ...LIVE].includes(playback().phase);
  const list = (status?.devices ?? [])
    .map((d) => `<button id="d-${hash(d.ip)}" data-do="device" data-value="${esc(d.ip)}" aria-pressed="${d.ip === status?.device?.ip}"${active ? " disabled" : ""}>
      <b>${esc(d.name)}</b><small>${esc([d.model, d.ip].filter(Boolean).join(", "))}</small></button>`)
    .join("");
  return `${list || `<p>Aucune TV connue pour le moment.</p>`}
    <footer><span>${active ? "Arrête la lecture pour changer de TV." : "La TV doit être allumée, sur le même réseau que ce Mac."}</span>
    ${button("scan", scanning ? "Recherche…" : "Chercher les TV", "small", "", scanning || active)}</footer>`;
}

function dropZone(): string {
  return `<section class="drop"><svg viewBox="0 0 62 48" aria-hidden="true"><rect x="2" y="2" width="58" height="37" rx="4"/><path d="M20 46h22M31 30V13m-8 7 8-8 8 8"/></svg>
    <div><b>Dépose une vidéo ici</b><span class="soft">MP4 ou MKV. L'original n'est jamais modifié.</span></div>
    ${button("open", "Ouvrir…", "main", "", !state.online)}</section>`;
}

function recent(r: Recent): string {
  const where = r.exists ? `Reste ${length(r.duration - r.position)}${r.watched ? `, vu ${day(r.watched)}` : ""}` : "Fichier introuvable";
  return `<li>${r.exists ? image(r.path, r.position) : `<span class="frame"></span>`}
    <button id="o-${hash(r.path)}" class="title" data-do="file" data-value="${esc(r.path)}"${r.exists ? "" : " disabled"}><b>${esc(r.title)}</b>
      <span class="soft">${where}</span><span class="progress"><i style="width:${Math.min(100, (r.position / r.duration) * 100 || 0)}%"></i></span></button>
    <span class="row">${r.exists ? button("resume", `Reprendre à ${clock(r.position)}`, "", r.path, !state.online || !state.status?.device) : ""}
    <button id="x-${hash(r.path)}" class="quiet" data-do="forget" data-value="${esc(r.path)}" aria-label="Retirer ${esc(r.title)} de la liste" title="Retirer de la liste">✕</button></span></li>`;
}

function home(): string {
  return `${dropZone()}<section><h2>Reprendre</h2>${
    state.recents.length
      ? `<ul class="recents">${state.recents.map(recent).join("")}</ul>`
      : `<p class="soft">Les vidéos commencées apparaîtront ici.</p>`
  }</section>`;
}

function trackLabel(f: Analysis, i: number): string {
  const t = f.audio[i]!;
  const sound = { 1: "mono", 2: "stéréo", 6: "5.1", 8: "7.1" }[t.channels] ?? `${t.channels} canaux`;
  return [language(t.language) || `Piste ${i + 1}`, t.title, `${t.codec.toUpperCase()} ${sound}`].filter(Boolean).join(", ");
}

function file(f: Analysis): string {
  const outcome = state.outcome;
  const tv = state.status?.device;
  const resume = f.position >= 1 ? `Reprendre à ${clock(f.position)}` : "Lire sur la TV";
  const main = (label: string) =>
    tv ? button("play", label, "main", f.path) : button("scan", state.scanning ? "Recherche…" : "Chercher la TV", "main", "", state.scanning);
  const restart = f.position >= 1 ? button("restart", "Depuis le début", "", f.path, !tv) : "";
  let text: string;
  let actions = main(resume) + restart;

  if (f.verdict === "unsupported") {
    const found = f.checks.find((c) => c.blocking)?.found ?? "";
    text = `<p class="verdict bad">Cette vidéo ne peut pas être lue</p><p class="soft">Elle est en ${esc(found)}. tvcast ne gère que le H.264 8 bits et ne réencode pas l'image.</p>`;
    actions = button("open", "Ouvrir un autre fichier…");
  } else if (outcome?.phase === "cut") {
    text = `<p class="verdict bad">${esc(outcome.message ?? "Lecture coupée")}</p><p class="soft">Tu peux reprendre où tu en étais.</p>`;
  } else if (outcome?.phase === "rejected") {
    const raw = state.sentRaw && f.verdict === "convert";
    text = `<p class="verdict bad">La TV n'a pas pu lire ce fichier</p><p class="soft">${
      raw ? "Il a été envoyé sans conversion. Une copie convertie devrait passer." : "Le détail de l'erreur est dans Activité."
    }</p>`;
    actions = main(raw ? "Convertir et lire" : "Réessayer") + (raw ? "" : button("tab", "Voir l'activité", "", "log"));
  } else if (outcome?.phase === "error") {
    text = `<p class="verdict bad">${esc(outcome.message ?? "La lecture a échoué")}</p><p class="soft">Le détail est dans Activité.</p>`;
    actions = main("Réessayer") + button("tab", "Voir l'activité", "", "log");
  } else if (!tv) {
    text = `<p class="verdict bad">Aucune TV choisie</p><p class="soft">Allume-la, puis lance la recherche.</p>`;
  } else if (f.verdict === "compatible") {
    text = `<p class="verdict good">Compatible, lecture directe</p>`;
  } else if (f.ready) {
    text = `<p class="verdict good">Copie déjà prête</p>`;
  } else {
    const fixes = f.checks.filter((c) => c.fix).map((c) => `${c.name} : ${lower(c.fix)}`);
    text = `<p class="verdict warn">Une copie sera préparée</p><p class="soft">${esc(fixes.map((t, i) => (i ? lower(t) : t)).join(" ; "))}. L'image n'est pas réencodée.</p>`;
  }
  const tracks =
    f.audio.length > 1 && f.verdict !== "unsupported"
      ? `<label for="audio">Langue<select id="audio">${f.audio.map((_, i) => `<option value="${i}"${i === f.audio_index ? " selected" : ""}>${esc(trackLabel(f, i))}</option>`).join("")}</select></label>`
      : "";
  const replaces = LIVE.includes(playback().phase) ? `<p class="soft small-text">Remplacera la lecture en cours.</p>` : "";
  const details = state.details
    ? `<dl>${f.checks.map((c) => `<div><dt>${esc(c.name)}</dt><dd>${esc(c.found)}</dd><dd>${esc(c.fix) || "Inchangé"}</dd></div>`).join("")}</dl>
      ${f.verdict === "convert" && !f.ready && tv ? button("raw", "Envoyer sans convertir, pour essayer", "link", f.path) : ""}`
    : "";
  return `<div class="row between">${button("back", LIVE.includes(playback().phase) ? "Retour à la lecture" : "Retour", "small")}${button("open", "Ouvrir…", "small")}</div>
    ${stage(f.path, preview(f.position, f.duration), f.title, `${fileName(f.path)}, ${length(f.duration)}, ${size(f.size)}`, `${text}${tracks}${replaces}<div class="row">${actions}</div>`)}
    <section><button id="b-details" class="link" data-do="details" aria-expanded="${state.details}">${state.details ? "Masquer le détail" : "Détail du fichier"}</button>${details}</section>`;
}

/** Une vidéo commence souvent par du noir : sans position, on prend une image un peu plus loin. */
const preview = (at: number, duration: number) => (at >= 1 ? at : Math.min(300, duration * 0.1));

function stage(path: string, at: number, title: string, sub: string, body: string): string {
  return `<section class="stage"><div class="tv">${image(path, at)}</div>
    <div class="info"><div><h1>${esc(title)}</h1><p class="name">${esc(sub)}</p></div>${body}</div></section>`;
}

function busy(): string {
  const p = playback();
  const percent = Math.round((p.progress ?? 0) * 100);
  const text = {
    analyzing: `<p class="verdict">Analyse du fichier…</p>`,
    converting: `<p class="verdict">Préparation de la copie</p><div class="wide"><span class="progress big"><i style="width:${percent}%"></i></span><span class="soft small-text">${percent} %, la lecture démarre ensuite toute seule</span></div>`,
    starting: `<p class="verdict">Ouverture sur ${esc(p.device?.name ?? "la TV")}…</p>${(p.attempt ?? 1) > 1 ? `<p class="soft">La TV a refusé, essai ${p.attempt} sur 3.</p>` : ""}`,
  }[p.phase as string];
  return stage(p.path!, frameAt, p.title ?? "", fileName(p.path!), `${text}<div class="row">${button("stop", "Annuler")}</div>`);
}

function player(): string {
  const p = playback();
  const paused = p.phase === "paused";
  return `${stage(p.path!, frameAt, p.title ?? "", fileName(p.path!), `<p class="verdict ${paused ? "" : "good"}">${paused ? "En pause" : "En lecture"} sur ${esc(p.device?.name ?? "la TV")}</p>
    <p class="soft">Reste <span data-left></span>. Tu peux fermer la fenêtre, mais pas quitter tvcast.</p>`)}
    <section class="seek"><span data-now></span><input id="seek" type="range" min="0" max="${Math.floor(p.duration ?? 0)}" aria-label="Position dans la vidéo"><span>${clock(p.duration ?? 0)}</span></section>
    <section class="row">${button("skip", "−30 s", "", "-30")}${button("toggle", paused ? "Reprendre" : "Pause", "main")}${button("skip", "+30 s", "", "30")}
    <span class="grow"></span>${button("open", "Ouvrir…")}${button("stop", "Arrêter")}</section>`;
}

/** L'image de repère reste celle du départ : inutile d'en extraire une par seconde. */
let frameAt = 0;
let frameFor = "";
export function pinFrame(): void {
  const p = playback();
  if (p.path && p.duration && p.path !== frameFor) {
    frameFor = p.path;
    frameAt = preview(p.position ?? 0, p.duration ?? 0);
  }
}

function log(): string {
  const events = state.events.filter((e) => !state.problemsOnly || e.level !== "info").reverse();
  const missing = Object.entries(state.status?.tools ?? {}).filter(([, ok]) => !ok).map(([name]) => name);
  const on = state.online;
  const active = [...BUSY, ...LIVE].includes(playback().phase);
  const service = !on ? button("start", "Relancer", "small", "", state.starting)
    : ownsDaemon() ? button("reboot", "Redémarrer", "small", "", state.starting || active) : "";
  const cache = state.cache;
  const filter = (value: string, label: string, pressed: boolean) =>
    `<button id="f-${value}" data-do="filter" data-value="${value}" aria-pressed="${pressed}">${label}</button>`;
  return `<section class="services"><div><h2>Daemon ${on ? "actif" : "arrêté"}</h2>
      <p class="soft">${on ? (missing.length ? `Introuvable : ${missing.join(", ")}.` : "Il s'arrête avec l'app. ffmpeg et ffprobe trouvés.") : "Aucune lecture ni analyse possible."}</p><div class="row">${service}</div></div>
    <div><h2>Copies converties</h2><p class="soft">${cache?.count ? `${cache.count} fichier${cache.count > 1 ? "s" : ""}, ${size(cache.bytes)}` : "Aucune copie pour le moment."}</p>
      <div class="row">${button("purge", "Vider", "small", "", !cache?.count || active)}</div></div></section>
    <section><div class="row between"><div class="seg">${filter("all", "Tout", !state.problemsOnly)}${filter("problems", "Problèmes", state.problemsOnly)}</div>${button("copy", "Copier le journal", "small", "", !events.length)}</div>
    <ol class="events">${events
      .map((e) => `<li class="${e.level}"><time>${new Date(e.time * 1000).toLocaleString("fr-FR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit" })}</time><div><p>${esc(e.message)}</p>${e.detail ? `<code>${esc(e.detail)}</code>` : ""}</div></li>`)
      .join("") || `<li><span></span><p class="soft">${state.problemsOnly ? "Aucun problème." : "Le journal est vide."}</p></li>`}</ol></section>`;
}

function offline(): string {
  return `<section class="alert"><div><b>Le daemon s'est arrêté</b><span>Sans lui, rien ne peut être lu.</span></div>${button("start", "Relancer")}</section>`;
}

export function content(): string {
  const notice = state.notice ? `<section class="alert" role="alert"><span>${esc(state.notice)}</span>${button("dismiss", "Fermer", "small")}</section>` : "";
  if (state.starting && !state.online) return `<p class="soft" role="status">Démarrage…</p>`;
  if (state.tab === "log") return notice + log();
  const alert = state.online ? "" : offline();
  const phase = playback().phase;
  const body = !state.online ? home()
    : BUSY.includes(phase) ? busy()
    : state.loading ? `<p class="verdict" role="status">Analyse de ${esc(fileName(state.loading))}…</p>`
    : state.file ? file(state.file)
    : LIVE.includes(phase) ? player()
    : home();
  return alert + notice + body;
}

export function foot(): string {
  const p = playback();
  const hidden = LIVE.includes(p.phase) && state.online && (state.tab === "log" || state.file || state.loading);
  const mini = hidden
    ? `<div class="mini"><button id="b-now" class="title" data-do="now"><b>${esc(p.title ?? "")}</b><span class="soft"><span data-now></span> sur ${clock(p.duration ?? 0)}</span></button>${button("toggle", p.phase === "paused" ? "Reprendre" : "Pause", "small")}</div>`
    : "";
  const last = state.events.at(-1);
  return `${mini}<div class="status"><button id="b-daemon" data-do="tab" data-value="log"><i class="dot ${state.online ? "" : "off"}"></i>Daemon ${state.online ? "actif" : "arrêté"}</button><span>${last ? `${new Date(last.time * 1000).toLocaleTimeString("fr-FR")} ${esc(last.message)}` : ""}</span></div>`;
}
