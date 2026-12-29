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
      <Row><Button id="b-stop" onClick={stop}>Cancel</Button></Row>
    </Stage>
  );
}

function Step({ playback: p }: { playback: Playback }) {
  if (p.phase === "analyzing") return <Verdict>Analyzing the file…</Verdict>;
  if (p.phase === "converting") {
    const percent = Math.round((p.progress ?? 0) * 100);
    return (
      <>
        <Verdict>Preparing the copy</Verdict>
        <div className="w-full">
          <Progress percent={percent} className="mb-1.75 h-2.25 rounded-[5px]" />
          <span className="text-[13.5px] text-soft">{percent < 99 ? `${percent}%, playback then starts on its own` : "A few more seconds, the file is being finalized…"}</span>
        </div>
      </>
    );
  }
  return (
    <>
      <Verdict>Opening on {p.device?.name ?? "the TV"}…</Verdict>
      {(p.attempt ?? 1) > 1 && <p className="text-soft">The TV refused, attempt {p.attempt} of 3.</p>}
    </>
  );
}
