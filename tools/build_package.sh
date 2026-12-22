#!/bin/bash
# Builds the ready-to-run Windows package: Windows Python (from Python's own
# NuGet package) + the Windows builds of the libraries + Console Mode itself.
# Usage: tools/build_package.sh <python nupkg> <site-packages folder> <out dir>
set -e
NUPKG="$1"; SITE="$2"; OUT="$3"
SRC="$(cd "$(dirname "$0")/.." && pwd)"
VER=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$SRC/consolemode/__init__.py")
ROOT="$OUT/Console Mode $VER"
rm -rf "$ROOT"; mkdir -p "$ROOT/files/runtime" "$ROOT/files/app"
unzip -q -o "$NUPKG" 'tools/*' -d "$OUT/_py"
cp -r "$OUT/_py/tools/." "$ROOT/files/runtime/"; rm -rf "$OUT/_py"
R="$ROOT/files/runtime"
rm -rf "$R/Lib/test" "$R/Lib/idlelib" "$R/Lib/tkinter" "$R/Lib/turtledemo" "$R/Lib/ensurepip" "$R/include" "$R/libs" \
       "$R/DLLs/_tkinter.pyd" "$R/DLLs/tcl"* "$R/DLLs/tk"* "$R/tcl"
mkdir -p "$R/Lib/site-packages"
cp -r "$SITE/." "$R/Lib/site-packages/"
P="$R/Lib/site-packages/PySide6"
# Qt parts Console Mode never uses (QML, Quick, Designer, translations...)
rm -rf "$P/qml" "$P/translations" "$P/resources" "$P/metatypes" "$P/include" "$P/typesystems" "$P/glue" "$P/scripts" \
       "$P/doc" "$P/examples" "$P"/*.exe "$P"/Qt6Quick*.dll "$P"/Qt6Qml*.dll "$P"/Qt6Designer*.dll "$P"/Qt6Labs*.dll \
       "$P"/Qt6Help.dll "$P"/Qt6Sql.dll "$P"/Qt6Test.dll "$P"/Qt6UiTools.dll "$P"/Qt6ShaderTools.dll \
       "$P"/QtQuick*.pyd "$P"/QtQml*.pyd "$P"/QtDesigner.pyd "$P"/QtHelp.pyd "$P"/QtSql.pyd "$P"/QtTest.pyd \
       "$P"/QtUiTools.pyd "$P"/QtLabs*.pyd "$P"/*.pyi
for d in "$P/plugins"/*; do
  case "$(basename "$d")" in platforms|styles|imageformats|iconengines|generic|platforminputcontexts|tls|networkinformation) ;; *) rm -rf "$d";; esac
done
rm -rf "$R/Lib/site-packages/bin" "$R/Lib/site-packages/pygame/examples" "$R/Lib/site-packages/pygame/tests" "$R/Lib/site-packages/pygame/docs"
find "$R" -name "__pycache__" -prune -exec rm -rf {} +
A="$ROOT/files/app"
cp "$SRC/ConsoleMode.pyw" "$SRC/README.md" "$SRC/requirements.txt" "$A/"
cp -r "$SRC/consolemode" "$SRC/assets" "$A/"
mkdir -p "$A/tools"; cp "$SRC/tools/make_shortcuts.ps1" "$A/tools/"
find "$A" -name "__pycache__" -prune -exec rm -rf {} +
sed "s/VERSION/$VER/" "$SRC/tools/package/install.bat" | sed 's/$/\r/' > "$ROOT/Install Console Mode.bat"
sed 's/$/\r/' "$SRC/tools/package/uninstall.bat" > "$ROOT/Uninstall Console Mode.bat"
sed "s/VERSION/$VER/" "$SRC/tools/package/README.txt" | sed 's/$/\r/' > "$ROOT/README.txt"
(cd "$OUT" && rm -f "ConsoleMode-$VER-windows.zip" && zip -qr -9 "ConsoleMode-$VER-windows.zip" "Console Mode $VER")
echo "$OUT/ConsoleMode-$VER-windows.zip"
