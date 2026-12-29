import logo from "../../icon.svg";
import { useApp } from "../useTellyplay";
import { Dot, Segmented } from "./ui";

export function TopBar() {
  const { tab, selectTab, status, online, devicesOpen, toggleDevices } = useApp();
  const device = status?.device;
  return (
    <header className="flex items-center justify-between gap-3.5 border-b border-line bg-bar px-3.5 py-2.25">
      <div className="flex flex-none items-center gap-3.5">
        <div className="flex items-center gap-1 font-semibold">
          {/* The drawing has a margin inside its box, hence an image larger than it looks. */}
          <img src={logo} alt="" className="size-7.5" />
          <span>tellyplay</span>
        </div>
        <Segmented as="nav" value={tab} options={{ main: "Lecteur", log: "Activité" }} onChange={selectTab} />
      </div>
      <button
        id="device"
        type="button"
        aria-expanded={devicesOpen}
        disabled={!online}
        onClick={toggleDevices}
        className="flex min-h-8.5 items-center gap-2 rounded-[9px] border border-line bg-win px-2.75 text-[14px] font-medium not-disabled:hover:bg-tint disabled:opacity-45"
      >
        <Dot on={!!device} />
        <span className="truncate">{device ? device.name : "Choisir une TV"}</span>
        <svg width="10" height="7" viewBox="0 0 10 7" aria-hidden="true" className="flex-none fill-none stroke-current stroke-[1.8]">
          <path d="m1 1 4 4 4-4" />
        </svg>
      </button>
    </header>
  );
}
