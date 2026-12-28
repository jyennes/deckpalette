#!/usr/bin/env bash
# Decky expects one top-level folder in the ZIP. Its name must have no spaces.
set -euo pipefail
cd "$(dirname "$0")/.."
rm -rf out && mkdir -p out/DeckPalette/dist out/DeckPalette/shaders
cp main.py buttons.py effects.py color_engine.py plugin.json package.json README.md LICENSE out/DeckPalette/
cp shaders/*.fx shaders/*.fxh out/DeckPalette/shaders/
cp dist/index.js out/DeckPalette/dist/
(cd out && zip -qr DeckPalette.zip DeckPalette && rm -r DeckPalette)
echo "out/DeckPalette.zip"
