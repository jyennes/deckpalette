import { addEventListener, callable, definePlugin, removeEventListener, routerHook, toaster } from "@decky/api";
import {
  ButtonItem,
  ConfirmModal,
  DialogButton,
  Focusable,
  PanelSection,
  PanelSectionRow,
  Router,
  showModal,
  SliderField,
  staticClasses,
  TextField,
  ToggleField,
} from "@decky/ui";
import { ReactNode, useEffect, useRef, useState } from "react";
import { Label, showLabel } from "./label";
import { Support } from "./support";
import { startUpdates, Updates, WaitingUpdate } from "./updates";

type Values = {
  saturation: number;
  vibrance: number;
  contrast: number;
  brightness: number;
  gamma: number;
  temperature: number;
  skin: number;
  shadows: number;
  reds: number;
  greens: number;
  blues: number;
  shadow_tint: number;
  highlight_tint: number;
};
type Preset = { name: string; values: Values; custom?: boolean };
type Effect = { id: string; name: string; hint: string };
type State = {
  enabled: boolean;
  comparing: boolean;
  game: { appid: string; name: string } | null;
  own: boolean;
  values: Values;
  ok: boolean;
  presets: Preset[];
  skipped: string[];
  testing: boolean;
  buttons_found: boolean;
  previewing: boolean;
  look: string;
  label: string;
  effects: Effect[];
  effect: string;
  strength: number;
  effect_ok: boolean;
  effect_note: string;
};

const getState = callable<[], State>("get_state");
const setValues = callable<[appid: string, values: Values], State>("set_values");
const setEnabled = callable<[enabled: boolean], State>("set_enabled");
const setComparing = callable<[on: boolean], State>("set_comparing");
const setEffect = callable<[effect: string], State>("set_effect");
const setStrength = callable<[effect: string, strength: number], State>("set_strength");
const setTesting = callable<[on: boolean], State>("set_testing");
const savePreset = callable<[name: string, values: Values], State>("save_preset");
const deletePreset = callable<[name: string], State>("delete_preset");
const setSkipped = callable<[name: string, skip: boolean], State>("set_skipped");
const setGame = callable<[appid: string, name: string], State>("set_game");
const setOwn = callable<[appid: string, on: boolean], State>("set_own");

const NEUTRAL: Values = {
  saturation: 100,
  vibrance: 0,
  contrast: 0,
  brightness: 0,
  gamma: 0,
  temperature: 0,
  skin: 0,
  shadows: 0,
  reds: 0,
  greens: 0,
  blues: 0,
  shadow_tint: 0,
  highlight_tint: 0,
};

type Slider = { key: keyof Values; label: string; hint: string; min: number; max: number };

const SLIDERS: Slider[] = [
  { key: "saturation", label: "Saturation", hint: "All colours equally", min: 0, max: 200 },
  { key: "vibrance", label: "Vibrance", hint: "Mostly muted colours", min: -100, max: 100 },
  { key: "contrast", label: "Contrast", hint: "Darker darks, brighter brights", min: -100, max: 100 },
  { key: "brightness", label: "Brightness", hint: "The picture, not the backlight", min: -100, max: 100 },
  { key: "gamma", label: "Gamma", hint: "Midtones: raise to see in dark games", min: -100, max: 100 },
  { key: "temperature", label: "Temperature", hint: "Cooler to warmer", min: -100, max: 100 },
];

const MORE_SLIDERS: Slider[] = [
  { key: "skin", label: "Skin protection", hint: "Keeps faces natural when colours are boosted", min: 0, max: 100 },
  { key: "shadows", label: "Shadow lift", hint: "Only the darkest areas", min: -100, max: 100 },
  { key: "reds", label: "Reds", hint: "Strength of reds, oranges and pinks", min: -100, max: 100 },
  { key: "greens", label: "Greens", hint: "Strength of greens and yellows", min: -100, max: 100 },
  { key: "blues", label: "Blues", hint: "Strength of blues, teals and purples", min: -100, max: 100 },
  { key: "shadow_tint", label: "Shadow tint", hint: "Teal to warm, dark areas only", min: -100, max: 100 },
  { key: "highlight_tint", label: "Highlight tint", hint: "Cool to warm, bright areas only", min: -100, max: 100 },
];

const same = (a: Values, b: Values) =>
  (Object.keys(NEUTRAL) as (keyof Values)[]).every((key) => a[key] === b[key]);

// Lets an open panel follow a game starting or closing, or a back button.
let onOutsideChange: ((state: State) => void) | null = null;

const MAX_NAME = 24;

function NameModal({ presets, onSave, closeModal }: {
  presets: Preset[];
  onSave: (name: string) => void;
  closeModal?: () => void;
}) {
  const find = (name: string) => presets.find((p) => p.name.toLowerCase() === name.trim().toLowerCase());
  const [name, setName] = useState(() => {
    let n = 1;
    while (find(`My Preset ${n}`)) n++;
    return `My Preset ${n}`;
  });
  const taken = find(name);
  const problem =
    name.trim().length > MAX_NAME
      ? `Use ${MAX_NAME} letters or fewer`
      : taken && !taken.custom
        ? "That name belongs to a built-in preset"
        : null;
  return (
    <ConfirmModal
      strTitle="Save preset"
      strOKButtonText={taken?.custom ? "Replace" : "Save"}
      bOKDisabled={!name.trim() || !!problem}
      onOK={() => onSave(name.trim())}
      closeModal={closeModal}
    >
      <TextField
        label="Name"
        value={name}
        description={problem ?? (taken ? `This replaces your ${taken.name}` : undefined)}
        onChange={(e) => setName(e.target.value)}
      />
    </ConfirmModal>
  );
}

// In front of "More looks" and "More effects"; the rest unfold.
const MAIN_LOOKS = 6;
const MAIN_EFFECTS = 5;

// What was unfolded, remembered while the menu is closed.
type Part = "looks" | "adjust" | "sliders" | "effects" | "choosing";
let unfolded: Record<Part, boolean> = {
  looks: false,
  adjust: false,
  sliders: false,
  effects: false,
  choosing: false,
};

function Grid({ columns, children }: { columns: number; children: ReactNode }) {
  return (
    <PanelSectionRow>
      <Focusable
        flow-children="grid"
        style={{
          display: "grid",
          gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))`,
          gap: "6px",
          padding: "4px 0",
        }}
      >
        {children}
      </Focusable>
    </PanelSectionRow>
  );
}

function Tile({ name, chosen, disabled, onClick }: {
  name: string;
  chosen: boolean;
  disabled: boolean;
  onClick: () => void;
}) {
  return (
    <DialogButton
      disabled={disabled}
      onClick={onClick}
      style={{
        minWidth: 0,
        height: "34px",
        padding: "0 3px",
        fontSize: "12px",
        lineHeight: "14px",
        boxShadow: chosen ? "inset 0 0 0 2px #1a9fff" : undefined,
      }}
    >
      {name}
    </DialogButton>
  );
}

/** Unfolds more. "detail" names what is chosen inside while it is folded. */
function Fold({ name, detail, open, onClick }: {
  name: string;
  detail?: string;
  open: boolean;
  onClick: () => void;
}) {
  const inside = !open && detail;
  return (
    <DialogButton
      onClick={onClick}
      style={{
        minWidth: 0,
        height: "30px",
        padding: "0 6px",
        fontSize: "12px",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        gap: "6px",
        boxShadow: inside ? "inset 0 0 0 2px #1a9fff" : undefined,
      }}
    >
      <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
        {inside ? detail : name}
      </span>
      <svg width="9" height="6" viewBox="0 0 9 6" fill="none" stroke="currentColor" strokeWidth="1.5">
        <path d={open ? "M1 5l3.5-3.5L8 5" : "M1 1l3.5 3.5L8 1"} />
      </svg>
    </DialogButton>
  );
}

const Note = ({ warn, children }: { warn?: boolean; children: ReactNode }) => (
  <PanelSectionRow>
    <div style={{ fontSize: "12px", padding: "2px 0", color: warn ? "#ff9d5c" : "#8b929a" }}>{children}</div>
  </PanelSectionRow>
);

function Content() {
  const [state, setState] = useState<State | null>(null);
  const [failed, setFailed] = useState(false);
  // Your own preset that the sliders were on before they were moved.
  const startedFrom = useRef<string | null>(null);
  const [open, setOpen] = useState(unfolded);
  const strengthTimer = useRef(0);
  const pending = useRef<{ timer: number; send: () => Promise<unknown> } | null>(null);

  const run = async (call: Promise<State>) => {
    try {
      const next = await call;
      setFailed(false);
      setState(next);
    } catch {
      setFailed(true);
    }
  };

  // Send a slider move that is still waiting, so later calls stay in order.
  const flush = async () => {
    const waiting = pending.current;
    if (!waiting) return;
    window.clearTimeout(waiting.timer);
    pending.current = null;
    await waiting.send();
  };

  useEffect(() => {
    void run(getState());
    onOutsideChange = (next) => {
      startedFrom.current = null;
      void flush().then(() => setState(next));
    };
    return () => {
      onOutsideChange = null;
      // Never leave "Show original" on after the panel is closed.
      void flush().then(() => setComparing(false)).catch(() => {});
    };
  }, []);

  if (!state) {
    return (
      <PanelSection>
        <PanelSectionRow>{failed ? "DeckPalette's backend isn't responding." : "Loading…"}</PanelSectionRow>
      </PanelSection>
    );
  }

  const { game, own, values } = state;
  const current = state.presets.find((p) => same(p.values, values));
  const tweaked = !current && !state.comparing;
  // Gone if it was deleted meanwhile.
  const origin = state.presets.find((p) => p.custom && p.name === startedFrom.current);
  const profile = own && game ? game.appid : "";

  const change = (next: Values) => {
    if (current) startedFrom.current = current.custom ? current.name : null;
    setState({ ...state, values: next, previewing: false });
    if (pending.current) window.clearTimeout(pending.current.timer);
    const send = () =>
      setValues(profile, next).then(
        // Only the status: the sliders may have moved on since this was sent.
        ({ ok }) => {
          setFailed(false);
          setState((now) => now && { ...now, ok });
        },
        () => setFailed(true),
      );
    pending.current = { send, timer: window.setTimeout(() => void flush(), 120) };
  };

  const slider = ({ key, label, hint, min, max }: Slider) => (
    <PanelSectionRow key={key}>
      <SliderField
        label={label}
        description={hint}
        value={values[key]}
        min={min}
        max={max}
        step={5}
        showValue
        disabled={state.comparing}
        onChange={(value) => change({ ...values, [key]: value })}
      />
    </PanelSectionRow>
  );

  const after = (call: () => Promise<State>) => void flush().then(() => run(call()));

  const effect = state.effects.find((e) => e.id === state.effect);

  // Each strength is a new file for gamescope to compile, so wait for a pause.
  const changeStrength = (id: string, strength: number) => {
    setState({ ...state, strength });
    window.clearTimeout(strengthTimer.current);
    strengthTimer.current = window.setTimeout(() => {
      setStrength(id, strength).then(
        ({ effect_ok }) => setState((now) => now && { ...now, effect_ok }),
        () => setFailed(true),
      );
    }, 350);
  };

  const save = (name: string) => after(() => savePreset(name, values));

  const fold = (part: Part) => {
    unfolded = { ...open, [part]: !open[part] };
    setOpen(unfolded);
  };

  const looks = (list: Preset[]) =>
    list.map((preset) => (
      <Tile
        key={preset.name}
        name={preset.name}
        chosen={same(values, preset.values)}
        disabled={state.comparing}
        onClick={() => change({ ...preset.values })}
      />
    ));
  const tiles = (list: { id: string; name: string }[]) =>
    list.map(({ id, name }) => (
      <Tile
        key={id}
        name={name}
        chosen={state.effect === id}
        disabled={state.comparing}
        onClick={() => after(() => setEffect(id))}
      />
    ));
  const hiddenLook = state.presets.slice(MAIN_LOOKS).find((p) => same(p.values, values));
  const hiddenEffect = state.effects.slice(MAIN_EFFECTS).find((e) => e.id === state.effect);

  return (
    <>
      <WaitingUpdate />
      <PanelSection>
        <PanelSectionRow>
          <ToggleField
            label="Enabled"
            checked={state.enabled}
            onChange={(on) => after(() => setEnabled(on))}
          />
        </PanelSectionRow>
        {state.enabled && (
          <PanelSectionRow>
            <ToggleField
              label="Show original"
              description="Quick before and after"
              checked={state.comparing}
              onChange={(on) => after(() => setComparing(on))}
            />
          </PanelSectionRow>
        )}
        {(failed || !state.ok) && <Note warn>Couldn't apply the colours. Retrying in the background.</Note>}
      </PanelSection>

      {state.enabled && (
        <>
          <PanelSection title={own && game ? `Colours: ${game.name}` : "Colours"}>
            {state.previewing && (
              <PanelSectionRow>
                <ButtonItem layout="below" disabled={state.comparing} onClick={() => change({ ...values })}>
                  {`Keep ${state.look} for ${own && game ? game.name : "all games"}`}
                </ButtonItem>
              </PanelSectionRow>
            )}
            <Grid columns={3}>{looks(state.presets.slice(0, MAIN_LOOKS))}</Grid>
            <Grid columns={2}>
              <Fold name="More looks" detail={hiddenLook?.name} open={open.looks} onClick={() => fold("looks")} />
              <Fold
                name="Adjust"
                detail={tweaked ? "Adjusted" : undefined}
                open={open.adjust}
                onClick={() => fold("adjust")}
              />
            </Grid>
            {open.looks && <Grid columns={3}>{looks(state.presets.slice(MAIN_LOOKS))}</Grid>}
            {open.looks && current?.custom && (
              <PanelSectionRow>
                <ButtonItem
                  layout="below"
                  onClick={() =>
                    showModal(
                      <ConfirmModal
                        strTitle={`Delete ${current.name}?`}
                        strDescription="The colours on screen stay as they are."
                        strOKButtonText="Delete"
                        bDestructiveWarning
                        onOK={() => after(() => deletePreset(current.name))}
                      />,
                    )
                  }
                >
                  Delete {current.name}
                </ButtonItem>
              </PanelSectionRow>
            )}
            {open.adjust && (
              <>
                {SLIDERS.map(slider)}
                <Grid columns={1}>
                  <Fold name="More sliders" open={open.sliders} onClick={() => fold("sliders")} />
                </Grid>
                {open.sliders && MORE_SLIDERS.map(slider)}
                {tweaked && origin && (
                  <PanelSectionRow>
                    <ButtonItem layout="below" onClick={() => save(origin.name)}>
                      Update {origin.name}
                    </ButtonItem>
                  </PanelSectionRow>
                )}
                {tweaked && (
                  <PanelSectionRow>
                    <ButtonItem
                      layout="below"
                      onClick={() => showModal(<NameModal presets={state.presets} onSave={save} />)}
                    >
                      {origin ? "Save as new preset" : "Save as preset"}
                    </ButtonItem>
                  </PanelSectionRow>
                )}
                <PanelSectionRow>
                  <ButtonItem
                    layout="below"
                    disabled={state.comparing || same(values, NEUTRAL)}
                    onClick={() => change({ ...NEUTRAL })}
                  >
                    Reset sliders
                  </ButtonItem>
                </PanelSectionRow>
              </>
            )}
          </PanelSection>

          <PanelSection title="Effects">
            {state.effect_note && <Note warn>{state.effect_note}</Note>}
            <Grid columns={3}>{tiles([{ id: "", name: "Off" }, ...state.effects.slice(0, MAIN_EFFECTS)])}</Grid>
            <Grid columns={1}>
              <Fold
                name="More effects"
                detail={hiddenEffect?.name}
                open={open.effects}
                onClick={() => fold("effects")}
              />
            </Grid>
            {open.effects && <Grid columns={2}>{tiles(state.effects.slice(MAIN_EFFECTS))}</Grid>}
            {effect && (
              <PanelSectionRow>
                <SliderField
                  label="Strength"
                  description={effect.hint}
                  value={state.strength}
                  min={10}
                  max={100}
                  step={10}
                  showValue
                  disabled={state.comparing}
                  onChange={(value) => changeStrength(effect.id, value)}
                />
              </PanelSectionRow>
            )}
            {!state.effect_ok && <Note warn>Couldn't change the effect.</Note>}
            {effect && (
              <Note>
                {game
                  ? "Experimental: save your game first, and avoid screenshots while this is on."
                  : "Shows once a game is running."}
              </Note>
            )}
          </PanelSection>

          <PanelSection title="Options">
            <PanelSectionRow>
              <ToggleField
                label="Separate colours for this game"
                description={game ? game.name : "Start a game to use this"}
                checked={own}
                disabled={!game}
                onChange={(on) => game && after(() => setOwn(game.appid, on))}
              />
            </PanelSectionRow>
            <PanelSectionRow>
              <ToggleField
                label="Switch with back buttons"
                description="L4/R4 looks, L5/R5 effects. Off after a restart."
                checked={state.testing}
                onChange={(on) => after(() => setTesting(on))}
              />
            </PanelSectionRow>
            {state.testing && !state.buttons_found && (
              <Note warn>Can't read the Deck's back buttons. Still trying.</Note>
            )}
            {state.testing && (
              <Grid columns={1}>
                <Fold name="Choose looks for L4/R4" open={open.choosing} onClick={() => fold("choosing")} />
              </Grid>
            )}
            {state.testing &&
              open.choosing &&
              state.presets.map(({ name }) => (
                <PanelSectionRow key={name}>
                  <ToggleField
                    label={name}
                    checked={!state.skipped.includes(name)}
                    onChange={(on) => after(() => setSkipped(name, !on))}
                  />
                </PanelSectionRow>
              ))}
          </PanelSection>
        </>
      )}
      <Updates />
      <Support />
    </>
  );
}

const Icon = () => (
  <svg width="1em" height="1em" viewBox="0 0 24 24" fill="currentColor">
    <path
      fillRule="evenodd"
      d="M12 2a10 10 0 1 0 0 20 2 2 0 0 0 1.5-3.3 1.8 1.8 0 0 1 1.4-2.9H17a5 5 0 0 0 5-5C22 5.900 17.500 2 12 2ZM6.500 13a1.500 1.500 0 1 1 0-3 1.500 1.500 0 0 1 0 3Zm3-5a1.500 1.500 0 1 1 0-3 1.500 1.500 0 0 1 0 3Zm5 0a1.500 1.500 0 1 1 0-3 1.500 1.500 0 0 1 0 3Zm3 5a1.500 1.500 0 1 1 0-3 1.500 1.500 0 0 1 0 3Z"
    />
  </svg>
);

export default definePlugin(() => {
  let reported: string | null = null;
  let busy = false;

  const checkGame = async () => {
    if (busy) return;
    busy = true;
    try {
      const app = Router.MainRunningApp;
      const appid = app ? String(app.appid) : "";
      if (appid !== reported) {
        const state = await setGame(appid, app?.display_name ?? "");
        reported = appid;
        onOutsideChange?.(state);
      }
    } catch {
      // Backend still starting, or Steam is busy: the next tick tries again.
    } finally {
      busy = false;
    }
  };

  // Names the look on screen, since the panel is usually closed while testing.
  let toast: { dismiss: () => void } | null = null;
  const onLook = (state: State) => {
    onOutsideChange?.(state);
    if (showLabel(state.label)) return;
    toast?.dismiss();
    toast = toaster.toast({
      title: "DeckPalette",
      body: state.label,
      duration: 1500,
      playSound: false,
    });
  };
  const onEffectStopped = (state: State) => {
    onOutsideChange?.(state);
    toaster.toast({ title: "DeckPalette", body: state.effect_note });
  };
  addEventListener<[State]>("look_changed", onLook);
  addEventListener<[State]>("effect_stopped", onEffectStopped);
  routerHook.addGlobalComponent("DeckPaletteLabel", Label);

  const stopUpdates = startUpdates();
  void checkGame();
  const timer = window.setInterval(() => void checkGame(), 1000);

  return {
    name: "DeckPalette",
    titleView: <div className={staticClasses.Title}>DeckPalette</div>,
    content: <Content />,
    icon: <Icon />,
    onDismount() {
      window.clearInterval(timer);
      stopUpdates();
      removeEventListener("look_changed", onLook);
      removeEventListener("effect_stopped", onEffectStopped);
      routerHook.removeGlobalComponent("DeckPaletteLabel");
    },
  };
});
