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
        <Button kind="small" onClick={back}>{live ? "Back to playback" : "Back"}</Button>
        <Button id="b-open" kind="small" onClick={open}>Open…</Button>
      </Row>
      <Stage
        path={f.path}
        at={previewAt(f.position, f.duration)}
        title={f.title}
        sub={`${fileName(f.path)}, ${length(f.duration)}, ${size(f.size)}`}
      >
        <Advice file={f} />
        {f.audio.length > 1 && f.verdict !== "unsupported" && <AudioChoice file={f} />}
        {live && <p className="text-[13.5px] text-soft">Will replace what is playing.</p>}
        <Row><Choices file={f} /></Row>
      </Stage>
      <section>
        <Button kind="link" aria-expanded={details} onClick={toggleDetails}>{details ? "Hide details" : "File details"}</Button>
        {details && <Details file={f} />}
      </section>
    </>
  );
}

/** The file was sent as is, and a converted copy is still worth trying. */
function useRawRejected(f: Analysis): boolean {
  const { outcome, sentRaw } = useApp();
  return outcome?.phase === "rejected" && sentRaw && f.verdict === "convert";
}

/** What happened, or what is about to happen. */
function Advice({ file: f }: { file: Analysis }) {
  const { outcome, status } = useApp();
  const rawRejected = useRawRejected(f);

  if (f.verdict === "unsupported") {
    const found = f.checks.find((c) => c.blocking)?.found ?? "";
    return <Say tone="bad" title="This video cannot be played">It is {found}. tellyplay only handles 8-bit H.264 and does not re-encode the picture.</Say>;
  }
  if (outcome?.phase === "cut") {
    return <Say tone="bad" title={outcome.message ?? "Playback cut off"}>You can resume where you left off.</Say>;
  }
  if (outcome?.phase === "rejected") {
    return (
      <Say tone="bad" title="The TV could not play this file">
        {rawRejected ? "It was sent without conversion. A converted copy should work." : "The error details are in Activity."}
      </Say>
    );
  }
  if (outcome?.phase === "error") {
    return <Say tone="bad" title={outcome.message ?? "Playback failed"}>The details are in Activity.</Say>;
  }
  if (!status?.device) return <Say tone="bad" title="No TV chosen">Turn it on, then start the search.</Say>;
  if (f.verdict === "compatible") return <Verdict tone="good">Compatible, plays as is</Verdict>;
  if (f.ready) return <Verdict tone="good">Copy already prepared</Verdict>;
  const fixes = f.checks.filter((c) => c.fix).map((c) => `${c.name}: ${lower(c.fix)}`);
  return <Say tone="warn" title="A copy will be prepared">{fixes.map((t, i) => (i ? lower(t) : t)).join("; ")}. The picture is not re-encoded.</Say>;
}

const Say = ({ tone, title, children }: { tone: "bad" | "warn"; title: string; children: ReactNode }) => (
  <>
    <Verdict tone={tone}>{title}</Verdict>
    <p className="text-soft">{children}</p>
  </>
);

/** The buttons that go with the advice. */
function Choices({ file: f }: { file: Analysis }) {
  const { outcome, status, scanning, open, scan, play, selectTab } = useApp();
  const rawRejected = useRawRejected(f);
  if (f.verdict === "unsupported") return <Button id="b-open" onClick={open}>Open another file…</Button>;

  const started = f.position >= 1;
  const failed = outcome?.phase === "rejected" || outcome?.phase === "error";
  const label = rawRejected ? "Convert and play"
    : failed ? "Try again"
    : started ? `Resume at ${clock(f.position)}` : "Play on TV";
  return (
    <>
      {status?.device
        ? <Button kind="main" onClick={() => play(f.path)}>{label}</Button>
        : <Button kind="main" disabled={scanning} onClick={scan}>{scanning ? "Searching…" : "Find the TV"}</Button>}
      {!failed && started && <Button disabled={!status?.device} onClick={() => play(f.path, { at: 0 })}>From the start</Button>}
      {failed && !rawRejected && <Button onClick={() => selectTab("log")}>View activity</Button>}
    </>
  );
}

const SOUND: Record<number, string> = { 1: "mono", 2: "stereo", 6: "5.1", 8: "7.1" };

function AudioChoice({ file: f }: { file: Analysis }) {
  const { prepare } = useApp();
  return (
    <label className="grid w-full gap-1 text-[13.5px] text-soft">
      Language
      <select
        value={f.audio_index}
        onChange={(e) => prepare(f.path, Number(e.target.value))}
        className="min-h-9.5 w-full rounded-[9px] border border-line bg-win px-2.5 text-ink"
      >
        {f.audio.map((t, i) => (
          <option key={i} value={i}>
            {[
              language(t.language) || `Track ${i + 1}`,
              t.title,
              `${t.codec.toUpperCase()} ${SOUND[t.channels] ?? `${t.channels} channels`}`,
            ].filter(Boolean).join(", ")}
          </option>
        ))}
      </select>
    </label>
  );
}

/** Details per stream, and a way to skip the conversion. */
function Details({ file: f }: { file: Analysis }) {
  const { status, play } = useApp();
  return (
    <>
      <dl className="border-t border-line text-[14.5px]">
        {f.checks.map((c, i) => (
          <div key={i} className="grid grid-cols-[110px_1fr_1fr] gap-3 border-b border-line py-2">
            <dt className="text-soft">{c.name}</dt>
            <dd>{c.found}</dd>
            <dd className="font-semibold">{c.fix || "Unchanged"}</dd>
          </div>
        ))}
      </dl>
      {f.verdict === "convert" && !f.ready && status?.device && (
        <Button kind="link" onClick={() => play(f.path, { convert: false })}>Send without converting, as a try</Button>
      )}
    </>
  );
}
