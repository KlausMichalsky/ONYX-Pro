#!/bin/bash
set -Eeuo pipefail
LOG_FILE=/var/log/onyx-gui-startup.log
mkdir -p /var/log
exec >>"$LOG_FILE" 2>&1
log() { printf '[%s] %s\n' "$(date '+%F %T')" "$*"; }
fail() { log "ERROR: $*"; exit 1; }
log "========== ONYX-Pro GUI START =========="
log "UID=$(id -u) | kernel=$(uname -a)"

shopt -s nullglob
APP_CANDIDATES=(/home/*/ONYX-Pro/Raspi/GUI/app.py)
[[ ${#APP_CANDIDATES[@]} -eq 1 ]] || fail "Se esperaba una instalación ONYX-Pro, encontradas: ${#APP_CANDIDATES[@]}"
APP_PATH="${APP_CANDIDATES[0]}"
RASPI_DIR="${APP_PATH%/GUI/app.py}"
USER_HOME="${RASPI_DIR%/ONYX-Pro/Raspi}"
ONYX_USER="${USER_HOME##*/}"
id "$ONYX_USER" >/dev/null 2>&1 || fail "No existe el usuario $ONYX_USER"

# Prefer the known commercial venv; retain portable fallbacks.
PYTHON=""
for candidate in     /opt/onyx/venv/bin/python     "$USER_HOME/onyxpro/venv/bin/python"     "$USER_HOME/ONYX-Pro/venv/bin/python"     "$RASPI_DIR/venv/bin/python"; do
    if [[ -x "$candidate" ]]; then PYTHON="$candidate"; break; fi
done
if [[ -z "$PYTHON" ]]; then
    while IFS= read -r candidate; do
        if [[ -x "${candidate%/pyvenv.cfg}/bin/python" ]]; then
            PYTHON="${candidate%/pyvenv.cfg}/bin/python"; break
        fi
    done < <(find /opt "$USER_HOME" -maxdepth 5 -type f -name pyvenv.cfg -print 2>/dev/null)
fi
[[ -n "$PYTHON" ]] || fail "No se encontró Python del entorno virtual. Revisar /opt/onyx/venv y $USER_HOME"
[[ -f "$APP_PATH" ]] || fail "No existe GUI/app.py: $APP_PATH"
[[ -x /usr/bin/openvt ]] || fail "Falta /usr/bin/openvt"
[[ -x /usr/bin/Xorg || -x /usr/lib/xorg/Xorg ]] || fail "No se encontró el ejecutable Xorg"
XORG="/usr/bin/Xorg"
[[ -x "$XORG" ]] || XORG="/usr/lib/xorg/Xorg"
[[ -x /usr/sbin/runuser ]] || fail "Falta /usr/sbin/runuser"

log "Usuario: $ONYX_USER"
log "Proyecto: $RASPI_DIR"
log "Python seleccionado: $PYTHON"
"$PYTHON" --version 2>&1 | while IFS= read -r line; do log "$line"; done
cd "$RASPI_DIR"
export DISPLAY=:0 PYTHONUNBUFFERED=1

# Avoid stale X sockets from an earlier failed start.
if [[ -S /tmp/.X11-unix/X0 ]] && ! pgrep -f 'Xorg :0' >/dev/null 2>&1; then
    rm -f /tmp/.X11-unix/X0 /tmp/.X0-lock
fi
log "Iniciando Xorg en VT2: $XORG"
/usr/bin/openvt -c 2 -s -- "$XORG" :0 -keeptty -novtswitch -nocursor -logfile /var/log/onyx-xorg.log &
XORG_LAUNCH_PID=$!
log "openvt PID=$XORG_LAUNCH_PID"

X_READY=0
for i in {1..45}; do
    if [[ -S /tmp/.X11-unix/X0 ]] && pgrep -f 'Xorg :0' >/dev/null 2>&1; then X_READY=1; break; fi
    if ! kill -0 "$XORG_LAUNCH_PID" 2>/dev/null; then log "openvt terminó antes de iniciar Xorg"; break; fi
    sleep 1
done
[[ "$X_READY" == 1 ]] || {
    log "ERROR: Xorg no quedó disponible tras 45 segundos"
    [[ -f /var/log/onyx-xorg.log ]] && tail -n 80 /var/log/onyx-xorg.log
    exit 1
}
log "Xorg disponible. Lanzando GUI..."
exec /usr/sbin/runuser -u "$ONYX_USER" -- /usr/bin/env DISPLAY=:0 PYTHONUNBUFFERED=1 "$PYTHON" -u GUI/app.py
