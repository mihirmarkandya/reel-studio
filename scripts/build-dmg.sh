#!/bin/zsh
# Builds dist/Reel-Studio-<version>-AppleSilicon.dmg: a self-contained Reel Studio for Apple Silicon Macs.
# Needs (on the build Mac only): uv, Node/npm, the ffmpeg link in caption-studio/bin/ (scripts/setup-dev.sh), internet.
# Free: ad-hoc signed (no Apple Developer account), so people use "Open Anyway" once (see INSTALL.md).
set -euo pipefail
ROOT=${0:A:h:h}; cd $ROOT
VER=$(node -p "require('./app/package.json').version")
B=$ROOT/build; STAGE=$B/stage; rm -rf $B; mkdir -p $STAGE dist

echo "1/6 Python 3.12 (standalone) with the packages"
uv python install 3.12 >/dev/null
PYSRC=$(uv python find 3.12 --managed-python); PYHOME=${PYSRC:A:h:h}
cp -R $PYHOME $STAGE/python
rm -f $STAGE/python/lib/python3.12/EXTERNALLY-MANAGED
rm -rf $STAGE/python/lib/python3.12/{idlelib,tkinter,turtledemo,test} $STAGE/python/lib/tcl* $STAGE/python/lib/tk* $STAGE/python/lib/itcl* 2>/dev/null || true
uv pip install -q --python $STAGE/python/bin/python3 --system --break-system-packages anthropic -r caption-studio/requirements.txt
# torch (and what only torch needs) is used by a Whisper model converter we never call: drop it (saves ~700 MB)
SP=$STAGE/python/lib/python3.12/site-packages
rm -rf $SP/torch $SP/torch-* $SP/torchgen $SP/functorch $SP/sympy $SP/sympy-* $SP/mpmath $SP/mpmath-* $SP/networkx $SP/networkx-*
$STAGE/python/bin/python3 -c "import mlx_whisper, mlx.core, numpy, scipy, anthropic" || { echo "speech libraries need a package that was removed"; exit 1; }
find $STAGE/python -name __pycache__ -type d -prune -exec rm -rf {} +

echo "2/6 Engine, Caption Studio (unchanged files only), ffmpeg"
mkdir -p $STAGE/engine $STAGE/caption-studio/fonts/user $STAGE/bin
cp engine/*.py $STAGE/engine/
for f in index.html server.py transcribe.py cutout.py vision_cut.js kits.json README.md requirements.txt; do cp caption-studio/$f $STAGE/caption-studio/; done
rsync -a --exclude user --exclude .DS_Store caption-studio/fonts/ $STAGE/caption-studio/fonts/
touch $STAGE/caption-studio/fonts/user/.keep
cp -L caption-studio/bin/ffmpeg $STAGE/bin/ffmpeg
cp LICENSES.md $STAGE/LICENSES.md; cp -R labeller $STAGE/labeller

echo "3/6 Packaging the window (Electron)"
(cd app && npx --yes @electron/packager@18 . "Reel Studio" --platform=darwin --arch=arm64 --out=$B \
  --app-bundle-id=com.mmak.reelstudio --app-version=$VER --overwrite --prune=true --icon=icon \
  --extra-resource=$STAGE/python --extra-resource=$STAGE/engine --extra-resource=$STAGE/caption-studio \
  --extra-resource=$STAGE/bin --extra-resource=$STAGE/labeller --extra-resource=$STAGE/LICENSES.md >/dev/null)
APP="$B/Reel Studio-darwin-arm64/Reel Studio.app"

echo "4/6 Signing (ad-hoc, free)"
xattr -cr "$APP"
find "$APP/Contents/Resources" -type f \( -perm -u+x -o -name '*.so' -o -name '*.dylib' \) -print0 |
  while IFS= read -r -d '' f; do file -b "$f" | grep -q Mach-O && codesign -f -s - "$f" 2>/dev/null; done
codesign -f --deep -s - "$APP"
codesign --verify --deep --strict "$APP" && echo "   signature OK"

echo "5/6 Disk image"
DMGDIR=$B/dmg; mkdir -p $DMGDIR; cp -R "$APP" $DMGDIR/; ln -s /Applications $DMGDIR/Applications
cp INSTALL.md "$DMGDIR/How to install.md"
OUT=dist/Reel-Studio-$VER-AppleSilicon.dmg; rm -f $OUT
hdiutil create -quiet -volname "Reel Studio" -srcfolder $DMGDIR -ov -format UDZO $OUT

echo "6/6 Done: $OUT ($(du -h $OUT | cut -f1))"
