#!/usr/bin/env bash
# Double-click-friendly launcher: starts the app and opens it in the browser.
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH"
eval "$(python3 ../../../wissen/pfade.py | grep ^KENNUNG=)"
if launchctl print "gui/$UID/$KENNUNG.finanzen" >/dev/null 2>&1; then
    exec open http://127.0.0.1:8000/
fi
( sleep 2 && open http://localhost:8000 ) &
exec uv run uvicorn app.main:app --port 8000
