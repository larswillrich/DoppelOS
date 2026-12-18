#!/bin/zsh
# Baut die Menüleisten-App nach ~/Applications und startet sie bei jeder Anmeldung (LaunchAgent). Name und Kennung: Einstellungen (app).
# Entfernen: launchctl bootout gui/$UID/<Kennung>.ablagemenue, dann die App und ~/Library/LaunchAgents/<Kennung>.ablagemenue.plist löschen
set -e
HIER="${0:A:h}"
EINSTELLUNGEN=$(python3 "$HIER/../wissen/pfade.py"); eval "$EINSTELLUNGEN"     # APP, KENNUNG
ID="$KENNUNG.ablagemenue"
ZIEL=~/Applications/$APP.app
PLIST=~/Library/LaunchAgents/$ID.plist

BAU=$(mktemp -d); trap 'rm -rf "$BAU"' EXIT
mkdir -p "$BAU/Contents/MacOS" ~/Applications ~/Library/LaunchAgents
swiftc -O -swift-version 5 "$HIER/DoppelOS.swift" -o "$BAU/Contents/MacOS/DoppelOS"
cat > "$BAU/Contents/Info.plist" <<XML
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleIdentifier</key><string>$ID</string>
  <key>CFBundleName</key><string>$APP</string>
  <key>CFBundleExecutable</key><string>DoppelOS</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>LSUIElement</key><true/>
  <key>AblageRepo</key><string>${HIER:h}</string>
</dict></plist>
XML
# Feste Signatur statt ad hoc, damit macOS erteilte Rechte über Neubauten hinweg behält.
"$HIER/signatur.sh"
codesign --force -s "Ablage Signatur" -i "$ID" "$BAU"

launchctl bootout "gui/$UID/$ID" 2>/dev/null || true
# Nur die eigene App ersetzen, auch wenn sie bisher anders hiess; eine fremde mit gleichem Namen bleibt.
kennung() { /usr/libexec/PlistBuddy -c "Print :CFBundleIdentifier" "$1/Contents/Info.plist" 2>/dev/null }
for a in ~/Applications/*.app(N); do [[ $(kennung "$a") == "$ID" ]] && rm -rf "$a"; done
[[ -e $ZIEL ]] && { echo "$ZIEL gehört zu einer anderen App. Wähle in den Einstellungen einen anderen Namen."; exit 1; }
cp -R "$BAU" "$ZIEL"

cat > "$PLIST" <<XML
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$ID</string>
  <key>ProgramArguments</key><array><string>$ZIEL/Contents/MacOS/DoppelOS</string></array>
  <key>RunAtLoad</key><true/>
</dict></plist>
XML
for i in {1..20}; do launchctl bootstrap gui/$UID "$PLIST" 2>/dev/null && break; [[ $i == 20 ]] && { echo "Start der App fehlgeschlagen"; exit 1; }; sleep 0.5; done
echo "$APP installiert und gestartet."
