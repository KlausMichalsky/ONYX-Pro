#!/bin/bash
# ONYX-Pro: diagnóstico de pantalla y touchscreen
# Solo lectura del sistema. Única escritura: el informe de texto generado.
set -u
export LC_ALL=C

STAMP="$(date +%Y%m%d_%H%M%S)"
HOST="$(hostname 2>/dev/null || echo raspberrypi)"
OUTDIR="/boot/firmware"
if [ ! -d "$OUTDIR" ] || [ ! -w "$OUTDIR" ]; then OUTDIR="/boot"; fi
if [ ! -d "$OUTDIR" ] || [ ! -w "$OUTDIR" ]; then OUTDIR="/tmp"; fi
OUT="$OUTDIR/onyx-touch-diagnostic-${HOST}-${STAMP}.txt"

section() {
    printf '\n\n============================================================\n%s\n============================================================\n' "$1"
}
run() {
    printf '\n$'
    printf ' %q' "$@"
    printf '\n'
    "$@" 2>&1 || true
}

{
    echo "ONYX-Pro touchscreen diagnostic"
    echo "Date: $(date -Is 2>/dev/null || date)"
    echo "Hostname: $HOST"
    echo "Kernel: $(uname -a)"
    echo "Report path: $OUT"

    section "1. OS AND HARDWARE"
    run cat /etc/os-release
    run sh -c 'tr -d "\000" </proc/device-tree/model; echo'
    run lsusb
    run lspci

    section "2. INPUT DEVICES"
    run ls -la /dev/input
    run ls -la /dev/input/by-id
    run ls -la /dev/input/by-path
    run cat /proc/bus/input/devices
    run sh -c 'for f in /sys/class/input/event*/device/name /sys/class/input/event*/device/modalias; do [ -r "$f" ] && printf "%s: %s\n" "$f" "$(cat "$f")"; done'

    section "3. DISPLAY, TOUCH AND DEVICE TREE CONFIGURATION"
    run grep -nEi 'dtoverlay|dtparam|display|touch|i2c|spi|vc4|kms|fkms' /boot/firmware/config.txt
    run grep -nEi 'dtoverlay|dtparam|display|touch|i2c|spi|vc4|kms|fkms' /boot/config.txt
    run sh -c 'find /boot/firmware/overlays /boot/overlays -maxdepth 1 -type f 2>/dev/null | grep -Ei "touch|goodix|ft5|ili|waveshare|vc4|kms" | sort'
    run sh -c 'find /sys/bus/i2c/devices /sys/bus/spi/devices -maxdepth 2 2>/dev/null | sort'
    run dmesg

    section "4. KERNEL MODULES"
    run lsmod
    run sh -c 'find /lib/modules/$(uname -r) -type f 2>/dev/null | grep -Ei "input|touch|goodix|ft5|hid|i2c|spi|drm|vc4" | sort'

    section "5. GRAPHICAL STACK AND INPUT PACKAGES"
    run dpkg-query -W -f='${binary:Package}\t${Version}\t${db:Status-Status}\n'
    run sh -c 'dpkg-query -W -f="${binary:Package}\t${Version}\t${db:Status-Status}\n" 2>/dev/null | grep -Ei "xserver|xorg|libinput|evdev|udev|input|wayland|raspberrypi|firmware|kms|drm|python3-tk"'
    run command -v Xorg
    run command -v libinput
    run command -v evtest
    run command -v xinput
    run sh -c 'find /usr/lib/xorg/modules/input /usr/lib/*/xorg/modules/input -maxdepth 1 -type f 2>/dev/null | sort'

    section "6. XORG CONFIGURATION AND LOGS"
    run sh -c 'find /etc/X11 /usr/share/X11/xorg.conf.d -maxdepth 3 -type f 2>/dev/null | sort'
    run sh -c 'grep -RniE "libinput|evdev|touch|inputclass|identifier|driver" /etc/X11 /usr/share/X11/xorg.conf.d 2>/dev/null'
    run sh -c 'for f in /var/log/Xorg.0.log /var/log/onyx-xorg.log; do if [ -f "$f" ]; then echo "--- $f"; grep -iE "input|touch|libinput|evdev|error|warning|failed|device" "$f"; fi; done'

    section "7. ONYX-PRO GUI SERVICE"
    run systemctl status onyx-gui.service --no-pager
    run systemctl cat onyx-gui.service
    run journalctl -b -u onyx-gui.service --no-pager
    run sh -c 'if [ -f /usr/local/bin/onyx-gui-start.sh ]; then sed -n "1,260p" /usr/local/bin/onyx-gui-start.sh; fi'

    section "8. RELEVANT SERVICES"
    run systemctl --no-pager --type=service --state=running
    run systemctl status systemd-udevd.service --no-pager
    run systemctl status display-manager.service --no-pager

    section "9. RECENT KERNEL AND SYSTEM LOG MESSAGES"
    run journalctl -b -k --no-pager
    run journalctl -b --no-pager -p warning

    section "10. END"
    echo "Diagnostic completed."
} > "$OUT" 2>&1

chmod 644 "$OUT" 2>/dev/null || true
echo "Informe creado: $OUT"
echo "No se modificaron paquetes, configuraciones ni servicios."
