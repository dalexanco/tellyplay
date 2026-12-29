import { useEffect, useRef, useState, type ReactNode } from "react";
import type { Install } from "../api";
import { BREW_SITE, openBrewSite } from "../native";
import type { Need } from "../useSetup";
import { useApp } from "../useTellyplay";
import { Button, Row, Verdict } from "./ui";

/** What is missing, what it is for, how to install it. The next step shows up by itself once this is settled. */
export function Setup() {
  const { online, setup } = useApp();
  const { need, close } = setup;
  if (!need) {
    return online ? (
      <section className="grid justify-items-start gap-3.25" role="status">
        <Title>Tout est prêt</Title>
        <Verdict tone="good">tellyplay a trouvé tout ce qu'il lui faut.</Verdict>
        <Button id="b-setup" kind="main" onClick={close}>Continuer</Button>
      </section>
    ) : <p className="text-soft" role="status">Démarrage…</p>;
  }
  return (
    <>
      <div>
        <Title>Il manque quelque chose pour lire tes vidéos</Title>
        <p className="mt-1.25 text-soft">Rien ne s'installe sans ton accord. La suite s'affiche toute seule dès que c'est réglé.</p>
      </div>
      <ol className="border-b border-line">
        {useSteps().map((step) => <StepLine key={step.title} step={step} />)}
      </ol>
    </>
  );
}

const Title = ({ children }: { children: ReactNode }) => (
  <h1 className="text-[27px] leading-[1.12] font-bold tracking-[-0.015em] text-balance">{children}</h1>
);

interface Step { title: string; purpose: string; state: "ok" | "now" | "later"; needs: Need[] }

function useSteps(): Step[] {
  const { online, setup: { need, missing, diagnosis } } = useApp();
  const tools = online ? !missing.length : !!diagnosis?.ffmpeg && !!diagnosis.ffprobe;
  const steps: (Omit<Step, "state"> & { ok: boolean })[] = [
    { title: "Python 3.11 ou plus récent", purpose: "Fait tourner tellyplay.", ok: !!online || !!diagnosis?.python, needs: ["python"] },
    { title: "Le daemon de tellyplay", purpose: "Lit les vidéos et parle à la TV, avec la bibliothèque PyChromecast.", ok: !!online, needs: ["venv", "repo", "custom"] },
    { title: "ffmpeg et ffprobe", purpose: "Analysent chaque vidéo et préparent une copie que la TV sait lire.", ok: tools, needs: ["ffmpeg"] },
  ];
  // Homebrew is not required in itself: only mention it when it is missing and needed to install the rest.
  if (need === "brew") steps.unshift({ title: "Homebrew", purpose: "Installe ce qui manque ci-dessous.", ok: false, needs: ["brew"] });
  return steps.map(({ ok, ...step }) => ({ ...step, state: step.needs.includes(need) ? "now" : ok ? "ok" : "later" }));
}

const MARKS = {
  ok: { sign: "✓", label: "Trouvé", className: "border-good text-good" },
  now: { sign: "!", label: "Manquant", className: "border-warn text-warn" },
  later: { sign: "", label: "Manquant, à voir ensuite", className: "border-line" },
};

function StepLine({ step }: { step: Step }) {
  const mark = MARKS[step.state];
  return (
    <li className="grid grid-cols-[24px_1fr] gap-3.5 border-t border-line py-3" aria-current={step.state === "now" ? "step" : undefined}>
      <span role="img" aria-label={mark.label} className={`grid size-6 place-items-center rounded-full border-2 text-[13px] font-bold ${mark.className}`}>{mark.sign}</span>
      <div className="grid gap-2.5">
        <div>
          <h2 className="font-semibold">{step.title}</h2>
          <p className="text-soft">{step.purpose}</p>
        </div>
        {step.state === "now" && <Fix />}
      </div>
    </li>
  );
}

const ADVICE: Partial<Record<Need, string>> = {
  ffmpeg: "Homebrew va les télécharger et les installer. Cela prend quelques minutes.",
  python: "Homebrew va le télécharger et l'installer. Cela prend quelques minutes.",
  venv: "Il se trouve dans le dossier .venv de tellyplay, absent ou incomplet. Cette commande le prépare, en téléchargeant PyChromecast.",
};

function Fix() {
  const { need, install, diagnosis, run, cancel } = useApp().setup;
  if (need === "brew") return <BrewHelp />;
  if (need === "repo") {
    return <p>Le dossier de tellyplay n'est plus à sa place : <Path>{__REPO__}</Path>. Remets-le là, ou reconstruis l'app depuis son nouveau dossier avec <Path>pnpm app</Path>.</p>;
  }
  if (need === "custom") {
    return <p>L'app a été construite pour lancer <Path>{__TELLYPLAY__}</Path>, qui ne fonctionne pas. Répare cette commande, ou reconstruis l'app sans <Path>TELLYPLAY_BIN</Path>.</p>;
  }
  const running = install.state === "running";
  const failed = install.state === "failed";
  return (
    <>
      <p>{ADVICE[need]}</p>
      {need === "venv" && diagnosis?.rebuild && (
        <p className="font-semibold text-warn">Le dossier <Path>{`${__REPO__}/.venv`}</Path> sera recréé de zéro : son contenu actuel sera effacé.</p>
      )}
      <Command text={install.command ?? ""} />
      {running && <Verdict><span role="status">Installation en cours…</span></Verdict>}
      {failed && (
        <div role="alert">
          <Verdict tone="bad">L'installation a échoué</Verdict>
          <p className="text-soft">{install.error}.</p>
        </div>
      )}
      <Row>
        {running
          ? <Button id="b-setup" onClick={cancel}>Annuler</Button>
          : <Button id="b-setup" kind="main" onClick={run}>{failed ? "Réessayer" : "Installer"}</Button>}
        {!running && <span className="text-[13.5px] text-soft">ou colle la commande dans Terminal</span>}
      </Row>
      <Output install={install} />
    </>
  );
}

function BrewHelp() {
  const { guard } = useApp();
  return (
    <>
      <p>
        Son installation demande ton mot de passe : elle se fait dans Terminal, pas ici. Ouvre le site officiel, copie la
        commande qu'il affiche, colle-la dans Terminal et suis ses instructions.
      </p>
      <Command text={BREW_SITE} />
      <Row><Button id="b-setup" kind="main" onClick={() => guard(openBrewSite)}>Ouvrir brew.sh</Button></Row>
    </>
  );
}

const Path = ({ children }: { children: ReactNode }) => (
  <code className="font-mono text-[13px] wrap-anywhere select-text">{children}</code>
);

function Command({ text }: { text: string }) {
  const { guard } = useApp();
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    if (!copied) return;
    const timer = setTimeout(() => setCopied(false), 1200);
    return () => clearTimeout(timer);
  }, [copied]);
  return (
    <div className="flex items-center justify-between gap-3 rounded-[9px] border border-line bg-bar py-1.5 pr-1.5 pl-3">
      <Path>{text}</Path>
      <Button kind="small" className="flex-none" onClick={async () => setCopied(await guard(() => navigator.clipboard.writeText(text)))}>
        {copied ? "Copié" : "Copier"}
      </Button>
    </div>
  );
}

/** What the command prints, always scrolled to the last line. */
function Output({ install }: { install: Install }) {
  const box = useRef<HTMLPreElement>(null);
  const text = install.lines.join("\n");
  useEffect(() => {
    if (box.current) box.current.scrollTop = box.current.scrollHeight;
  }, [text]);
  const shown = !!text && install.state !== "idle";
  useEffect(() => {
    if (shown) box.current?.scrollIntoView({ block: "nearest" }); // the window is small
  }, [shown, install.state]);
  if (!shown) return null;
  return (
    <pre ref={box} tabIndex={0} aria-label="Sortie de la commande" className="max-h-40 overflow-y-auto rounded-[9px] bg-bar px-3 py-2 font-mono text-[12.5px] leading-normal whitespace-pre-wrap wrap-anywhere text-soft select-text">
      {text}
    </pre>
  );
}
