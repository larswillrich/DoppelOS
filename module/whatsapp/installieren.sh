#!/bin/zsh
# Holt und baut die WhatsApp-Brücke (https://github.com/verygoodplugins/whatsapp-mcp, MIT) in fester Version nach ~/.local/share/whatsapp-mcp/app.
# Mehrfach aufrufbar; Kopplung und Nachrichten (whatsapp-bridge/store/) bleiben. Neue Version: VERSION und COMMIT ändern, vorher die Änderungen lesen.
set -e
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
VERSION=v0.8.0
COMMIT=aa8aba5294ab1336e614b41d32969a5450b1afd7
APP="${DOPPELOS_WHATSAPP:-$HOME/.local/share/whatsapp-mcp/app}"

command -v uv >/dev/null || brew install uv
command -v go >/dev/null || brew install go
mkdir -p "${APP:h}"; chmod 700 "${APP:h}"
[[ -d $APP/.git ]] || git clone -q --depth 1 --branch $VERSION https://github.com/verygoodplugins/whatsapp-mcp.git "$APP"
if [[ $(git -C "$APP" rev-parse HEAD) != $COMMIT ]]; then
    git -C "$APP" fetch -q --depth 1 origin $COMMIT
    git -C "$APP" checkout -q --detach $COMMIT
fi
(cd "$APP/whatsapp-bridge" && go mod verify && go build -o whatsapp-bridge.neu . && mv -f whatsapp-bridge.neu whatsapp-bridge)
(cd "$APP/whatsapp-mcp-server" && uv sync --frozen --no-dev)
echo "WhatsApp-Brücke $VERSION bereit. Koppeln: Leitstand → WhatsApp."
