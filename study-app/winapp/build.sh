#!/bin/zsh
# Build the Windows zip for a GitHub release:   winapp/build.sh   ->   dist/Study-Desk-<version>-windows.zip
# Inside: "Study Desk/Study Desk.cmd" (double-click to install or open) and "Study Desk/study-app" (the code).
# Run it after macapp/build.sh (that one empties dist/). Keep the file list in step with macapp/build.sh.
set -e
cd "${0:A:h}/.."                                   # study-app
VERSION=$(cat VERSION)
OUT="dist/win/Study Desk"
rm -rf dist/win "dist/Study-Desk-$VERSION-windows.zip" && mkdir -p "$OUT/study-app/winapp"
for f in server.py paths.py desktop.py centre.py html_docx.py repetition.py cloud.py sync.py compass.py onedrive.py outlook.py \
         extract_text.py setup_topics.py pyproject.toml uv.lock VERSION; do
  cp "$f" "$OUT/study-app/"
done
rsync -a --exclude ".DS_Store" static compass-extension "$OUT/study-app/"
cp winapp/setup.ps1 winapp/run.pyw "$OUT/study-app/winapp/"
# Windows' own line endings for the scripts it reads with cmd.exe and PowerShell
perl -pe 's/\r?\n/\r\n/' "winapp/Study Desk.cmd" > "$OUT/Study Desk.cmd"
perl -pi -e 's/\r?\n/\r\n/' "$OUT/study-app/winapp/setup.ps1"
{ printf '\xEF\xBB\xBF'; perl -pe 's/\r?\n/\r\n/' "winapp/How to install.txt"; } > "$OUT/How to install.txt"   # BOM: older Notepad reads UTF-8
# the icon for the Start menu shortcut: a .ico holding the app icon as PNG (Windows Vista and later read that)
T=$(mktemp -d)
swift macapp/make_icon.swift "$T/icon.png"
sips -z 256 256 "$T/icon.png" --out "$T/icon256.png" >/dev/null
python3 - "$T/icon256.png" "$OUT/study-app/winapp/icon.ico" <<'PY'
import struct, sys
png = open(sys.argv[1], "rb").read()
open(sys.argv[2], "wb").write(struct.pack("<HHH", 0, 1, 1) + struct.pack("<BBBBHHII", 0, 0, 0, 0, 1, 32, len(png), 22) + png)
PY
rm -rf "$T"
# nothing personal may be inside
if find "$OUT" \( -name '.env' -o -name 'topics.json' -o -name 'data' -o -name '*.pyc' -o -name '__pycache__' \) | grep -q .; then
  echo "Refusing: personal or generated files ended up in the Windows zip"; exit 1
fi
(cd dist/win && zip -qr -X "../Study-Desk-$VERSION-windows.zip" "Study Desk")
rm -rf dist/win
echo "Built dist/Study-Desk-$VERSION-windows.zip ($(du -h "dist/Study-Desk-$VERSION-windows.zip" | cut -f1))"
