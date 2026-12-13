#!/bin/sh
# Second Brain · instalación desde el Terminal.
#
# Descarga el instalador desde la web del producto, comprueba su huella,
# lo deja en Aplicaciones y lo abre. Lo que descarga el Terminal no lleva
# la marca de cuarentena de macOS, así que el instalador se abre a la
# primera, sin pasar por Ajustes del Sistema.
#
# Uso (la web lo compone con su propia dirección):
#   curl -fsSL http://DIRECCION/instalar.sh | sh -s -- http://DIRECCION/
set -eu

BASE=${1:-${SB_BASE_URL:-}}
if [ -z "$BASE" ]; then
  echo "Falta la dirección de la web de Second Brain. Ejemplo:" >&2
  echo "  curl -fsSL http://localhost:8765/instalar.sh | sh -s -- http://localhost:8765/" >&2
  exit 1
fi
BASE=${BASE%/}

bold() { printf '\n\033[1m%s\033[0m\n' "$1"; }
fail() { printf '\n\033[1;31m%s\033[0m\n' "$1" >&2; exit 1; }

TMP=$(mktemp -d "${TMPDIR:-/tmp}/second-brain-instalar.XXXXXX")
VOL="$TMP/volumen"
cleanup() {
  if [ -d "$VOL" ]; then hdiutil detach -quiet "$VOL" 2>/dev/null || true; fi
  rm -rf "$TMP"
}
trap cleanup EXIT

bold "Second Brain · instalación desde el Terminal"
echo "Web: $BASE"

# 1. Datos del instalador publicado (nombre y huella).
curl -fsSL "$BASE/descargas/version.json" -o "$TMP/version.json" \
  || fail "No se ha podido leer $BASE/descargas/version.json. ¿Está la web en marcha y es esa su dirección?"
NAME=$(sed -n 's/.*"name": *"\([^"]*\)".*/\1/p' "$TMP/version.json" | head -1)
SHA=$(sed -n 's/.*"sha256": *"\([^"]*\)".*/\1/p' "$TMP/version.json" | head -1)
VERSION=$(sed -n 's/.*"version": *"\([^"]*\)".*/\1/p' "$TMP/version.json" | head -1)
[ -n "$NAME" ] && [ -n "$SHA" ] || fail "version.json no trae nombre o huella del instalador."
echo "Instalador: $NAME (versión ${VERSION:-desconocida})"

# 2. Descarga y comprobación de la huella.
bold "Descargando…"
curl -fL --progress-bar "$BASE/descargas/$NAME" -o "$TMP/$NAME" || fail "La descarga de $NAME ha fallado."
GOT=$(shasum -a 256 "$TMP/$NAME" | cut -d' ' -f1)
[ "$GOT" = "$SHA" ] || fail "La huella no coincide: esperada $SHA, obtenida $GOT. No se instala."
echo "Huella comprobada."

# 3. Copia a Aplicaciones (la del usuario si la general no es escribible).
bold "Instalando…"
hdiutil attach -nobrowse -quiet -mountpoint "$VOL" "$TMP/$NAME" || fail "No se ha podido abrir la imagen de disco."
APP=$(find "$VOL" -maxdepth 1 -name '*.app' | head -1)
[ -n "$APP" ] || fail "La imagen de disco no contiene ninguna aplicación."
if [ -w /Applications ]; then DEST_DIR=/Applications; else DEST_DIR="$HOME/Applications"; mkdir -p "$DEST_DIR"; fi
DEST="$DEST_DIR/$(basename "$APP")"
if [ -d "$DEST" ]; then
  echo "Ya había una copia en $DEST; se sustituye por la versión descargada."
  rm -rf "$DEST"
fi
ditto "$APP" "$DEST" || fail "No se ha podido copiar la aplicación a $DEST_DIR."
hdiutil detach -quiet "$VOL" 2>/dev/null || true
rmdir "$VOL" 2>/dev/null || true
# Por si el Terminal usado añadiera cuarentena a lo descargado (curl no lo hace).
xattr -dr com.apple.quarantine "$DEST" 2>/dev/null || true
echo "Instalado en $DEST"

# 4. Abrir el instalador.
bold "Abriendo Second Brain…"
if [ "${SB_NO_OPEN:-}" = "1" ]; then
  echo "(apertura omitida por SB_NO_OPEN=1)"
else
  open "$DEST" || fail "No se ha podido abrir $DEST. Ábrelo desde Aplicaciones."
fi
echo "Listo. Sigue las pantallas del instalador."
