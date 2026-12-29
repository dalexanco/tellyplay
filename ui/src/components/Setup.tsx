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
        <Title>All set</Title>
        <Verdict tone="good">tellyplay has found everything it needs.</Verdict>
        <Button id="b-setup" kind="main" onClick={close}>Continue</Button>
      </section>
    ) : <p className="text-soft" role="status">Starting…</p>;
  }
  return (
    <>
      <div>
        <Title>Something is missing to play your videos</Title>
        <p className="mt-1.25 text-soft">Nothing is installed without your consent. The next step shows up on its own once this is sorted.</p>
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
    { title: "Python 3.11 or later", purpose: "Runs tellyplay.", ok: !!online || !!diagnosis?.python, needs: ["python"] },
    { title: "The tellyplay daemon", purpose: "Plays the videos and talks to the TV, using the PyChromecast library.", ok: !!online, needs: ["venv", "repo", "custom"] },
    { title: "ffmpeg and ffprobe", purpose: "Analyze each video and prepare a copy the TV can play.", ok: tools, needs: ["ffmpeg"] },
  ];
  // Homebrew is not required in itself: only mention it when it is missing and needed to install the rest.
  if (need === "brew") steps.unshift({ title: "Homebrew", purpose: "Installs what is missing below.", ok: false, needs: ["brew"] });
  return steps.map(({ ok, ...step }) => ({ ...step, state: step.needs.includes(need) ? "now" : ok ? "ok" : "later" }));
}

const MARKS = {
  ok: { sign: "✓", label: "Found", className: "border-good text-good" },
  now: { sign: "!", label: "Missing", className: "border-warn text-warn" },
  later: { sign: "", label: "Missing, to be dealt with next", className: "border-line" },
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
  ffmpeg: "Homebrew will download and install them. This takes a few minutes.",
  python: "Homebrew will download and install it. This takes a few minutes.",
  venv: "It lives in the .venv folder of tellyplay, which is missing or incomplete. This command sets it up, downloading PyChromecast.",
};

function Fix() {
  const { need, install, diagnosis, run, cancel } = useApp().setup;
  if (need === "brew") return <BrewHelp />;
  if (need === "repo") {
    return <p>The tellyplay folder is no longer where it was: <Path>{__REPO__}</Path>. Put it back, or rebuild the app from its new folder with <Path>pnpm app</Path>.</p>;
  }
  // A path in the home folder is how releases are built: whoever runs one has no build of their own to redo.
  if (need === "custom" && __TELLYPLAY__.startsWith("~/")) {
    return (
      <p>
        The app runs <Path>{__TELLYPLAY__}</Path>, which is missing or does not work. Install tellyplay there by following
        the steps of the release this app comes from, on <Path>github.com/dalexanco/tellyplay/releases</Path>. The next step
        then shows up on its own.
      </p>
    );
  }
  if (need === "custom") {
    return <p>The app was built to run <Path>{__TELLYPLAY__}</Path>, which does not work. Fix that command, or rebuild the app without <Path>TELLYPLAY_BIN</Path>.</p>;
  }
  const running = install.state === "running";
  const failed = install.state === "failed";
  return (
    <>
      <p>{ADVICE[need]}</p>
      {need === "venv" && diagnosis?.rebuild && (
        <p className="font-semibold text-warn">The <Path>{`${__REPO__}/.venv`}</Path> folder will be recreated from scratch: its current content will be erased.</p>
      )}
      <Command text={install.command ?? ""} />
      {running && <Verdict><span role="status">Installing…</span></Verdict>}
      {failed && (
        <div role="alert">
          <Verdict tone="bad">The installation failed</Verdict>
          <p className="text-soft">{install.error}.</p>
        </div>
      )}
      <Row>
        {running
          ? <Button id="b-setup" onClick={cancel}>Cancel</Button>
          : <Button id="b-setup" kind="main" onClick={run}>{failed ? "Try again" : "Install"}</Button>}
        {!running && <span className="text-[13.5px] text-soft">or paste the command into Terminal</span>}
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
        Installing it requires your password, so it is done in Terminal, not here. Open the official site, copy the
        command it shows, paste it into Terminal and follow its instructions.
      </p>
      <Command text={BREW_SITE} />
      <Row><Button id="b-setup" kind="main" onClick={() => guard(openBrewSite)}>Open brew.sh</Button></Row>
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
        {copied ? "Copied" : "Copy"}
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
    <pre ref={box} tabIndex={0} aria-label="Command output" className="max-h-40 overflow-y-auto rounded-[9px] bg-bar px-3 py-2 font-mono text-[12.5px] leading-normal whitespace-pre-wrap wrap-anywhere text-soft select-text">
      {text}
    </pre>
  );
}
