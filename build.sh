#!/bin/zsh
# Build both apps to share as files (no GitHub needed):   ./build.sh
#   study-app/dist/Study-Desk-<version>.zip          for Mac (Study Desk.app + How to install.txt)
#   study-app/dist/Study-Desk-<version>-windows.zip  for Windows (Study Desk folder + How to install.txt)
# Send either zip by any messenger, drive or USB stick. To publish online instead, use ./release.sh.
set -e
cd "${0:A:h}/study-app"
macapp/build.sh
winapp/build.sh
