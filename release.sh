#!/bin/zsh
# Publish a new version of Study Desk for everyone:   ./release.sh 1.1.0 "what changed"
# Builds the Mac zip and the Windows zip, commits and pushes this repository and creates a GitHub release with both.
# Installed copies find it in the bell within a day (Settings → Check for updates) and take the zip for their system.
# The download page (docs/index.html, https://akylbek10.github.io/studydesk) always offers the newest one.
# The repository is STUDY_REPO (default akylbek10/studydesk, the same name server.py checks for updates).
set -e
VERSION=${1:?usage: ./release.sh <version, e.g. 1.1.0> "what changed"}
NOTES=${2:-"Study Desk $VERSION"}
REPO=${STUDY_REPO:-akylbek10/studydesk}
cd "${0:A:h}"
[[ -z "$(git status --porcelain)" ]] || { echo "Commit or put aside your changes first."; exit 1; }
echo "$VERSION" > study-app/VERSION
python3 - "$VERSION" <<'PY'                    # the Chrome helper carries the same version, so it reloads itself
import json, sys
p = "study-app/compass-extension/manifest.json"; m = json.load(open(p)); m["version"] = sys.argv[1]
open(p, "w").write(json.dumps(m, indent=2) + "\n")
PY
study-app/macapp/build.sh
study-app/winapp/build.sh
MAC="study-app/dist/Study-Desk-$VERSION.zip"
WIN="study-app/dist/Study-Desk-$VERSION-windows.zip"
[[ -f "$MAC" && -f "$WIN" ]] || { echo "A build failed: no $MAC or $WIN."; exit 1; }
# nothing personal may leave this computer
bad=$(git grep -l -E "@gmail\.com|SUPABASE_SERVICE_KEY=|^(GEMINI|AI)_API_KEY=\S|AIza[0-9A-Za-z_-]{30}" -- . ':!release.sh' || true)   # .env lines, real keys
[[ -z "$bad" ]] || { echo "Stopped: something personal in:\n$bad"; exit 1; }
git add -A
git diff --cached --quiet || git commit -m "Study Desk $VERSION: $NOTES" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
git push
# the same zips under names that never change: the download page links to …/releases/latest/download/<name>
cp "$MAC" study-app/dist/Study-Desk-Mac.zip
cp "$WIN" study-app/dist/Study-Desk-Windows.zip
gh release create "v$VERSION" "$MAC" "$WIN" study-app/dist/Study-Desk-Mac.zip study-app/dist/Study-Desk-Windows.zip \
  --repo "$REPO" --title "Study Desk $VERSION" --notes "$NOTES"
echo "Released $VERSION."
