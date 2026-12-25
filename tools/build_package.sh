#!/bin/bash
# Builds the ready-to-run Windows package: Windows Python (from Python's own
# NuGet package) + the Windows builds of the libraries + PCStation itself.
# Usage: tools/build_package.sh <python nupkg> <site-packages folder> <out dir>
#    or: tools/build_package.sh <runtime folder from an earlier package> - <out dir>
# The site-packages folder comes from:
#   pip install --target site --platform win_amd64 --python-version 3.12 \
#       --only-binary=:all: -r requirements.txt
set -e
PY="$1"; SITE="$2"; OUT="$3"
SRC="$(cd "$(dirname "$0")/.." && pwd)"
VER=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$SRC/pcstation/__init__.py")
ROOT="$OUT/PCStation $VER"
rm -rf "$ROOT"; mkdir -p "$ROOT/files/runtime" "$ROOT/files/app"
if [ -d "$PY" ]; then
  cp -r "$PY/." "$ROOT/files/runtime/"
else
  unzip -q -o "$PY" 'tools/*' -d "$OUT/_py"
  cp -r "$OUT/_py/tools/." "$ROOT/files/runtime/"; rm -rf "$OUT/_py"
fi
R="$ROOT/files/runtime"
rm -rf "$R/Lib/test" "$R/Lib/idlelib" "$R/Lib/tkinter" "$R/Lib/turtledemo" "$R/Lib/ensurepip" "$R/Lib/lib2to3" "$R/include" "$R/libs" \
       "$R/DLLs/_tkinter.pyd" "$R/DLLs/tcl"* "$R/DLLs/tk"* "$R/tcl"
mkdir -p "$R/Lib/site-packages"
[ "$SITE" = "-" ] || cp -r "$SITE/." "$R/Lib/site-packages/"
# pip is not needed to run the app. PCStation only uses pygame to read the
# controller, so its font, music, camera and picture parts stay out too.
rm -rf "$R/Lib/site-packages/pip" "$R/Lib/site-packages"/pip-*.dist-info
G="$R/Lib/site-packages/pygame"
rm -f "$G/freesansbold.ttf" "$G"/font.*.pyd "$G"/_freetype.*.pyd "$G"/mixer.*.pyd "$G"/mixer_music.*.pyd "$G"/imageext.*.pyd \
      "$G"/_camera.*.pyd "$G"/pypm.*.pyd "$G"/_sdl2/mixer.*.pyd "$G"/SDL2_*.dll "$G"/freetype.dll "$G"/lib*.dll "$G"/portmidi.dll
P="$R/Lib/site-packages/PySide6"
# Qt parts PCStation never uses (QML, Quick, Designer, translations...)
rm -rf "$P/qml" "$P/translations" "$P/resources" "$P/metatypes" "$P/include" "$P/typesystems" "$P/glue" "$P/scripts" \
       "$P/doc" "$P/examples" "$P"/*.exe "$P"/Qt6Quick*.dll "$P"/Qt6Qml*.dll "$P"/Qt6Designer*.dll "$P"/Qt6Labs*.dll \
       "$P"/Qt6Help.dll "$P"/Qt6Sql.dll "$P"/Qt6Test.dll "$P"/Qt6UiTools.dll "$P"/Qt6ShaderTools.dll \
       "$P"/QtQuick*.pyd "$P"/QtQml*.pyd "$P"/QtDesigner.pyd "$P"/QtHelp.pyd "$P"/QtSql.pyd "$P"/QtTest.pyd \
       "$P"/QtUiTools.pyd "$P"/QtLabs*.pyd "$P"/*.pyi "$P"/Qt6Lottie*.dll "$P"/Qt6Pdf*.dll "$P"/Qt6VirtualKeyboard*.dll
# (Qt Lottie and Qt Virtual Keyboard are also GPL only, so they must stay out.)
rm -f "$P/plugins/imageformats/qpdf.dll"
for d in "$P/plugins"/*; do
  case "$(basename "$d")" in platforms|styles|imageformats|iconengines|generic|tls|networkinformation) ;; *) rm -rf "$d";; esac
done
rm -rf "$R/Lib/site-packages/bin" "$R/Lib/site-packages/pygame/examples" "$R/Lib/site-packages/pygame/tests" "$R/Lib/site-packages/pygame/docs"
find "$R" -name "__pycache__" -prune -exec rm -rf {} +
A="$ROOT/files/app"
cp "$SRC/PCStation.pyw" "$SRC/LICENSE" "$SRC/requirements.txt" "$A/"
cp -r "$SRC/pcstation" "$SRC/assets" "$A/"
mkdir -p "$A/tools"; cp "$SRC/tools/make_shortcuts.ps1" "$A/tools/"
find "$A" -name "__pycache__" -prune -exec rm -rf {} +
cp -r "$SRC/licenses" "$ROOT/files/licenses"; cp -r "$SRC/licenses" "$ROOT/licenses"; cp "$SRC/LICENSE" "$ROOT/LICENSE"; cp "$SRC/LICENSE" "$ROOT/files/LICENSE"
sed "s/VERSION/$VER/" "$SRC/tools/package/install.bat" | sed 's/$/\r/' > "$ROOT/Install PCStation.bat"
sed 's/$/\r/' "$SRC/tools/package/uninstall.bat" > "$ROOT/Uninstall PCStation.bat"
sed "s/VERSION/$VER/" "$SRC/tools/package/README.txt" | sed 's/$/\r/' > "$ROOT/README.txt"
(cd "$OUT" && rm -f "PCStation-$VER-windows.zip" && zip -qr -9 "PCStation-$VER-windows.zip" "PCStation $VER")
echo "$OUT/PCStation-$VER-windows.zip"
