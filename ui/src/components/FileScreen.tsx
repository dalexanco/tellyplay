import type { ReactNode } from "react";
import type { Analysis } from "../api";
import { clock, fileName, language, length, lower, size } from "../format";
import { isLive, previewAt } from "../state";
import { useApp } from "../useTellyplay";
import { Button, Row, Stage, Verdict } from "./ui";

export function FileScreen({ file: f }: { file: Analysis }) {
  const { playback, details, back, open, toggleDetails } = useApp();
  const live = isLive(playback);
  return (
    <>
      <Row className="justify-between">
        <Button kind="small" onClick={back}>{live ? "Retour à la lecture" : "Retour"}</Button>
        <Button id="b-open" kind="small" onClick={open}>Ouvrir…</Button>
      </Row>
      <Stage
        path={f.path}
        at={previewAt(f.position, f.duration)}
        title={f.title}
        sub={`${fileName(f.path)}, ${length(f.duration)}, ${size(f.size)}`}
      >
        <Advice file={f} />
        {f.audio.length > 1 && f.verdict !== "unsupported" && <AudioChoice file={f} />}
        {live && <p className="text-[13.5px] text-soft">Remplacera la lecture en cours.</p>}
        <Row><Choices file={f} /></Row>
      </Stage>
      <section>
        <Button kind="link" aria-expanded={details} onClick={toggleDetails}>{details ? "Masquer le détail" : "Détail du fichier"}</Button>
        {details && <Details file={f} />}
      </section>
    </>
  );
}

/** Le fichier avait été envoyé tel quel, et une copie convertie reste à essayer. */
function useRawRejected(f: Analysis): boolean {
  const { outcome, sentRaw } = useApp();
  return outcome?.phase === "rejected" && sentRaw && f.verdict === "convert";
}

/** Ce qui s'est passé, ou ce qui va se passer. */
function Advice({ file: f }: { file: Analysis }) {
  const { outcome, status } = useApp();
  const rawRejected = useRawRejected(f);

  if (f.verdict === "unsupported") {
    const found = f.checks.find((c) => c.blocking)?.found ?? "";
    return <Say tone="bad" title="Cette vidéo ne peut pas être lue">Elle est en {found}. tellyplay ne gère que le H.264 8 bits et ne réencode pas l'image.</Say>;
  }
  if (outcome?.phase === "cut") {
    return <Say tone="bad" title={outcome.message ?? "Lecture coupée"}>Tu peux reprendre où tu en étais.</Say>;
  }
  if (outcome?.phase === "rejected") {
    return (
      <Say tone="bad" title="La TV n'a pas pu lire ce fichier">
        {rawRejected ? "Il a été envoyé sans conversion. Une copie convertie devrait passer." : "Le détail de l'erreur est dans Activité."}
      </Say>
    );
  }
  if (outcome?.phase === "error") {
    return <Say tone="bad" title={outcome.message ?? "La lecture a échoué"}>Le détail est dans Activité.</Say>;
  }
  if (!status?.device) return <Say tone="bad" title="Aucune TV choisie">Allume-la, puis lance la recherche.</Say>;
  if (f.verdict === "compatible") return <Verdict tone="good">Compatible, lecture directe</Verdict>;
  if (f.ready) return <Verdict tone="good">Copie déjà prête</Verdict>;
  const fixes = f.checks.filter((c) => c.fix).map((c) => `${c.name} : ${lower(c.fix)}`);
  return <Say tone="warn" title="Une copie sera préparée">{fixes.map((t, i) => (i ? lower(t) : t)).join(" ; ")}. L'image n'est pas réencodée.</Say>;
}

const Say = ({ tone, title, children }: { tone: "bad" | "warn"; title: string; children: ReactNode }) => (
  <>
    <Verdict tone={tone}>{title}</Verdict>
    <p className="text-soft">{children}</p>
  </>
);

/** Les boutons qui vont avec le conseil. */
function Choices({ file: f }: { file: Analysis }) {
  const { outcome, status, scanning, open, scan, play, selectTab } = useApp();
  const rawRejected = useRawRejected(f);
  if (f.verdict === "unsupported") return <Button id="b-open" onClick={open}>Ouvrir un autre fichier…</Button>;

  const started = f.position >= 1;
  const failed = outcome?.phase === "rejected" || outcome?.phase === "error";
  const label = rawRejected ? "Convertir et lire"
    : failed ? "Réessayer"
    : started ? `Reprendre à ${clock(f.position)}` : "Lire sur la TV";
  return (
    <>
      {status?.device
        ? <Button kind="main" onClick={() => play(f.path)}>{label}</Button>
        : <Button kind="main" disabled={scanning} onClick={scan}>{scanning ? "Recherche…" : "Chercher la TV"}</Button>}
      {!failed && started && <Button disabled={!status?.device} onClick={() => play(f.path, { at: 0 })}>Depuis le début</Button>}
      {failed && !rawRejected && <Button onClick={() => selectTab("log")}>Voir l'activité</Button>}
    </>
  );
}

const SOUND: Record<number, string> = { 1: "mono", 2: "stéréo", 6: "5.1", 8: "7.1" };

function AudioChoice({ file: f }: { file: Analysis }) {
  const { prepare } = useApp();
  return (
    <label className="grid w-full gap-1 text-[13.5px] text-soft">
      Langue
      <select
        value={f.audio_index}
        onChange={(e) => prepare(f.path, Number(e.target.value))}
        className="min-h-9.5 w-full rounded-[9px] border border-line bg-win px-2.5 text-ink"
      >
        {f.audio.map((t, i) => (
          <option key={i} value={i}>
            {[
              language(t.language) || `Piste ${i + 1}`,
              t.title,
              `${t.codec.toUpperCase()} ${SOUND[t.channels] ?? `${t.channels} canaux`}`,
            ].filter(Boolean).join(", ")}
          </option>
        ))}
      </select>
    </label>
  );
}

/** Détail par flux, et de quoi passer outre la conversion. */
function Details({ file: f }: { file: Analysis }) {
  const { status, play } = useApp();
  return (
    <>
      <dl className="border-t border-line text-[14.5px]">
        {f.checks.map((c, i) => (
          <div key={i} className="grid grid-cols-[110px_1fr_1fr] gap-3 border-b border-line py-2">
            <dt className="text-soft">{c.name}</dt>
            <dd>{c.found}</dd>
            <dd className="font-semibold">{c.fix || "Inchangé"}</dd>
          </div>
        ))}
      </dl>
      {f.verdict === "convert" && !f.ready && status?.device && (
        <Button kind="link" onClick={() => play(f.path, { convert: false })}>Envoyer sans convertir, pour essayer</Button>
      )}
    </>
  );
}
