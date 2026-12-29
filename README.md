<div align="center">

# DeckPalette

**Colour looks and screen effects for every game on your Steam Deck.**

[![Latest release](https://img.shields.io/github/v/release/jyennes/deckpalette?style=for-the-badge&logo=github&label=Download&color=2f81f7)](https://github.com/jyennes/deckpalette/releases/latest)
[![Steam Deck](https://img.shields.io/badge/Steam_Deck-Decky_plugin-1a9fff?style=for-the-badge&logo=steamdeck&logoColor=white)](https://decky.xyz)
[![Tip on Ko-fi](https://img.shields.io/badge/Tip_on-Ko--fi-ff6433?style=for-the-badge&logo=kofi&logoColor=white)](https://ko-fi.com/jyennes)

</div>

## ✨ Features

- 🎨 **15 looks:** Original, five levels of Vivid, Teal & Orange, Golden Hour, Neon, Lush, Gritty, Cinema, Noir, Night and Dark Game.
- 🎚️ **13 sliders:** saturation, vibrance, contrast, brightness, gamma, temperature, skin protection, shadow lift, separate reds, greens and blues, and tints for shadows and highlights.
- 💾 **Your own presets:** move a slider and save the result.
- 🎮 **Separate colours per game,** or one look for everything.
- 🪄 **Nine effects (experimental):** HD Look, Sharpen, Clarity, CRT, Curved CRT, Film Grain, Sharp + Grain, Bloom and LCD Grid, each with a strength slider.
- 🔘 **Back buttons (optional):** step through looks and effects without leaving the game.
- 👁️ **Show original** for a quick before and after.
- 🔄 **Offers updates** when there is a new version.
- ⚫ **OLED friendly:** pure black stays black in every look.

## 📥 Install

You need [Decky Loader](https://decky.xyz) on your Steam Deck.

1. Press the **•••** button, open **Decky**, then its settings, and turn on **Developer mode**.
2. In the **Developer** tab, find **Install Plugin from URL** and enter:
   ```
   github.com/jyennes/deckpalette/releases/latest/download/DeckPalette.zip
   ```
3. Choose **Install**. Decky warns about any plugin from outside its store, so confirm to continue.

DeckPalette then offers each new version by itself, never during a game. Your settings and presets are kept. To check by hand only, turn off **Offer updates**.

**Coming from 0.8.1 or older?** Install once more from the address above to get the updater.

**Prefer a file?** Download the ZIP from the [latest release](https://github.com/jyennes/deckpalette/releases/latest) and choose **Install Plugin from ZIP File** instead.

> [!NOTE]
> Turn off vibrantDeck and any other colour or ReShade plugin while you use DeckPalette.

## 🕹️ Guide

Press **•••**, open **Decky**, then **DeckPalette**. Pick a look, or open **Adjust** for the sliders.

With **Switch with back buttons** on, under Options:

| Button | What it does |
|:---:|---|
| **L4 / R4** | Previous or next look |
| **L5 / R5** | Previous or next effect |

Looks chosen this way are a preview until you press **Keep** in the menu. The game still receives these presses too. The option turns itself off when the Deck restarts.

## 🪄 About effects

> [!WARNING]
> Effects are experimental. Save your game first, and don't take screenshots while one is on.

They use the ReShade support built into gamescope, SteamOS's display program, which has open reports of crashes [with screenshots](https://github.com/ValveSoftware/gamescope/issues/2416) and [with Sharp scaling](https://github.com/ValveSoftware/gamescope/issues/1903). To be safe:

- They run only over games, one at a time, and are always off after a restart.
- If the screen restarts while one is chosen, it stays off until you pick it again.

They use some GPU power and may add a little input delay. HD Look, Clarity and Bloom do the most work. CRT and LCD lines look best when the game runs at the Deck's own resolution.

## ℹ️ Good to know

- Made and tested on a Steam Deck OLED. It has not been tried on the LCD model.
- Looks and sliders don't change HDR games.
- Steam's accessibility colour filters use the same slot, so use one or the other.
- Brightness changes the picture, not the backlight.

## 🔧 How it works

Looks and sliders are baked into one 3D colour table, which gamescope loads with `gamescopectl set_look`. Effects are small shader files, written to `~/.local/share/gamescope/reshade/Shaders` while in use and removed when off. It does not need root or change any system files.

To build it yourself, run `npm install`, then `npm run package`. The plugin is written to `out/DeckPalette.zip`.

## 🧩 My other plugins

- [Slim Home](https://github.com/jyennes/slim-home): a fast, console-style home screen for your Steam Deck, with eight looks.

## ☕ Support

DeckPalette is free. If you enjoy it, a tip helps keep it going. Found a problem? [Open an issue](https://github.com/jyennes/deckpalette/issues).

[![Tip on Ko-fi](https://img.shields.io/badge/Tip_on-Ko--fi-ff6433?style=for-the-badge&logo=kofi&logoColor=white)](https://ko-fi.com/jyennes)

## 🤖 Made with AI

Most of the code was written with Claude, Anthropic's AI.

## 🙏 Thanks

[vibrantDeck](https://github.com/adrigm/vibrantDeck) gave DeckPalette its starting idea. The code is its own.

## 📄 License

Copyright © 2026 jyennes. Open source under the [MIT license](LICENSE).
