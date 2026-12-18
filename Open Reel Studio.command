#!/bin/zsh
# Double-click to open Reel Studio (developer version; the .dmg comes in phase c)
cd "${0:A:h}/app" && exec npx electron .
