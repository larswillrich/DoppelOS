#!/bin/zsh
# Legt einmalig eine feste, selbst ausgestellte Code-Signatur „Ablage Signatur“ im Anmelde-Schlüsselbund an.
# Hintergrund: Ad-hoc-signierte Apps bekommen bei jedem Neubau eine neue Identität, macOS vergisst dann
# erteilte Rechte (Downloads, Festplattenvollzugriff …) und fragt erneut. Mit fester Signatur bleiben sie erhalten.
# Entfernen: security delete-identity -c "Ablage Signatur"
set -e
NAME="Ablage Signatur"
security find-certificate -c "$NAME" >/dev/null 2>&1 && exit 0

TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
cat > "$TMP/cfg" <<EOF
[req]
distinguished_name=dn
x509_extensions=ext
prompt=no
[dn]
CN=$NAME
[ext]
basicConstraints=critical,CA:false
keyUsage=critical,digitalSignature
extendedKeyUsage=critical,codeSigning
EOF
/usr/bin/openssl req -x509 -newkey rsa:2048 -nodes -days 7300 -config "$TMP/cfg" \
    -keyout "$TMP/key.pem" -out "$TMP/cert.pem" 2>/dev/null
PW=$(/usr/bin/openssl rand -hex 16)
/usr/bin/openssl pkcs12 -export -inkey "$TMP/key.pem" -in "$TMP/cert.pem" -name "$NAME" \
    -passout "pass:$PW" -out "$TMP/id.p12"
security import "$TMP/id.p12" -k ~/Library/Keychains/login.keychain-db -P "$PW" -T /usr/bin/codesign >/dev/null
echo "Signatur „$NAME“ angelegt."
