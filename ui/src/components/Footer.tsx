import { clock } from "../format";
import { isLive } from "../state";
import { useApp, usePosition } from "../useTellyplay";
import { Button, Dot } from "./ui";

export function Footer() {
  const { playback, online, tab, file, loading, events, selectTab } = useApp();
  const elsewhere = tab === "log" || file || loading;
  const last = events.at(-1);
  return (
    <footer>
      {isLive(playback) && online && elsewhere && <MiniPlayer />}
      <div className="flex items-center justify-between gap-3.5 border-t border-line bg-bar px-3.5 py-1.25 text-[13px] text-soft">
        <button
          type="button"
          onClick={() => selectTab("log")}
          className="flex min-h-6.5 flex-none items-center gap-1.75 rounded-[9px] not-disabled:hover:bg-tint"
        >
          <Dot on={!!online} />Daemon {online ? "actif" : "arrêté"}
        </button>
        <span className="truncate">{last && `${new Date(last.time * 1000).toLocaleTimeString("fr-FR")} ${last.message}`}</span>
      </div>
    </footer>
  );
}

/** The current playback, when the screen shows something else. */
function MiniPlayer() {
  const { playback: p, showPlayback, togglePause } = useApp();
  const at = usePosition();
  return (
    <div className="flex items-center justify-between gap-3 border-t border-line bg-tint px-3.5 py-2.25">
      <Button kind="title" onClick={showPlayback}>
        <b>{p.title}</b>
        <span className="text-soft">{clock(at)} sur {clock(p.duration ?? 0)}</span>
      </Button>
      <Button id="b-toggle" kind="small" onClick={togglePause}>{p.phase === "paused" ? "Reprendre" : "Pause"}</Button>
    </div>
  );
}
