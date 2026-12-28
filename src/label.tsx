import { findModuleExport, findVar } from "@decky/ui";
import { useEffect, useState } from "react";

// Steam only draws over a running game while something asks it to. This hook is
// internal to Steam, so it may disappear in an update: check before relying on it.
type CompositionHook = (state: number, name: string) => unknown;
const NOTIFICATION = 1; // drawn over the game, which keeps all input

const isCompositionHook = (candidate: unknown): candidate is CompositionHook => {
  if (typeof candidate !== "function") return false;
  const source = candidate.toString();
  return (
    source.includes("AddMinimumCompositionStateRequest") &&
    source.includes("RemoveMinimumCompositionStateRequest") &&
    !source.includes("m_mapCompositionStateRequests")
  );
};

const findHook = (): CompositionHook | undefined => {
  try {
    return findVar(isCompositionHook) ?? findModuleExport(isCompositionHook);
  } catch {
    return undefined;
  }
};
const useComposition = findHook();

const SHOW_MS = 1200;
let show: ((text: string) => void) | null = null;

function Pill({ text }: { text: string }) {
  useComposition!(NOTIFICATION, "DeckPalette");
  return (
    <div
      style={{
        position: "fixed",
        top: "24px",
        left: "50%",
        transform: "translateX(-50%)",
        zIndex: 7002,
        pointerEvents: "none",
        padding: "8px 18px",
        borderRadius: "18px",
        background: "rgba(14, 20, 27, 0.9)",
        color: "#fff",
        fontSize: "16px",
        fontWeight: 600,
        whiteSpace: "nowrap",
      }}
    >
      {text}
    </div>
  );
}

/** Always mounted, but draws nothing (and asks nothing of Steam) between labels. */
export function Label() {
  const [shown, setShown] = useState<{ text: string } | null>(null);
  useEffect(() => {
    show = (text) => setShown({ text });
    return () => {
      show = null;
    };
  }, []);
  useEffect(() => {
    if (!shown) return;
    const timer = window.setTimeout(() => setShown(null), SHOW_MS);
    return () => window.clearTimeout(timer);
  }, [shown]);
  return shown && <Pill text={shown.text} />;
}

/** False if it can't be drawn, so the caller can use a Steam notification. */
export function showLabel(text: string): boolean {
  if (!useComposition || !show) return false;
  show(text);
  return true;
}
