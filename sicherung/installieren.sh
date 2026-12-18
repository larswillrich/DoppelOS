#!/bin/zsh
# Richtet die nächtliche Sicherung ein (LaunchAgent <Kennung>.sicherung, täglich 3:15).
# Entfernen: launchctl bootout gui/$UID/<Kennung>.sicherung; rm ~/Library/LaunchAgents/<Kennung>.sicherung.plist
set -e
EINSTELLUNGEN=$(python3 "${0:A:h}/../wissen/pfade.py"); eval "$EINSTELLUNGEN"     # KENNUNG
SKRIPT="${0:A:h}/sicherung.sh"
PLIST=~/Library/LaunchAgents/$KENNUNG.sicherung.plist
chmod +x "$SKRIPT"
mkdir -p ~/Library/LaunchAgents ~/.local/share/wissen
cat > "$PLIST" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$KENNUNG.sicherung</string>
  <key>ProgramArguments</key><array><string>/bin/zsh</string><string>$SKRIPT</string></array>
  <key>StartCalendarInterval</key><dict><key>Hour</key><integer>3</integer><key>Minute</key><integer>15</integer></dict>
  <key>StandardOutPath</key><string>$HOME/.local/share/wissen/sicherung.log</string>
  <key>StandardErrorPath</key><string>$HOME/.local/share/wissen/sicherung.log</string>
  <key>LowPriorityIO</key><true/>
  <key>ProcessType</key><string>Background</string>
</dict></plist>
PL
launchctl bootout gui/$UID "$PLIST" 2>/dev/null || true
launchctl bootstrap gui/$UID "$PLIST"
echo "Nächtliche Sicherung eingerichtet (täglich 3:15)."
