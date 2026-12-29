import { useEffect } from "react";
import { isActive } from "../state";
import { useApp } from "../useTellyplay";
import { Button } from "./ui";

export function DeviceMenu() {
  const { status, playback, scanning, scan, chooseDevice, closeDevices } = useApp();
  const active = isActive(playback);
  const devices = status?.devices ?? [];

  useEffect(() => {
    const onClick = (e: MouseEvent) => {
      if (!(e.target as Element).closest("#devices, #device")) closeDevices();
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      closeDevices();
      document.getElementById("device")?.focus();
    };
    // Capture phase: the menu closes before the clicked button acts, and that button may reopen it.
    document.addEventListener("click", onClick, true);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("click", onClick, true);
      document.removeEventListener("keydown", onKey);
    };
  }, []);

  return (
    <div id="devices" className="absolute top-13.5 right-3 z-5 w-[min(340px,calc(100%-24px))] rounded-xl border border-line bg-win p-2 shadow-[0_18px_40px_-10px_#0008]">
      {devices.map((d) => {
        const chosen = d.ip === status?.device?.ip;
        return (
          <button
            key={d.ip}
            type="button"
            aria-pressed={chosen}
            disabled={active}
            onClick={() => chooseDevice(d.ip)}
            className={`block min-h-9.5 w-full rounded-[9px] px-2.5 py-2.25 text-left font-medium not-disabled:hover:bg-tint disabled:opacity-45 ${chosen ? "bg-tint" : "bg-win"}`}
          >
            <b className="block">{d.name}</b>
            <small className="block text-[13px] font-normal text-soft">{[d.model, d.ip].filter(Boolean).join(", ")}</small>
          </button>
        );
      })}
      {!devices.length && <p className="p-2.5">Aucune TV connue pour le moment.</p>}
      <footer className="mt-1.5 grid justify-items-start gap-2 border-t border-line px-2.5 pt-2.5 pb-1 text-[13px] text-soft">
        <span>{active ? "Arrête la lecture pour changer de TV." : "La TV doit être allumée, sur le même réseau que ce Mac."}</span>
        <Button kind="small" disabled={scanning || active} onClick={scan}>{scanning ? "Recherche…" : "Chercher les TV"}</Button>
      </footer>
    </div>
  );
}
