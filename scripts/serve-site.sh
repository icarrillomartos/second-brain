#!/bin/sh
# Sirve la web de producto (site/) en el puerto 8765 para este Mac y la red local.
# Uso: sh scripts/serve-site.sh   (genera antes con: python3 scripts/build-site.py)
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
PORT=${PORT:-8765}
[ -f "$ROOT/site/index.html" ] || { echo "Falta site/index.html. Ejecuta: python3 scripts/build-site.py" >&2; exit 1; }
IP=$(ipconfig getifaddr en0 2>/dev/null || true)
[ -n "$IP" ] || IP=$(ipconfig getifaddr en1 2>/dev/null || true)
echo "Second Brain · web de producto"
echo "  En este Mac:  http://localhost:$PORT/"
if [ -n "$IP" ]; then echo "  En tu red:    http://$IP:$PORT/"; else echo "  En tu red:    sin dirección en en0/en1"; fi
echo "Pulsa Ctrl+C para parar."
exec python3 -m http.server "$PORT" --bind 0.0.0.0 --directory "$ROOT/site"
