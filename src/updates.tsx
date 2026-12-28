import { ButtonItem, PanelSection, PanelSectionRow, Router, ToggleField } from "@decky/ui";
import { useState, useSyncExternalStore } from "react";
import { version as CURRENT } from "../package.json";
import { REPO, Update, updateFrom } from "./release";

const MINUTE = 60_000;
const CHECK_EVERY = 6 * 60 * MINUTE;
const OFFERED = "deckpalette:offered-update";
const MANUAL = "deckpalette:manual-updates";
const UPDATE = 2; // Decky's InstallType.UPDATE

type UpdateState = {
  status: "idle" | "checking" | "current" | "available" | "failed";
  update?: Update;
};

let state: UpdateState = { status: "idle" };
let lastCheck = 0;
const listeners = new Set<() => void>();
const set = (next: UpdateState) => {
  state = next;
  listeners.forEach((notify) => notify());
};
const useUpdate = () =>
  useSyncExternalStore(
    (notify) => {
      listeners.add(notify);
      return () => void listeners.delete(notify);
    },
    () => state,
  );

const automatic = () => localStorage.getItem(MANUAL) === null;

async function check() {
  if (state.status === "checking") return;
  lastCheck = Date.now();
  set({ ...state, status: "checking" });
  try {
    const response = await fetch(`https://api.github.com/repos/${REPO}/releases/latest`, {
      headers: { Accept: "application/vnd.github+json" },
    });
    if (!response.ok) throw new Error(`GitHub answered ${response.status}`);
    const update = updateFrom(await response.json(), CURRENT);
    set(update ? { status: "available", update } : { status: "current" });
  } catch (error) {
    console.warn("[DeckPalette] update check failed", error);
    set({ status: "failed", update: state.update });
  }
}

/** Opens Decky's own update prompt. Decky downloads the file, verifies the checksum and installs it. */
async function offer({ url, version, sha256 }: Update) {
  localStorage.setItem(OFFERED, version);
  try {
    await (window as any).DeckyBackend.call("utilities/install_plugin", url, "DeckPalette", version, sha256, UPDATE);
  } catch (error) {
    console.warn("[DeckPalette] could not show the update", error);
  }
}

/** Prompts by itself once per version, and never while a game is running. */
async function tick() {
  if (!automatic()) return;
  if (Date.now() - lastCheck > CHECK_EVERY) await check();
  const { update } = state;
  if (update && localStorage.getItem(OFFERED) !== update.version && !Router.MainRunningApp) await offer(update);
}

export function startUpdates(): () => void {
  const first = window.setTimeout(() => void tick(), 1.5 * MINUTE); // let Steam finish starting
  const timer = window.setInterval(() => void tick(), 10 * MINUTE);
  return () => {
    window.clearTimeout(first);
    window.clearInterval(timer);
  };
}

/** At the top of the menu, only if an update was waiting when it opened, so nothing moves under you. */
export function WaitingUpdate() {
  const { update } = useUpdate();
  const [waiting] = useState(!!update);
  if (!waiting || !update) return null;
  return (
    <PanelSection>
      <PanelSectionRow>
        <ButtonItem layout="below" onClick={() => void offer(update)}>
          Install update {update.version}
        </ButtonItem>
      </PanelSectionRow>
    </PanelSection>
  );
}

export function Updates() {
  const { status, update } = useUpdate();
  const [auto, setAuto] = useState(automatic);
  const note = {
    idle: "",
    checking: "Checking…",
    current: "You have the latest.",
    available: `Version ${update?.version} is available.`,
    failed: "Couldn't reach GitHub. Try again later.",
  }[status];
  const choose = (on: boolean) => {
    if (on) localStorage.removeItem(MANUAL);
    else localStorage.setItem(MANUAL, "1");
    setAuto(on);
  };
  return (
    <PanelSection title="Updates">
      <PanelSectionRow>
        <ToggleField
          label="Offer updates"
          description="Asks once per new version, never during a game"
          checked={auto}
          onChange={choose}
        />
      </PanelSectionRow>
      <PanelSectionRow>
        <ButtonItem
          layout="below"
          description={`Version ${CURRENT}. ${note}`}
          disabled={status === "checking"}
          onClick={() => void (update ? offer(update) : check())}
        >
          {update ? `Install ${update.version}` : "Check for updates"}
        </ButtonItem>
      </PanelSectionRow>
    </PanelSection>
  );
}
