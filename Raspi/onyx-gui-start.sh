
#!/bin/bash

set -e

# ============================================================
# ONYX-Pro GUI STARTER
# Portable startup for development and commercial installations
# ============================================================

# Detect ONYX-Pro installation
shopt -s nullglob
APP_CANDIDATES=(/home/*/ONYX-Pro/Raspi/GUI/app.py)

if [ "${#APP_CANDIDATES[@]}" -ne 1 ]; then
    echo "ERROR: Expected exactly one ONYX-Pro installation."
    echo "Found: ${#APP_CANDIDATES[@]}"
    exit 1
fi

APP_PATH="${APP_CANDIDATES[0]}"
RASPI_DIR="${APP_PATH%/GUI/app.py}"
USER_HOME="${RASPI_DIR%/ONYX-Pro/Raspi}"
ONYX_USER="${USER_HOME##*/}"

# Detect Python virtual environment
PYTHON="$USER_HOME/onyxpro/venv/bin/python"

if ! id "$ONYX_USER" >/dev/null 2>&1; then
    echo "ERROR: User $ONYX_USER does not exist."
    exit 1
fi

if [ ! -x "$PYTHON" ]; then
    echo "ERROR: Python virtual environment not found: $PYTHON"
    exit 1
fi

if [ ! -f "$APP_PATH" ]; then
    echo "ERROR: GUI application not found: $APP_PATH"
    exit 1
fi

echo "ONYX-Pro user: $ONYX_USER"
echo "Project directory: $RASPI_DIR"
echo "Python: $PYTHON"

cd "$RASPI_DIR"

export DISPLAY=:0
export PYTHONUNBUFFERED=1

# Start Xorg
/usr/bin/openvt -c 2 -s -- \
    /usr/bin/Xorg :0 \
    -keeptty \
    -novtswitch \
    -nocursor \
    -logfile /var/log/onyx-xorg.log &

# Wait for Xorg
for i in {1..30}; do
    if [ -S /tmp/.X11-unix/X0 ] && \
       pgrep -f '^/usr/lib/xorg/Xorg :0([[:space:]]|$)' >/dev/null; then
        break
    fi
    sleep 1
done

if [ ! -S /tmp/.X11-unix/X0 ] || \
   ! pgrep -f '^/usr/lib/xorg/Xorg :0([[:space:]]|$)' >/dev/null; then
    echo "ERROR: Xorg failed to start."
    exit 1
fi

# Launch GUI as the detected installation user
exec /usr/sbin/runuser -u "$ONYX_USER" -- \
    /usr/bin/env DISPLAY=:0 PYTHONUNBUFFERED=1 \
    "$PYTHON" -u GUI/app.py
