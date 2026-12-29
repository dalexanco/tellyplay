import { useState, type ComponentProps, type ReactNode } from "react";
import { api } from "../api";

const FRAMED = "border border-line bg-win not-disabled:hover:bg-tint";
const KINDS = {
  normal: `${FRAMED} min-h-9.5 px-3.5 font-medium`,
  small: `${FRAMED} min-h-8 px-2.75 text-[14px] font-medium`,
  main: "min-h-11.5 border border-accent bg-accent px-5 text-[16px] font-semibold text-on-accent not-disabled:hover:brightness-112",
  link: "min-h-8 font-medium text-accent underline underline-offset-3",
  quiet: "min-h-9.5 border border-transparent px-2.5 font-medium text-soft not-disabled:hover:bg-tint",
  /** Clickable text: the <b> inside it is underlined on hover. */
  title: "text-left font-normal not-disabled:hover:[&_b]:underline [&_b]:block",
};

interface ButtonProps extends ComponentProps<"button"> { kind?: keyof typeof KINDS }

export function Button({ kind = "normal", className = "", ...props }: ButtonProps) {
  return <button type="button" className={`rounded-[9px] disabled:opacity-45 ${KINDS[kind]} ${className}`} {...props} />;
}

/** Exclusive choice between a few adjoining buttons. */
export function Segmented<T extends string>({ value, options, onChange, as: Tag = "div" }: {
  value: T;
  options: Record<T, string>;
  onChange: (value: T) => void;
  as?: "div" | "nav";
}) {
  return (
    <Tag className="flex rounded-lg bg-line p-0.5">
      {(Object.entries(options) as [T, string][]).map(([key, label]) => (
        <button
          key={key}
          type="button"
          aria-pressed={key === value}
          onClick={() => onChange(key)}
          className={`min-h-7.5 rounded-md px-3.25 text-[14px] hover:bg-tint ${key === value ? "bg-win font-semibold shadow-[0_1px_2px_#0003]" : "font-medium"}`}
        >
          {label}
        </button>
      ))}
    </Tag>
  );
}

export const Row = ({ className = "", ...props }: ComponentProps<"div">) => (
  <div className={`flex flex-wrap items-center gap-2.5 ${className}`} {...props} />
);

export const Dot = ({ on }: { on: boolean }) => (
  <i className={`size-2.25 flex-none rounded-full ${on ? "bg-good" : "bg-bad"}`} />
);

export const Alert = (props: { role?: string; children: ReactNode }) => (
  <section className="flex flex-wrap items-center justify-between gap-2.5 rounded-[10px] bg-bad-bg px-3.5 py-2.5 text-bad" {...props} />
);

const TONES = { plain: "", good: "text-good", warn: "text-warn", bad: "text-bad" };

export const Verdict = ({ tone = "plain", children }: { tone?: keyof typeof TONES; children: ReactNode }) => (
  <p className={`font-semibold ${TONES[tone]}`}>{children}</p>
);

export const Progress = ({ percent, className }: { percent: number; className: string }) => (
  <span className={`block overflow-hidden bg-line ${className}`}>
    <i className="block h-full bg-accent" style={{ width: `${percent}%` }} />
  </span>
);

/** Frame of the video; only the background remains if it cannot be extracted. */
export function Frame({ src, className = "rounded-md" }: { src?: string; className?: string }) {
  const [failed, setFailed] = useState<string>();
  return (
    <span className={`block aspect-video w-full overflow-hidden bg-[linear-gradient(160deg,#1d3a40,#0b1719)] ${className}`}>
      {src && src !== failed && (
        <img key={src} src={src} alt="" onError={() => setFailed(src)} className="block size-full object-contain" />
      )}
    </span>
  );
}

/** The video in a TV frame, with what there is to say about it next to it. */
export function Stage({ path, at, title, sub, children }: {
  path: string;
  at: number;
  title: string;
  sub: string;
  children: ReactNode;
}) {
  return (
    <section className="grid grid-cols-[1.15fr_1fr] items-center gap-6.5 max-sm:grid-cols-1">
      <div className="relative mb-2.25 rounded-[10px] bg-tv px-2.25 pt-2.25 pb-3.75 after:absolute after:inset-x-[32%] after:-bottom-2.25 after:h-2.25 after:rounded-b-lg after:bg-tv after:content-['']">
        <Frame src={api.frame(path, at)} className="rounded-[3px]" />
      </div>
      <div className="grid justify-items-start gap-3.25">
        <div>
          <h1 className="text-[27px] leading-[1.12] font-bold tracking-[-0.015em] text-balance wrap-anywhere">{title}</h1>
          <p className="mt-1.25 text-[13px] wrap-anywhere text-soft">{sub}</p>
        </div>
        {children}
      </div>
    </section>
  );
}
