import { useEffect, useRef, useState, type CSSProperties } from "react";
import { clock, fileName, length } from "../format";
import { useApp, usePosition } from "../useTellyplay";
import { Button, Row, Stage, Verdict } from "./ui";

export function Player() {
  const { playback: p, frame, skip, togglePause, open, stop } = useApp();
  const paused = p.phase === "paused";
  const path = p.path ?? "";
  return (
    <>
      <Stage path={path} at={frame.path === path ? frame.at : 0} title={p.title ?? ""} sub={fileName(path)}>
        <Verdict tone={paused ? "plain" : "good"}>{paused ? "En pause" : "En lecture"} sur {p.device?.name ?? "la TV"}</Verdict>
        <p className="text-soft">Reste <TimeLeft />. Tu peux fermer la fenêtre, mais pas quitter tellyplay.</p>
      </Stage>
      <SeekBar />
      <Row>
        <Button onClick={() => skip(-30)}>−30 s</Button>
        <Button id="b-toggle" kind="main" onClick={togglePause}>{paused ? "Reprendre" : "Pause"}</Button>
        <Button onClick={() => skip(30)}>+30 s</Button>
        <span className="flex-1" />
        <Button id="b-open" onClick={open}>Ouvrir…</Button>
        <Button id="b-stop" onClick={stop}>Arrêter</Button>
      </Row>
    </>
  );
}

function TimeLeft() {
  const { playback } = useApp();
  const at = usePosition();
  return length((playback.duration ?? at) - at);
}

function SeekBar() {
  const { playback, seek } = useApp();
  const position = usePosition();
  const [dragged, setDragged] = useState<number | null>(null); // target position, until the daemon answers
  const slider = useRef<HTMLInputElement>(null);
  const duration = playback.duration ?? 0;
  const at = dragged ?? position;

  // React's onChange follows every move; only the native "change" event tells that the slider was released.
  useEffect(() => {
    const input = slider.current!;
    let seeking = false;
    const onChange = async () => {
      const target = Number(input.value);
      seeking = true;
      await seek(target);
      seeking = false;
      setDragged((now) => (now === target ? null : now)); // unless it is already being dragged elsewhere
    };
    // Brought back to where it started, the slider does not emit "change": release the bar anyway.
    const onPointerUp = () => setTimeout(() => {
      if (!seeking) setDragged(null);
    });
    input.addEventListener("change", onChange);
    window.addEventListener("pointerup", onPointerUp);
    return () => {
      input.removeEventListener("change", onChange);
      window.removeEventListener("pointerup", onPointerUp);
    };
  }, []);

  return (
    <section className="grid grid-cols-[auto_1fr_auto] items-center gap-3 text-[14px] tabular-nums">
      <span>{clock(at)}</span>
      <input
        ref={slider}
        type="range"
        min={0}
        max={Math.floor(duration)}
        value={Math.floor(at)}
        onChange={(e) => setDragged(Number(e.target.value))}
        style={{ "--done": `${(at / (duration || 1)) * 100}%` } as CSSProperties}
        aria-label="Position dans la vidéo"
      />
      <span>{clock(duration)}</span>
    </section>
  );
}
