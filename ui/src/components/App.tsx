import { useEffect, useState } from "react";
import { fileName } from "../format";
import { isBusy, isLive } from "../state";
import { Tellyplay, useApp, useTellyplay } from "../useTellyplay";
import { Activity } from "./Activity";
import { DeviceMenu } from "./DeviceMenu";
import { FileScreen } from "./FileScreen";
import { Footer } from "./Footer";
import { Home } from "./Home";
import { KeepFocus } from "./KeepFocus";
import { Player } from "./Player";
import { Preparing } from "./Preparing";
import { Setup } from "./Setup";
import { TopBar } from "./TopBar";
import { Alert, Button } from "./ui";

export function App() {
  const app = useTellyplay();
  const dropping = useDropping();
  return (
    <Tellyplay value={app}>
      <KeepFocus>
        <div className={`flex h-full flex-col ${dropping ? "shadow-[inset_0_0_0_4px_var(--color-accent)]" : ""}`}>
          <TopBar />
          {app.devicesOpen && app.online && <DeviceMenu />}
          <main className="flex flex-1 flex-col gap-5 overflow-y-auto p-5.5">
            <Content />
          </main>
          <Footer />
        </div>
      </KeepFocus>
    </Tellyplay>
  );
}

function Content() {
  const { online, starting, tab, notice, setup, start, dismiss } = useApp();
  if (starting && !online && !setup.visible) return <p className="text-soft" role="status">Démarrage…</p>;
  return (
    <>
      {tab === "main" && !online && !setup.visible && (
        <Alert>
          <div className="flex-[1_1_280px]">
            <b className="block">Le daemon s'est arrêté</b>
            <span>Sans lui, rien ne peut être lu.</span>
          </div>
          <Button id="b-start" onClick={start}>Relancer</Button>
        </Alert>
      )}
      {notice && (
        <Alert role="alert">
          <span>{notice}</span>
          <Button kind="small" onClick={dismiss}>Fermer</Button>
        </Alert>
      )}
      {tab === "log" ? <Activity /> : setup.visible ? <Setup /> : <Screen />}
    </>
  );
}

/** Une étape à la fois. */
function Screen() {
  const { online, playback, loading, file } = useApp();
  if (!online) return <Home />;
  if (isBusy(playback)) return <Preparing />;
  if (loading) return <p className="font-semibold" role="status">Analyse de {fileName(loading)}…</p>;
  if (file) return <FileScreen file={file} />;
  if (isLive(playback)) return <Player />;
  return <Home />;
}

/** Vrai pendant qu'un fichier survole la fenêtre. */
function useDropping(): boolean {
  const [dropping, setDropping] = useState(false);
  useEffect(() => {
    const listeners = new AbortController();
    const { signal } = listeners;
    // Sans cela, un fichier déposé remplacerait la page.
    for (const type of ["dragover", "drop"]) document.addEventListener(type, (e) => e.preventDefault(), { signal });
    document.addEventListener("dragover", () => setDropping(true), { signal });
    for (const type of ["dragleave", "drop", "filesDropped"]) window.addEventListener(type, () => setDropping(false), { signal });
    return () => listeners.abort();
  }, []);
  return dropping;
}
