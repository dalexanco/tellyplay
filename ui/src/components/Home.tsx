import { api, type Recent } from "../api";
import { clock, day, length } from "../format";
import { useApp } from "../useTellyplay";
import { Button, Frame, Progress, Row } from "./ui";

export function Home() {
  const { recents } = useApp();
  return (
    <>
      <DropZone />
      <section>
        <h2 className="mb-1 font-semibold">Continue watching</h2>
        {recents.length
          ? <ul>{recents.map((r) => <RecentItem key={r.path} recent={r} />)}</ul>
          : <p className="text-soft">Videos you have started will show up here.</p>}
      </section>
    </>
  );
}

function DropZone() {
  const { online, open } = useApp();
  return (
    <section className="flex flex-wrap items-center gap-x-5 gap-y-3.5 rounded-[14px] border-2 border-dashed border-accent bg-tint px-6 py-6.5">
      <svg viewBox="0 0 62 48" aria-hidden="true" className="w-15.5 flex-none fill-none stroke-accent stroke-3" strokeLinecap="round" strokeLinejoin="round">
        <rect x="2" y="2" width="58" height="37" rx="4" />
        <path d="M20 46h22M31 30V13m-8 7 8-8 8 8" />
      </svg>
      <div className="flex-[1_1_220px]">
        <b className="block text-[20px]">Drop a video here</b>
        <span className="text-soft">MP4 or MKV. The original is never modified.</span>
      </div>
      <Button id="b-open" kind="main" disabled={!online} onClick={open}>Open…</Button>
    </section>
  );
}

function RecentItem({ recent: r }: { recent: Recent }) {
  const { online, status, prepare, play, forget } = useApp();
  const left = `${length(r.duration - r.position)} left${r.watched ? `, watched ${day(r.watched)}` : ""}`;
  return (
    <li className="grid grid-cols-[112px_1fr_auto] items-center gap-4 border-t border-line py-2.75 max-sm:grid-cols-[84px_1fr]">
      <Frame src={r.exists ? api.frame(r.path, r.position) : undefined} />
      <Button kind="title" disabled={!r.exists} onClick={() => prepare(r.path)}>
        <b>{r.title}</b>
        <span className="text-soft">{r.exists ? left : "File not found"}</span>
        <Progress percent={Math.min(100, (r.position / r.duration) * 100 || 0)} className="mt-1.75 h-1.25 max-w-65 rounded-[3px]" />
      </Button>
      <Row className="max-sm:col-start-2">
        {r.exists && (
          <Button disabled={!online || !status?.device} onClick={() => play(r.path)}>Resume at {clock(r.position)}</Button>
        )}
        <Button kind="quiet" aria-label={`Remove ${r.title} from the list`} title="Remove from the list" onClick={() => forget(r.path)}>✕</Button>
      </Row>
    </li>
  );
}
