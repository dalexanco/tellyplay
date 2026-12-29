import { useEffect, useState } from "react";
import type { LogEvent } from "../api";
import { size } from "../format";
import { ownsDaemon } from "../native";
import { isActive } from "../state";
import { useApp } from "../useTellyplay";
import { Button, Row, Segmented } from "./ui";

export function Activity() {
  return (
    <>
      <section className="grid grid-cols-2 gap-x-6.5 gap-y-3">
        <DaemonStatus />
        <CacheStatus />
      </section>
      <Journal />
    </>
  );
}

function DaemonStatus() {
  const { online, starting, status, playback, setup, start, reboot, selectTab } = useApp();
  const missing = Object.entries(status?.tools ?? {}).filter(([, ok]) => !ok).map(([name]) => name);
  const health = !online ? "Nothing can be played or analyzed."
    : missing.length ? `Not found: ${missing.join(", ")}.`
    : "It stops with the app. ffmpeg and ffprobe found.";
  return (
    <div className="grid content-start gap-1.5">
      <h2 className="mb-1 font-semibold">Daemon {online ? "running" : "stopped"}</h2>
      <p className="text-soft">{health}</p>
      <Row>
        {!online && <Button kind="small" disabled={starting} onClick={start}>Start</Button>}
        {setup.need && <Button kind="small" onClick={() => selectTab("main")}>Install…</Button>}
        {online && ownsDaemon() && <Button kind="small" disabled={starting || isActive(playback)} onClick={reboot}>Restart</Button>}
      </Row>
    </div>
  );
}

function CacheStatus() {
  const { online, statusAt, cache, playback, loadCache, clearCache } = useApp();
  useEffect(() => {
    if (online) void loadCache();
  }, [online, statusAt]);
  return (
    <div className="grid content-start gap-1.5">
      <h2 className="mb-1 font-semibold">Converted copies</h2>
      <p className="text-soft">
        {cache?.count ? `${cache.count} file${cache.count > 1 ? "s" : ""}, ${size(cache.bytes)}` : "No copy yet."}
      </p>
      <Row><Button kind="small" disabled={!cache?.count || isActive(playback)} onClick={clearCache}>Empty</Button></Row>
    </div>
  );
}

function Journal() {
  const { events, problemsOnly, showProblems } = useApp();
  const shown = events.filter((e) => !problemsOnly || e.level !== "info").reverse();
  return (
    <section>
      <Row className="justify-between">
        <Segmented
          value={problemsOnly ? "problems" : "all"}
          options={{ all: "All", problems: "Problems" }}
          onChange={(value) => showProblems(value === "problems")}
        />
        <CopyButton disabled={!shown.length} />
      </Row>
      <ol className="mt-2.5 select-text">
        {shown.map((e) => <JournalLine key={e.id} event={e} />)}
        {!shown.length && (
          <li className={LINE}>
            <span />
            <p className="font-medium text-soft">{problemsOnly ? "No problem." : "The log is empty."}</p>
          </li>
        )}
      </ol>
    </section>
  );
}

function CopyButton({ disabled }: { disabled: boolean }) {
  const { copyLog } = useApp();
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    if (!copied) return;
    const timer = setTimeout(() => setCopied(false), 1200);
    return () => clearTimeout(timer);
  }, [copied]);
  return (
    <Button kind="small" disabled={disabled} onClick={async () => setCopied(await copyLog())}>
      {copied ? "Copied" : "Copy log"}
    </Button>
  );
}

const LINE = "grid grid-cols-[118px_1fr] gap-3.5 border-t border-line py-2.25";
const LEVELS = { info: "", warn: "text-warn", error: "text-bad" };

function JournalLine({ event: e }: { event: LogEvent }) {
  const when = new Date(e.time * 1000).toLocaleString("en-GB", {
    day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit",
  });
  return (
    <li className={LINE}>
      <time className="text-[13.5px] text-soft tabular-nums">{when}</time>
      <div>
        <p className={`font-medium ${LEVELS[e.level]}`}>{e.message}</p>
        {e.detail && <code className="font-mono text-[13px] leading-normal wrap-anywhere text-soft">{e.detail}</code>}
      </div>
    </li>
  );
}
