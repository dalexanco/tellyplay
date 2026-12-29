import type { Playback } from "../api";
import { fileName } from "../format";
import { useApp } from "../useTellyplay";
import { Button, Progress, Row, Stage, Verdict } from "./ui";

export function Preparing() {
  const { playback: p, frame, stop } = useApp();
  const path = p.path ?? "";
  return (
    <Stage path={path} at={frame.path === path ? frame.at : 0} title={p.title ?? ""} sub={fileName(path)}>
      <Step playback={p} />
      <Row><Button id="b-stop" onClick={stop}>Annuler</Button></Row>
    </Stage>
  );
}

function Step({ playback: p }: { playback: Playback }) {
  if (p.phase === "analyzing") return <Verdict>Analyse du fichier…</Verdict>;
  if (p.phase === "converting") {
    const percent = Math.round((p.progress ?? 0) * 100);
    return (
      <>
        <Verdict>Préparation de la copie</Verdict>
        <div className="w-full">
          <Progress percent={percent} className="mb-1.75 h-2.25 rounded-[5px]" />
          <span className="text-[13.5px] text-soft">{percent < 99 ? `${percent} %, la lecture démarre ensuite toute seule` : "Encore quelques secondes, le fichier est finalisé…"}</span>
        </div>
      </>
    );
  }
  return (
    <>
      <Verdict>Ouverture sur {p.device?.name ?? "la TV"}…</Verdict>
      {(p.attempt ?? 1) > 1 && <p className="text-soft">La TV a refusé, essai {p.attempt} sur 3.</p>}
    </>
  );
}
