#!/usr/bin/env python3
# ONYX-Pro Image Builder v0.4.20
# GUI + guarded Linux image-update pipeline.
# Windows: GUI on Windows, backend in WSL2 Ubuntu.
# macOS: run GUI inside an Ubuntu VM with shared folders.
# Linux: native Linux with sudo, loop devices, rsync and PiShrink.

import os
import platform
import shutil
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk, simpledialog

APP_VERSION = "0.4.20"
APP_TITLE = "ONYX-Pro Image Builder"

WORKER = '#!/usr/bin/env bash\nset -Eeuo pipefail\nREPO="$1"; OLD_IMG="$2"; WORK_IMG="$3"; SHRUNK_IMG="$4"; ZIP_FILE="$5"; VERSION="$6"; MODE="$7"\nSHA256_FILE="$(dirname "$ZIP_FILE")/ONYX-Pro_Raspberry_Software_v${VERSION}_SHA256SUMS"\nlog() { printf \'[ONYX] %s\\n\' "$*"; }\ndie() { printf \'[ERROR] %s\\n\' "$*" >&2; exit 1; }\n\nfor cmd in rsync losetup lsblk mount umount cp sha256sum zip awk tee; do\n  command -v "$cmd" >/dev/null 2>&1 || die "Falta el comando requerido: $cmd"\ndone\ncommand -v pishrink.sh >/dev/null 2>&1 || die "No se encuentra pishrink.sh en el entorno Linux."\n[[ -d "$REPO/Raspi" ]] || die "El repositorio seleccionado no contiene Raspi/: $REPO/Raspi"\n[[ -f "$REPO/Raspi/onyx-gui-start.sh" ]] || die "Falta Raspi/onyx-gui-start.sh en el repositorio."\n[[ "$(head -n 1 "$REPO/Raspi/onyx-gui-start.sh")" == "#!/bin/bash" ]] || die "El shebang de Raspi/onyx-gui-start.sh debe estar en la primera línea."\nbash -n "$REPO/Raspi/onyx-gui-start.sh" || die "La sintaxis de Raspi/onyx-gui-start.sh contiene errores."\n[[ -f "$OLD_IMG" ]] || die "No existe la imagen base antigua: $OLD_IMG"\n\nif [[ "$MODE" == "preview" ]]; then\n  log "PREVISUALIZACIÓN DETALLADA: la imagen se conectará SOLO EN LECTURA."\nelse\n  [[ ! -e "$WORK_IMG" && ! -e "$SHRUNK_IMG" && ! -e "$ZIP_FILE" && ! -e "$SHA256_FILE" ]] || die "Uno de los destinos ya existe. No se sobrescribirá."\nfi\n\nMOUNT_DIR="$(mktemp -d /tmp/onyx-builder.XXXXXX)"\nLOOPDEV=""; MOUNTED=0\ncleanup() {\n  set +e\n  sync\n  [[ "$MOUNTED" == "1" ]] && umount "$MOUNT_DIR"\n  [[ -n "$LOOPDEV" ]] && losetup -d "$LOOPDEV"\n  rmdir "$MOUNT_DIR" 2>/dev/null\n}\ntrap cleanup EXIT\n\nif [[ "$MODE" == "preview" ]]; then\n  IMAGE_TO_INSPECT="$OLD_IMG"\n  log "Conectando imagen base en modo de solo lectura..."\n  LOOPDEV="$(losetup --read-only --find --show --partscan "$IMAGE_TO_INSPECT")"\nelse\n  log "Copiando imagen base antigua a una imagen de trabajo independiente..."\n  cp --sparse=always --reflink=auto "$OLD_IMG" "$WORK_IMG"\n  sync\n  IMAGE_TO_INSPECT="$WORK_IMG"\n  log "Conectando copia de trabajo..."\n  LOOPDEV="$(losetup --find --show --partscan "$IMAGE_TO_INSPECT")"\nfi\n\nudevadm settle 2>/dev/null || true\nsleep 2\nROOT_PART=""\nwhile read -r name fstype label; do\n  if [[ "$fstype" == "ext4" || "$label" == "rootfs" ]]; then\n    ROOT_PART="$name"\n    [[ "$label" == "rootfs" ]] && break\n  fi\ndone < <(lsblk -nrpo NAME,FSTYPE,LABEL "$LOOPDEV")\n[[ -n "$ROOT_PART" ]] || die "No se encontró una partición ext4/rootfs."\n\nif [[ "$MODE" == "preview" ]]; then\n  mount -o ro,noload "$ROOT_PART" "$MOUNT_DIR"\nelse\n  mount "$ROOT_PART" "$MOUNT_DIR"\nfi\nMOUNTED=1\n\n# Detect the installed ONYX-Pro home automatically. The commercial account\n# is not assumed to be named "onyx" and may differ between image generations.\nAPP_CANDIDATES=()\nfor candidate in "$MOUNT_DIR"/home/*/ONYX-Pro/Raspi; do\n  [[ -d "$candidate" ]] && APP_CANDIDATES+=("$candidate")\ndone\n[[ ${#APP_CANDIDATES[@]} -eq 1 ]] || die "Se esperaba una sola instalación /home/USUARIO/ONYX-Pro/Raspi, pero se encontraron ${#APP_CANDIDATES[@]}. No se puede identificar con seguridad el usuario comercial."\nTARGET_RASPI="${APP_CANDIDATES[0]}"\nIMAGE_REPO="$(dirname "$TARGET_RASPI")"\nUSER_HOME="$(dirname "$IMAGE_REPO")"\nTARGET_USER="$(basename "$USER_HOME")"\nlog "Instalación detectada: usuario=$TARGET_USER, proyecto=$IMAGE_REPO"\n\nif [[ "$MODE" == "preview" ]]; then\n  log "PREVIEW: en Full se configuraría onyx-poweroff para $TARGET_USER con apagado y reinicio sin contraseña."\nelse\n  # Grant only the exact shutdown/restart commands used by the GUI.\n  log "Configurando permisos de apagado y reinicio para $TARGET_USER..."\n  SUDOERS_DIR="$MOUNT_DIR/etc/sudoers.d"\n  SUDOERS_FILE="$SUDOERS_DIR/onyx-poweroff"\n  install -d -o root -g root -m 755 "$SUDOERS_DIR"\n  printf "%s\n" "$TARGET_USER ALL=(root) NOPASSWD: /usr/bin/systemctl poweroff, /usr/sbin/shutdown -h now, /usr/sbin/shutdown -r now" > "$SUDOERS_FILE"\n  chown root:root "$SUDOERS_FILE"\n  chmod 0440 "$SUDOERS_FILE"\n  EXPECTED_SUDOERS_RULE="$TARGET_USER ALL=(root) NOPASSWD: /usr/bin/systemctl poweroff, /usr/sbin/shutdown -h now, /usr/sbin/shutdown -r now"\n  grep -Fxq "$EXPECTED_SUDOERS_RULE" "$SUDOERS_FILE" || die "La regla sudoers de apagado/reinicio no quedó correctamente instalada."\n  [[ "$(stat -c "%a:%U:%G" "$SUDOERS_FILE")" == "440:root:root" ]] || die "Permisos/propietario incorrectos en $SUDOERS_FILE."\n  log "OK: permisos sudoers instalados para $TARGET_USER (0440, root:root)."\nfi\n\n# Search the whole mounted filesystem for virtual environments, not only\n# /home/USER. Exclude pseudo-filesystems and noisy system paths.\nTARGET_VENV=""\nVENV_CANDIDATES=()\nwhile IFS= read -r cfg; do\n  candidate_venv="$(dirname "$cfg")"\n  if [[ -f "$candidate_venv/bin/python" || -f "$candidate_venv/bin/python3" ]]; then\n    VENV_CANDIDATES+=("$candidate_venv")\n  fi\ndone < <(find "$MOUNT_DIR" \\\n  \\( -path "$MOUNT_DIR/proc" -o -path "$MOUNT_DIR/sys" -o -path "$MOUNT_DIR/dev" \\\n     -o -path "$MOUNT_DIR/run" -o -path "$MOUNT_DIR/tmp" \\) -prune -o \\\n  -type f -name pyvenv.cfg -print 2>/dev/null)\n\nif [[ ${#VENV_CANDIDATES[@]} -eq 1 ]]; then\n  TARGET_VENV="${VENV_CANDIDATES[0]#"$MOUNT_DIR"}"\n  log "Entorno virtual detectado: $TARGET_VENV"\nelif [[ ${#VENV_CANDIDATES[@]} -gt 1 ]]; then\n  log "Se encontraron varios entornos virtuales en toda la imagen:"\n  for candidate_venv in "${VENV_CANDIDATES[@]}"; do\n    log "  ${candidate_venv#"$MOUNT_DIR"}"\n  done\n  if [[ "$MODE" == "full" ]]; then\n    die "Hay varios entornos virtuales. No se puede elegir uno con seguridad."\n  fi\n  log "DIAGNÓSTICO: se continuará únicamente con la inspección de Python del sistema."\nelse\n  log "No se encontró pyvenv.cfg en el sistema de archivos de la imagen."\n  log "DIAGNÓSTICO: se inspeccionarán Python del sistema y sus directorios de paquetes."\nfi\n\n# Audit and install only missing pure-Python runtime dependencies.\n# The ARM interpreter inside the image is inspected, never executed from WSL.\nTARGET_SITE=""\nPYTHON_VERSION=""\nPY_MINOR=""\nSYSTEM_SITE_DIRS=()\nif [[ -n "$TARGET_VENV" ]]; then\n  PYTHON_VERSION="$(awk -F\' *= *\' \'/^version[[:space:]]*=/ {print $2; exit}\' "$MOUNT_DIR$TARGET_VENV/pyvenv.cfg")"\n  if [[ -n "$PYTHON_VERSION" ]]; then\n    PY_MINOR="$(echo "$PYTHON_VERSION" | awk -F. \'{print $1 "." $2}\')"\n    TARGET_SITE="$MOUNT_DIR$TARGET_VENV/lib/python${PY_MINOR}/site-packages"\n  fi\nfi\n\n# Collect system Python package locations for diagnostic purposes.\nwhile IFS= read -r dir; do\n  [[ -d "$dir" ]] && SYSTEM_SITE_DIRS+=("$dir")\ndone < <(find "$MOUNT_DIR/usr/lib" "$MOUNT_DIR/usr/local/lib" \\\n  -maxdepth 3 -type d \\( -name dist-packages -o -name site-packages \\) \\\n  2>/dev/null | sort -u)\n\nmodule_in_dir() {\n  local dir="$1" module="$2"\n  case "$module" in\n    chess) [[ -d "$dir/chess" ]] || compgen -G "$dir/python_chess-*.dist-info" >/dev/null || compgen -G "$dir/chess-*.dist-info" >/dev/null ;;\n    serial) [[ -d "$dir/serial" ]] || compgen -G "$dir/pyserial-*.dist-info" >/dev/null ;;\n    smbus2) [[ -d "$dir/smbus2" ]] || compgen -G "$dir/smbus2-*.dist-info" >/dev/null ;;\n    gpiozero) [[ -d "$dir/gpiozero" ]] || compgen -G "$dir/gpiozero-*.dist-info" >/dev/null ;;\n    colorzero) [[ -d "$dir/colorzero" ]] || compgen -G "$dir/colorzero-*.dist-info" >/dev/null ;;\n    *) return 1 ;;\n  esac\n}\n\nmodule_present() {\n  local module="$1" dir\n  if [[ -n "$TARGET_SITE" ]] && module_in_dir "$TARGET_SITE" "$module"; then\n    return 0\n  fi\n  for dir in "${SYSTEM_SITE_DIRS[@]}"; do\n    module_in_dir "$dir" "$module" && return 0\n  done\n  return 1\n}\n\naudit_python_dependencies() {\n  log "Comprobando dependencias Python del sistema comercial..."\n  log "Python del sistema: $(readlink "$MOUNT_DIR/usr/bin/python3" 2>/dev/null || echo \'no se encontró enlace /usr/bin/python3\')"\n  log "Directorios Python encontrados:"\n  if [[ ${#SYSTEM_SITE_DIRS[@]} -eq 0 ]]; then\n    log "  No se encontraron directorios site-packages/dist-packages habituales."\n  else\n    for dir in "${SYSTEM_SITE_DIRS[@]}"; do\n      log "  ${dir#"$MOUNT_DIR"}"\n    done\n  fi\n\n  if [[ -z "$TARGET_VENV" ]]; then\n    for module in chess serial smbus2 gpiozero colorzero; do\n      found=0\n      for dir in "${SYSTEM_SITE_DIRS[@]}"; do\n        if module_in_dir "$dir" "$module"; then\n          log "ENCONTRADO en Python del sistema: $module (${dir#"$MOUNT_DIR"})"\n          found=1\n          break\n        fi\n      done\n      [[ "$found" == "1" ]] || log "NO ENCONTRADO en ubicaciones del sistema: $module"\n    done\n    [[ "$MODE" == "preview" ]] || die "No existe un entorno virtual identificado. El Preview es solo diagnóstico; no se instalarán paquetes hasta confirmar cómo ejecuta Python la imagen comercial."\n    return 0\n  fi\n\n  [[ -f "$MOUNT_DIR$TARGET_VENV/pyvenv.cfg" ]] || die "No se puede leer pyvenv.cfg de $TARGET_VENV"\n  [[ -n "$PYTHON_VERSION" && -n "$TARGET_SITE" ]] || die "No se pudo determinar la versión Python desde $TARGET_VENV/pyvenv.cfg"\n\n  local missing=()\n  for module in chess serial smbus2 gpiozero colorzero; do\n    if module_present "$module"; then\n      log "OK: módulo Python $module"\n    else\n      log "FALTA: módulo Python $module"\n      case "$module" in\n        chess) missing+=("python-chess") ;;\n        serial) missing+=("pyserial") ;;\n        smbus2) missing+=("smbus2") ;;\n        gpiozero) missing+=("gpiozero") ;;\n        colorzero) missing+=("colorzero") ;;\n      esac\n    fi\n  done\n\n  if [[ ${#missing[@]} -gt 0 ]]; then\n    if [[ "$MODE" == "preview" ]]; then\n      log "PREVIEW: se instalarían únicamente estos paquetes Python: ${missing[*]}"\n      return 0\n    fi\n    log "Descargando solo los paquetes Python ausentes para Python $PYTHON_VERSION..."\n    local wheel_dir\n    wheel_dir="$(mktemp -d /tmp/onyx-wheels.XXXXXX)"\n    python3 -m pip download --disable-pip-version-check --only-binary=:all: \\\n      --python-version "$PY_MINOR" --implementation py --abi none \\\n      --dest "$wheel_dir" "${missing[@]}" || die "No se pudieron descargar las dependencias Python faltantes."\n    mkdir -p "$TARGET_SITE"\n    python3 - "$wheel_dir" "$TARGET_SITE" <<\'PYINSTALL\'\nimport glob, os, sys, zipfile\nwheel_dir, site = sys.argv[1:3]\nwheels = glob.glob(os.path.join(wheel_dir, "*.whl"))\nif not wheels:\n    raise SystemExit("No se descargaron wheels.")\nos.makedirs(site, exist_ok=True)\nfor wheel in wheels:\n    with zipfile.ZipFile(wheel) as zf:\n        zf.extractall(site)\n    print("[ONYX] Instalado desde wheel:", os.path.basename(wheel))\nPYINSTALL\n    rm -rf "$wheel_dir"\n    for module in chess serial smbus2 gpiozero colorzero; do\n      module_present "$module" || die "La instalación no dejó disponible el módulo Python: $module"\n    done\n  fi\n}\n\nMISSING_GRAPHICS_PKGS=()\n\naudit_system_dependencies() {\n  log "Comprobando componentes del sistema gráfico y hardware..."\n  local status_file="$MOUNT_DIR/var/lib/dpkg/status"\n  for pkg in python3-tk xserver-xorg-core xserver-xorg-input-libinput kbd util-linux procps; do\n    if awk -v p="$pkg" \'\n      BEGIN { RS=""; FS="\\n" }\n      $0 ~ ("(^|\\n)Package: " p "(\\n|$)") && $0 ~ /(^|\\n)Status: install ok installed(\\n|$)/ { found=1 }\n      END { exit !found }\n    \' "$status_file"; then\n      log "OK: paquete del sistema $pkg"\n    else\n      if [[ "$pkg" == "python3-tk" || "$pkg" == "xserver-xorg-core" || "$pkg" == "xserver-xorg-input-libinput" ]]; then\n        log "FALTA: paquete gráfico $pkg"\n        MISSING_GRAPHICS_PKGS+=("$pkg")\n      else\n        log "FALTA: paquete del sistema $pkg"\n        [[ "$MODE" == "preview" ]] || die "Falta $pkg. No forma parte de la instalación gráfica automática."\n      fi\n    fi\n  done\n\n  if [[ -f "$MOUNT_DIR/usr/lib/xorg/modules/input/libinput_drv.so" ]]; then\n    log "OK: controlador Xorg libinput_drv.so"\n  else\n    log "FALTA: controlador Xorg libinput_drv.so"\n    [[ " ${MISSING_GRAPHICS_PKGS[*]} " == *" xserver-xorg-input-libinput "* ]] || MISSING_GRAPHICS_PKGS+=("xserver-xorg-input-libinput")\n  fi\n  if [[ -f "$MOUNT_DIR/usr/share/X11/xorg.conf.d/40-libinput.conf" ]]; then\n    log "OK: configuración Xorg 40-libinput.conf"\n  else\n    log "FALTA: configuración Xorg 40-libinput.conf"\n    [[ " ${MISSING_GRAPHICS_PKGS[*]} " == *" xserver-xorg-input-libinput "* ]] || MISSING_GRAPHICS_PKGS+=("xserver-xorg-input-libinput")\n  fi\n  [[ -x "$MOUNT_DIR/usr/games/stockfish" ]] && log "OK: Stockfish /usr/games/stockfish" || {\n    log "FALTA: /usr/games/stockfish"\n    [[ "$MODE" == "preview" ]] || die "Falta Stockfish en la imagen comercial."\n  }\n  if [[ -x "$MOUNT_DIR/usr/bin/Xorg" ]]; then\n    log "OK: /usr/bin/Xorg"\n  else\n    log "FALTA: /usr/bin/Xorg"\n    [[ " ${MISSING_GRAPHICS_PKGS[*]} " == *" xserver-xorg-core "* ]] || MISSING_GRAPHICS_PKGS+=("xserver-xorg-core")\n  fi\n  [[ -x "$MOUNT_DIR/usr/bin/openvt" ]] && log "OK: /usr/bin/openvt" || {\n    log "FALTA: /usr/bin/openvt"\n    [[ "$MODE" == "preview" ]] || die "Falta openvt en la imagen comercial."\n  }\n  if [[ ${#MISSING_GRAPHICS_PKGS[@]} -gt 0 ]]; then\n    log "DEPENDENCIAS GRÁFICAS PENDIENTES: ${MISSING_GRAPHICS_PKGS[*]}"\n    log "Full las instalará en la copia mediante APT ARM64 dentro de chroot/QEMU."\n  else\n    log "Todos los componentes gráficos están instalados; no se instalará nada."\n  fi\n}\n\ninstall_graphics_packages_in_image() {\n  [[ ${#MISSING_GRAPHICS_PKGS[@]} -gt 0 ]] || { log "No hay paquetes gráficos pendientes."; return 0; }\n  if [[ "$MODE" == "preview" ]]; then\n    log "PREVIEW: se instalarían en la copia: ${MISSING_GRAPHICS_PKGS[*]}"\n    log "No se modificó la imagen base ni se ejecutó APT."\n    return 0\n  fi\n  # Install ARM emulation helpers in the WSL/Linux host automatically.\n  # This affects Ubuntu/WSL only; it does not install anything into Windows.\n  ensure_arm_emulation_tools() {\n    local need_install=0\n    command -v qemu-aarch64-static >/dev/null 2>&1 || need_install=1\n    command -v file >/dev/null 2>&1 || need_install=1\n    command -v update-binfmts >/dev/null 2>&1 || need_install=1\n    if [[ "$need_install" == "1" ]]; then\n      log "Instalando herramientas ARM64 en Ubuntu/WSL (solo la primera vez)..."\n      export DEBIAN_FRONTEND=noninteractive\n      apt-get update || die "No se pudo actualizar Ubuntu/WSL. Comprobá la conexión a Internet."\n      apt-get install -y qemu-user-static binfmt-support file || die "No se pudieron instalar las herramientas ARM64 en Ubuntu/WSL."\n    else\n      log "Las herramientas ARM64 ya están instaladas en Ubuntu/WSL."\n    fi\n    if ! mountpoint -q /proc/sys/fs/binfmt_misc; then\n      mkdir -p /proc/sys/fs/binfmt_misc\n      mount -t binfmt_misc binfmt_misc /proc/sys/fs/binfmt_misc 2>/dev/null || true\n    fi\n    update-binfmts --enable qemu-aarch64 >/dev/null 2>&1 || true\n    command -v qemu-aarch64-static >/dev/null 2>&1 || die "No se encontró QEMU ARM64 después de instalarlo."\n    [[ -r /proc/sys/fs/binfmt_misc/qemu-aarch64 ]] || die "Las herramientas se instalaron, pero WSL no permite registrar la emulación ARM64. La copia de la imagen no se continuará modificando."\n    grep -q \'^enabled\' /proc/sys/fs/binfmt_misc/qemu-aarch64 || die "La emulación ARM64 no quedó habilitada. La imagen original permanece intacta."\n    command -v file >/dev/null 2>&1 || die "No se encontró la herramienta file después de instalarla."\n  }\n  ensure_arm_emulation_tools\n  local elf_info\n  elf_info="$(file -L "$MOUNT_DIR/usr/bin/apt-get")"\n  [[ "$elf_info" == *"ARM aarch64"* || "$elf_info" == *"ARM64"* ]] || die "apt-get de la imagen no parece ser ARM64: $elf_info. Se cancela para evitar mezclar arquitecturas."\n\n  log "Copiando QEMU ARM64 temporalmente a la copia de trabajo..."\n  install -m 755 "$(command -v qemu-aarch64-static)" "$MOUNT_DIR/usr/bin/qemu-aarch64-static"\n  local mp=0 ms=0 md=0 mpts=0 rb="" pc=0\n  cleanup_chroot_mounts() {\n    set +e\n    [[ "$mpts" == 1 ]] && umount "$MOUNT_DIR/dev/pts"\n    [[ "$md" == 1 ]] && umount "$MOUNT_DIR/dev"\n    [[ "$ms" == 1 ]] && umount "$MOUNT_DIR/sys"\n    [[ "$mp" == 1 ]] && umount "$MOUNT_DIR/proc"\n    if [[ -n "$rb" ]]; then\n      rm -f "$MOUNT_DIR/etc/resolv.conf"\n      cp -a "$rb" "$MOUNT_DIR/etc/resolv.conf"\n      rm -f "$rb"\n    fi\n    [[ "$pc" == 1 ]] && rm -f "$MOUNT_DIR/usr/sbin/policy-rc.d"\n  }\n  if [[ ! -e "$MOUNT_DIR/usr/sbin/policy-rc.d" ]]; then\n    printf \'#!/bin/sh\\nexit 101\\n\' > "$MOUNT_DIR/usr/sbin/policy-rc.d"\n    chmod 755 "$MOUNT_DIR/usr/sbin/policy-rc.d"; pc=1\n  else\n    log "Se conserva el policy-rc.d existente de la imagen."\n  fi\n  rb="$(mktemp /tmp/onyx-resolv.XXXXXX)"\n  cp -a "$MOUNT_DIR/etc/resolv.conf" "$rb" 2>/dev/null || true\n  rm -f "$MOUNT_DIR/etc/resolv.conf"\n  cp -L /etc/resolv.conf "$MOUNT_DIR/etc/resolv.conf" || { cleanup_chroot_mounts; die "No se pudo preparar DNS para APT."; }\n  mount --bind /proc "$MOUNT_DIR/proc"; mp=1\n  mount --bind /sys "$MOUNT_DIR/sys"; ms=1\n  mount --bind /dev "$MOUNT_DIR/dev"; md=1\n  mount --bind /dev/pts "$MOUNT_DIR/dev/pts"; mpts=1\n\n  log "APT update dentro del chroot ARM64 usando repositorios de Debian de la imagen..."\n  if ! chroot "$MOUNT_DIR" /usr/bin/apt-get update; then\n    cleanup_chroot_mounts; die "APT update ARM64 falló. No se continuará con esta copia."\n  fi\n  log "Instalando paquetes ARM64: ${MISSING_GRAPHICS_PKGS[*]}"\n  if ! chroot "$MOUNT_DIR" /usr/bin/apt-get install -y --no-install-recommends "${MISSING_GRAPHICS_PKGS[@]}"; then\n    cleanup_chroot_mounts; die "APT install ARM64 falló. No se continuará con esta copia."\n  fi\n  cleanup_chroot_mounts\n  rm -f "$MOUNT_DIR/usr/bin/qemu-aarch64-static"\n\n  for pkg in "${MISSING_GRAPHICS_PKGS[@]}"; do\n    awk -v p="$pkg" \'BEGIN { RS=""; FS="\\n" } $0 ~ ("(^|\\n)Package: " p "(\\n|$)") && $0 ~ /(^|\\n)Status: install ok installed(\\n|$)/ { found=1 } END { exit !found }\' "$MOUNT_DIR/var/lib/dpkg/status" || die "El paquete $pkg no quedó instalado."\n  done\n  [[ -x "$MOUNT_DIR/usr/bin/Xorg" ]] || die "No apareció /usr/bin/Xorg tras instalar xserver-xorg-core."\n  [[ -f "$MOUNT_DIR/usr/lib/xorg/modules/input/libinput_drv.so" ]] || die "No apareció libinput_drv.so tras instalar xserver-xorg-input-libinput."\n  [[ -f "$MOUNT_DIR/usr/share/X11/xorg.conf.d/40-libinput.conf" ]] || die "No apareció 40-libinput.conf tras instalar xserver-xorg-input-libinput."\n  log "Dependencias gráficas ARM64 instaladas y verificadas en la copia."\n}\n\n# Keep preview and execution rules identical.\nRSYNC_EXCLUDES=(\n  --exclude=\'/.micropico\'\n  --exclude=\'/CHANGELOG*\'\n  --exclude=\'/.git/\'\n  --exclude=\'/__pycache__/\'\n  --exclude=\'*.pyc\'\n  --exclude=\'/.lgd-nfy0\'\n  --exclude=\'/calibration.json\'\n  --exclude=\'/.DS_Store\'\n  --exclude=\'/SOFTWARE_CHANGELOG.backup_*\'\n  --exclude=\'/run_with_log.sh\'\n)\n\naudit_python_dependencies\naudit_system_dependencies\n\nif [[ "$MODE" == "preview" ]]; then\n  log "Origen: $REPO/Raspi/"\n  log "Destino: imagen base:$TARGET_RASPI/"\n  log "Reglas: CHANGELOG*, SOFTWARE_CHANGELOG.backup_*, .DS_Store, run_with_log.sh, .git, __pycache__, .pyc, .lgd-nfy0 y calibration.json excluidos."\n  log "Comparando archivos con rsync --dry-run; no se copiará ni eliminará nada..."\n  REPORT_FILE="$(mktemp /tmp/onyx-rsync-preview.XXXXXX)"\n  rsync -ani --delete --itemize-changes --out-format=\'%i %n%L\' \\\n    "${RSYNC_EXCLUDES[@]}" --no-owner --no-group --no-perms --no-times \\\n    "$REPO/Raspi/" "$TARGET_RASPI/" | tee "$REPORT_FILE"\n  ADDED="$(awk \'$1 ~ /^>f/ && index($1, "+++++++++") > 0 {n++} END {print n+0}\' "$REPORT_FILE")"\n  UPDATED="$(awk \'$1 ~ /^>f/ && index($1, "+++++++++") == 0 {n++} END {print n+0}\' "$REPORT_FILE")"\n  DELETED="$(awk \'$1 ~ /^\\*deleting/ {n++} END {print n+0}\' "$REPORT_FILE")"\n  rm -f "$REPORT_FILE"\n  log "RESUMEN DE CAMBIOS: nuevos=$ADDED | actualizados=$UPDATED | eliminados=$DELETED"\n  if [[ -f "$TARGET_RASPI/.micropico" ]]; then\n    log "ELIMINACIÓN PREVISTA: .micropico (archivo de configuración de desarrollo no utilizado)."\n  fi\n  if [[ -d "$IMAGE_REPO/Zero" ]]; then\n    log "NOTA: Zero existe en la imagen y se eliminaría de la COPIA durante el proceso completo."\n  else\n    log "NOTA: Zero no existe en la imagen base."\n  fi\n  log "PREVISUALIZACIÓN FINALIZADA. La imagen original no fue modificada."\n  exit 0\nfi\n\nlog "Sincronizando exclusivamente Raspi (sin copiar permisos/fechas de Windows)..."\nlog "Archivos de desarrollo/documentación excluidos."\nrsync -a --delete --itemize-changes "${RSYNC_EXCLUDES[@]}" --no-owner --no-group --no-perms --no-times "$REPO/Raspi/" "$TARGET_RASPI/"\nif [[ -e "$TARGET_RASPI/.micropico" ]]; then\n  log "Eliminando .micropico de la copia de trabajo (archivo de desarrollo no utilizado)..."\n  rm -f -- "$TARGET_RASPI/.micropico"\nfi\n\nif [[ -d "$IMAGE_REPO/Zero" ]]; then\n  log "Eliminando Zero de la copia de trabajo (regla confirmada)..."\n  rm -rf -- "$IMAGE_REPO/Zero"\nfi\n\n# Install a portable GUI starter. The commercial image keeps its venv at\n# /opt/onyx/venv, not under /home/USER/onyxpro/venv.\nlog "Instalando onyx-gui-start.sh corregido (detección de venv + diagnóstico)..."\ninstall -d "$MOUNT_DIR/usr/local/bin" "$MOUNT_DIR/var/log"\ncat > "$MOUNT_DIR/usr/local/bin/onyx-gui-start.sh" <<\'STARTER\'\n#!/bin/bash\nset -Eeuo pipefail\nLOG_FILE=/var/log/onyx-gui-startup.log\nmkdir -p /var/log\nexec >>"$LOG_FILE" 2>&1\nlog() { printf \'[%s] %s\\n\' "$(date \'+%F %T\')" "$*"; }\nfail() { log "ERROR: $*"; exit 1; }\nlog "========== ONYX-Pro GUI START =========="\nlog "UID=$(id -u) | kernel=$(uname -a)"\n\nshopt -s nullglob\nAPP_CANDIDATES=(/home/*/ONYX-Pro/Raspi/GUI/app.py)\n[[ ${#APP_CANDIDATES[@]} -eq 1 ]] || fail "Se esperaba una instalación ONYX-Pro, encontradas: ${#APP_CANDIDATES[@]}"\nAPP_PATH="${APP_CANDIDATES[0]}"\nRASPI_DIR="${APP_PATH%/GUI/app.py}"\nUSER_HOME="${RASPI_DIR%/ONYX-Pro/Raspi}"\nONYX_USER="${USER_HOME##*/}"\nid "$ONYX_USER" >/dev/null 2>&1 || fail "No existe el usuario $ONYX_USER"\n\n# Prefer the known commercial venv; retain portable fallbacks.\nPYTHON=""\nfor candidate in     /opt/onyx/venv/bin/python     "$USER_HOME/onyxpro/venv/bin/python"     "$USER_HOME/ONYX-Pro/venv/bin/python"     "$RASPI_DIR/venv/bin/python"; do\n    if [[ -x "$candidate" ]]; then PYTHON="$candidate"; break; fi\ndone\nif [[ -z "$PYTHON" ]]; then\n    while IFS= read -r candidate; do\n        if [[ -x "${candidate%/pyvenv.cfg}/bin/python" ]]; then\n            PYTHON="${candidate%/pyvenv.cfg}/bin/python"; break\n        fi\n    done < <(find /opt "$USER_HOME" -maxdepth 5 -type f -name pyvenv.cfg -print 2>/dev/null)\nfi\n[[ -n "$PYTHON" ]] || fail "No se encontró Python del entorno virtual. Revisar /opt/onyx/venv y $USER_HOME"\n[[ -f "$APP_PATH" ]] || fail "No existe GUI/app.py: $APP_PATH"\n[[ -x /usr/bin/openvt ]] || fail "Falta /usr/bin/openvt"\n[[ -x /usr/bin/Xorg || -x /usr/lib/xorg/Xorg ]] || fail "No se encontró el ejecutable Xorg"\nXORG="/usr/bin/Xorg"\n[[ -x "$XORG" ]] || XORG="/usr/lib/xorg/Xorg"\n[[ -x /usr/sbin/runuser ]] || fail "Falta /usr/sbin/runuser"\n\nlog "Usuario: $ONYX_USER"\nlog "Proyecto: $RASPI_DIR"\nlog "Python seleccionado: $PYTHON"\n"$PYTHON" --version 2>&1 | while IFS= read -r line; do log "$line"; done\ncd "$RASPI_DIR"\nexport DISPLAY=:0 PYTHONUNBUFFERED=1\n\n# Avoid stale X sockets from an earlier failed start.\nif [[ -S /tmp/.X11-unix/X0 ]] && ! pgrep -f \'Xorg :0\' >/dev/null 2>&1; then\n    rm -f /tmp/.X11-unix/X0 /tmp/.X0-lock\nfi\nlog "Iniciando Xorg en VT2: $XORG"\n/usr/bin/openvt -c 2 -s -- "$XORG" :0 -keeptty -novtswitch -nocursor -logfile /var/log/onyx-xorg.log &\nXORG_LAUNCH_PID=$!\nlog "openvt PID=$XORG_LAUNCH_PID"\n\nX_READY=0\nfor i in {1..45}; do\n    if [[ -S /tmp/.X11-unix/X0 ]] && pgrep -f \'Xorg :0\' >/dev/null 2>&1; then X_READY=1; break; fi\n    if ! kill -0 "$XORG_LAUNCH_PID" 2>/dev/null; then log "openvt terminó antes de iniciar Xorg"; break; fi\n    sleep 1\ndone\n[[ "$X_READY" == 1 ]] || {\n    log "ERROR: Xorg no quedó disponible tras 45 segundos"\n    [[ -f /var/log/onyx-xorg.log ]] && tail -n 80 /var/log/onyx-xorg.log\n    exit 1\n}\nlog "Xorg disponible. Lanzando GUI..."\nexec /usr/sbin/runuser -u "$ONYX_USER" -- /usr/bin/env DISPLAY=:0 PYTHONUNBUFFERED=1 "$PYTHON" -u GUI/app.py\nSTARTER\nchmod 755 "$MOUNT_DIR/usr/local/bin/onyx-gui-start.sh"\n\n# Install missing ARM64 packages during image preparation, not at first boot.\ninstall_graphics_packages_in_image\n\n# Remove any remnants of the failed first-boot graphics installer from older test images.\nlog "Eliminando restos del instalador gráfico de primer arranque, si existen..."\nrm -f "$MOUNT_DIR/usr/local/sbin/onyx-install-graphics-deps.sh"\nrm -f "$MOUNT_DIR/etc/systemd/system/onyx-graphics-deps.service"\nrm -f "$MOUNT_DIR/etc/systemd/system/multi-user.target.wants/onyx-graphics-deps.service"\n\n# Configure the graphical systemd service for the commercial user.\nlog "Configurando onyx-gui.service..."\nSERVICE_DIR="$MOUNT_DIR/etc/systemd/system"\nWANTS_DIR="$SERVICE_DIR/multi-user.target.wants"\nmkdir -p "$WANTS_DIR"\ncat > "$SERVICE_DIR/onyx-gui.service" <<\'UNIT\'\n[Unit]\nDescription=ONYX-Pro Graphical User Interface\nAfter=local-fs.target systemd-user-sessions.service systemd-logind.service\nStartLimitIntervalSec=0\nWants=systemd-user-sessions.service\nConflicts=getty@tty2.service\n\n[Service]\nType=simple\nUser=root\nExecStartPre=/bin/mkdir -p /var/log\nExecStart=/usr/local/bin/onyx-gui-start.sh\nRestart=on-failure\nRestartSec=5\nKillMode=control-group\nTimeoutStartSec=90\nTimeoutStopSec=15\nStandardOutput=journal\nStandardError=journal\n\n[Install]\nWantedBy=multi-user.target\nUNIT\nrm -f "$WANTS_DIR/onyx.service"\nln -sfn /etc/systemd/system/onyx-gui.service "$WANTS_DIR/onyx-gui.service"\nif [[ ! -e "$MOUNT_DIR/etc/systemd/system/default.target" ]]; then\n  ln -sfn /lib/systemd/system/multi-user.target "$MOUNT_DIR/etc/systemd/system/default.target"\nfi\n\nONYX_UID="$(stat -c \'%u\' "$USER_HOME")"\nONYX_GID="$(stat -c \'%g\' "$USER_HOME")"\nchown -R "$ONYX_UID:$ONYX_GID" "$TARGET_RASPI"\n\nlog "Validando archivos esenciales de la GUI..."\nfor f in GUI/app.py GUI/home_screen.py GUI/calibration.py game_session.py controller.py game.py robot.py sensors.py config.py stockfish.py; do\n  [[ -f "$TARGET_RASPI/$f" ]] || die "Falta Raspi/$f."\ndone\nSTARTER="$MOUNT_DIR/usr/local/bin/onyx-gui-start.sh"\nSERVICE="$MOUNT_DIR/etc/systemd/system/onyx-gui.service"\n[[ -x "$STARTER" ]] || die "onyx-gui-start.sh no está instalado o no es ejecutable."\ngrep -q "/opt/onyx/venv/bin/python" "$STARTER" || die "El starter no contempla el venv comercial /opt/onyx/venv."\ngrep -q "/var/log/onyx-gui-startup.log" "$STARTER" || die "El starter no genera el log de diagnóstico."\n[[ "$(head -n 1 "$STARTER")" == "#!/bin/bash" ]] || die "El shebang instalado no está en la primera línea."\nbash -n "$STARTER" || die "El script instalado contiene errores de sintaxis."\n[[ -f "$SERVICE" ]] || die "No se encuentra onyx-gui.service."\n[[ ! -e "$MOUNT_DIR/usr/local/sbin/onyx-install-graphics-deps.sh" ]] || die "Quedó instalador gráfico de primer arranque."\n[[ ! -e "$MOUNT_DIR/etc/systemd/system/onyx-graphics-deps.service" ]] || die "Quedó onyx-graphics-deps.service."\n[[ ! -e "$MOUNT_DIR/etc/systemd/system/multi-user.target.wants/onyx-graphics-deps.service" ]] || die "El servicio gráfico de primer arranque sigue habilitado."\n! grep -q \'onyx-graphics-deps.service\' "$SERVICE" || die "onyx-gui.service todavía depende del instalador gráfico."\ngrep -q \'^User=root$\' "$SERVICE" || die "onyx-gui.service debe ejecutarse como root para iniciar Xorg."\ngrep -q \'^ExecStart=/usr/local/bin/onyx-gui-start.sh$\' "$SERVICE" || die "ExecStart no apunta al script gráfico."\n! grep -q \'^WorkingDirectory=\' "$SERVICE" || die "onyx-gui.service todavía contiene WorkingDirectory fijo."\n! grep -q \'/home/klaus/\\|/home/onyx/\' "$SERVICE" || die "onyx-gui.service contiene una ruta de usuario fija."\n[[ -L "$MOUNT_DIR/etc/systemd/system/multi-user.target.wants/onyx-gui.service" ]] || die "onyx-gui.service no parece habilitado."\n[[ ! -e "$MOUNT_DIR/etc/systemd/system/multi-user.target.wants/onyx.service" ]] || die "El servicio antiguo onyx.service sigue habilitado."\n[[ ! -d "$IMAGE_REPO/Zero" ]] || die "La carpeta Zero sigue presente."\nlog "Propietario Raspi: $(stat -c \'%u:%g\' "$TARGET_RASPI")"\nsync\numount "$MOUNT_DIR"; MOUNTED=0\nlosetup -d "$LOOPDEV"; LOOPDEV=""\nrmdir "$MOUNT_DIR"; trap - EXIT\n\nlog "Ejecutando PiShrink con expansión automática habilitada (sin opción -s)..."\npishrink.sh "$WORK_IMG" "$SHRUNK_IMG"\n[[ -s "$SHRUNK_IMG" ]] || die "PiShrink no generó la imagen reducida."\n\nlog "Creando ZIP..."\n(cd "$(dirname "$ZIP_FILE")" && zip -q -j "$ZIP_FILE" "$SHRUNK_IMG")\nlog "Generando SHA-256..."\n(cd "$(dirname "$ZIP_FILE")" && sha256sum "$(basename "$SHRUNK_IMG")" "$(basename "$ZIP_FILE")" > "$(basename "$SHA256_FILE")")\nlog "Proceso finalizado."\nlog "Imagen de trabajo: $WORK_IMG"\nlog "Imagen reducida: $SHRUNK_IMG"\nlog "ZIP: $ZIP_FILE"\nlog "Hashes: $SHA256_FILE"\n'

def detect_platform():
    """Detect the host OS and the expected image-building backend."""
    if sys.platform.startswith("win"):
        return "Windows", "WSL2 Ubuntu"
    if sys.platform == "darwin":
        return "macOS", "Ubuntu VM requerida"
    return platform.system(), "Linux nativo"

class App:
    def __init__(self, root):
        self.root = root
        self.os_name, self.backend = detect_platform()
        self.repo = tk.StringVar()
        self.old_img = tk.StringVar()
        self.out_dir = tk.StringVar()
        self.version = tk.StringVar(value="1.1.0")
        self.status = tk.StringVar(value="Seleccioná las rutas para comenzar")
        self.root.title(f"{APP_TITLE} | v{APP_VERSION}")
        self.root.geometry("900x760")
        self.root.minsize(680, 560)
        self.root.configure(bg="#11151c")
        self.style()
        self.ui()

    def style(self):
        s = ttk.Style()
        try: s.theme_use("clam")
        except tk.TclError: pass
        s.configure("TEntry", fieldbackground="#202833", foreground="#edf2f7", insertcolor="#ffffff", padding=5)
        s.configure("TButton", font=("Segoe UI", 9), padding=(9, 5))
        s.configure("Accent.TButton", background="#1677d2", foreground="#ffffff", font=("Segoe UI", 9, "bold"), padding=(11, 6))
        s.map("Accent.TButton", background=[("active", "#238be8")])

    def ui(self):
        shell = tk.Frame(self.root, bg="#11151c"); shell.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(shell, bg="#11151c", highlightthickness=0)
        sb = ttk.Scrollbar(shell, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y"); self.canvas.pack(side="left", fill="both", expand=True)
        self.page = tk.Frame(self.canvas, bg="#11151c", padx=22, pady=16)
        self.win = self.canvas.create_window((0, 0), window=self.page, anchor="nw")
        self.page.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self.win, width=e.width))
        self.canvas.bind_all("<MouseWheel>", self.wheel)
        self.build()

    def wheel(self, e):
        delta = int(e.delta / 120) if sys.platform != "darwin" else int(e.delta)
        self.canvas.yview_scroll(-delta, "units")

    def card(self, title, desc):
        f = tk.Frame(self.page, bg="#1a222d", padx=14, pady=11, highlightbackground="#2b3949", highlightthickness=1)
        tk.Label(f, text=title, bg="#1a222d", fg="white", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        tk.Label(f, text=desc, bg="#1a222d", fg="#aab8c7", font=("Segoe UI", 8), wraplength=800, justify="left").pack(anchor="w", pady=(3, 8))
        f.pack(fill="x", pady=(0, 10)); return f

    def pathrow(self, parent, label, var, command, hint=""):
        row = tk.Frame(parent, bg="#1a222d"); row.pack(fill="x", pady=3)
        tk.Label(row, text=label, width=25, anchor="w", bg="#1a222d", fg="#e2eaf2", font=("Segoe UI", 8, "bold")).pack(side="left")
        ttk.Entry(row, textvariable=var).pack(side="left", fill="x", expand=True, padx=6)
        ttk.Button(row, text="Examinar…", command=command).pack(side="right")
        if hint: tk.Label(parent, text=hint, bg="#1a222d", fg="#8798aa", font=("Segoe UI", 7)).pack(anchor="w")

    def build(self):
        p = self.page
        tk.Label(p, text="ONYX-Pro", bg="#11151c", fg="#63b3ff", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        tk.Label(p, text="Image Builder", bg="#11151c", fg="white", font=("Segoe UI", 20, "bold")).pack(anchor="w")
        tk.Label(p, text=f"v{APP_VERSION} | {self.os_name} | Motor: {self.backend}", bg="#11151c", fg="#9aa8b8", font=("Segoe UI", 8)).pack(anchor="w", pady=(0, 12))

        c = self.card("01 · Origen de desarrollo", "Seleccioná la carpeta raíz del repositorio ONYX-Pro. Solo se utilizará Raspi. Zero no se lee ni se compara.")
        self.pathrow(c, "Repositorio ONYX-Pro", self.repo, lambda: self.pick_dir(self.repo), "Debe contener Raspi/ (por ejemplo .../ONYX-Pro/Raspi).")
        c = self.card("02 · Imagen base antigua", "Se copiará a un archivo nuevo. El original no se modifica.")
        self.pathrow(c, "Imagen base (.img)", self.old_img, lambda: self.pick_file(self.old_img))
        c = self.card("03 · Destino", "Elegí una carpeta con espacio libre suficiente para una copia completa, la imagen reducida y el ZIP.")
        self.pathrow(c, "Carpeta de salida", self.out_dir, lambda: self.pick_dir(self.out_dir))
        row = tk.Frame(c, bg="#1a222d"); row.pack(fill="x", pady=4)
        tk.Label(row, text="Versión", bg="#1a222d", fg="#e2eaf2", font=("Segoe UI", 8, "bold")).pack(side="left")
        ttk.Entry(row, textvariable=self.version, width=16).pack(side="left", padx=8)

        c = self.card("04 · Reglas automáticas", "La previsualización monta la imagen antigua en solo lectura y compara Raspi sin modificarla. El proceso completo sincroniza Raspi y elimina archivos obsoletos, aplicando las exclusiones configuradas. Zero se elimina de la copia de trabajo.")
        tk.Label(c, text="✓ Solo Raspi del repositorio\n✓ Comparación previa sin modificar la imagen\n✓ Sincronización espejo de Raspi\n✓ Eliminar Zero de la copia\n✓ Auditar e instalar dependencias Python ausentes\n✓ Comprobar Tkinter, Xorg, libinput táctil y Stockfish\n✓ Proteger calibration.json\n✓ Configurar permisos sudoers de apagado/reinicio\n✓ Instalar y validar onyx-gui.service + GUI\n✓ PiShrink + ZIP .img.zip + SHA256SUMS", bg="#1a222d", fg="#c2d0de", justify="left", font=("Segoe UI", 8)).pack(anchor="w")
        tk.Label(p, text="IMPORTANTE: revisá el registro. El proceso completo modifica únicamente la copia de trabajo, nunca la imagen base original.", bg="#11151c", fg="#f0c477", font=("Segoe UI", 8), wraplength=820, justify="left").pack(anchor="w", pady=(0, 10))

        actions = tk.Frame(p, bg="#11151c"); actions.pack(fill="x")
        ttk.Button(actions, text="Previsualizar cambios (solo lectura)", style="Accent.TButton", command=self.preview).pack(side="left")
        ttk.Button(actions, text="Ejecutar proceso completo", command=self.run_full).pack(side="left", padx=7)
        ttk.Button(actions, text="Limpiar", command=self.clear).pack(side="left")
        self.progress = ttk.Progressbar(p, mode="indeterminate"); self.progress.pack(fill="x", pady=(12, 5))
        tk.Label(p, textvariable=self.status, bg="#11151c", fg="#9aa8b8", font=("Segoe UI", 8)).pack(anchor="w")
        self.log = tk.Text(p, height=12, bg="#0b1016", fg="#c9d5e2", insertbackground="white", font=("Consolas", 8), relief="flat", wrap="word")
        self.log.pack(fill="both", expand=True, pady=(8, 0))
        self.log.insert("end", "Los mensajes y resultados aparecerán aquí.\n"); self.log.configure(state="disabled")

    def pick_dir(self, var):
        x = filedialog.askdirectory()
        if x: var.set(x)

    def pick_file(self, var):
        x = filedialog.askopenfilename(filetypes=[("Imagen de disco", "*.img"), ("Todos", "*.*")])
        if x: var.set(x)

    def log_line(self, line):
        self.log.configure(state="normal"); self.log.insert("end", line + "\n"); self.log.see("end"); self.log.configure(state="disabled")

    def validate(self):
        repo = Path(self.repo.get()).expanduser() if self.repo.get().strip() else None
        old = Path(self.old_img.get()).expanduser() if self.old_img.get().strip() else None
        out = Path(self.out_dir.get()).expanduser() if self.out_dir.get().strip() else None
        version = self.version.get().strip()
        errors = []
        if repo is None or not (repo / "Raspi").is_dir(): errors.append("El repositorio debe contener Raspi/.")
        if old is None or not old.is_file(): errors.append("Seleccioná una imagen base .img existente.")
        if out is None or not out.is_dir(): errors.append("Seleccioná una carpeta de salida existente.")
        if not version or any(ch not in "0123456789.-" for ch in version): errors.append("Versión inválida. Ejemplo: 1.1.0.")
        if errors:
            messagebox.showerror("Revisá los datos", "\n\n".join(errors)); return None
        stem = f"ONYX-Pro_Raspberry_Software_v{version}"
        work, shrunk, zipf = out / f"{stem}_Working.img", out / f"{stem}_Shrunk.img", out / f"{stem}.img.zip"
        sums = out / f"{stem}_SHA256SUMS"
        for f in (work, shrunk, zipf, sums):
            if f.exists():
                messagebox.showerror("Destino existente", f"Ya existe:\n{f}\n\nElegí otra carpeta o retiralo manualmente."); return None
        return repo.resolve(), old.resolve(), work, shrunk, zipf, version

    def backend_command(self, vals, mode):
        repo, old, work, shrunk, zipf, version = vals
        if sys.platform.startswith("win"):
            wsl = shutil.which("wsl.exe") or shutil.which("wsl")
            if not wsl: raise RuntimeError("No se encontró wsl.exe. Instalá WSL2 con Ubuntu.")
            def wp(path):
                # Normalize Windows backslashes before passing the argument to WSL.
                # PowerShell/WSL may otherwise strip separators in paths such as C:\\Users\\...
                win_path = str(path).replace("\\", "/")
                r = subprocess.run(
                    [wsl, "-d", "Ubuntu-24.04", "--", "wslpath", "-a", win_path],
                    capture_output=True, text=True, encoding="utf-8", errors="replace"
                )
                if r.returncode:
                    detail = (r.stderr or r.stdout).strip()
                    raise RuntimeError(
                        "No se pudo convertir la ruta a WSL: " + str(path) +
                        (("\\n" + detail) if detail else "")
                    )
                converted = r.stdout.strip()
                if not converted.startswith("/"):
                    raise RuntimeError(
                        "WSL devolvió una ruta no válida para: " + str(path) +
                        "\\nResultado: " + converted
                    )
                return converted
            paths = [wp(repo), wp(old), wp(work), wp(shrunk), wp(zipf)]
            quoted = " ".join("'" + x.replace("'", "'\\''") + "'" for x in paths + [version, mode])
            # Both modes mount a disk image. Preview mounts it read-only, but still needs sudo.
            return [wsl, "-d", "Ubuntu-24.04", "--", "/bin/bash", "-lc",
                    "sudo -S -p '' /bin/bash -s -- " + quoted]

        if sys.platform == "darwin":
            raise RuntimeError("En macOS, ejecutá esta aplicación dentro de una VM Ubuntu con la carpeta compartida montada. macOS no monta ext4 de forma nativa.")
        args = ["/bin/bash", "-s", "--", str(repo), str(old), str(work), str(shrunk), str(zipf), version, mode]
        return ["sudo", "-S", "-p", "", *args]

    def execute(self, mode):
        vals = self.validate()
        if not vals: return
        if mode == "full":
            msg = ("Se creará una copia de la imagen antigua y se actualizará SOLO Raspi.\\n"
                   "Se eliminará Zero de la copia si existe. Los archivos ausentes en el repositorio Raspi "
                   "se eliminarán del destino según las exclusiones configuradas.\\n\\n"
                   "Después se instalará onyx-gui.service y se validará la GUI. Luego PiShrink, ZIP .img.zip y SHA256SUMS.\\n\\n¿Continuar?")
        else:
            msg = "Se montará la imagen base antigua SOLO EN LECTURA y se comparará Raspi con rsync --dry-run. No se copiará ni eliminará ningún archivo. Ubuntu solicitará la contraseña para montar la imagen.\\n\\n¿Continuar?"
        if not messagebox.askyesno("Confirmar", msg): return

        password = None
        password = simpledialog.askstring(
            "Permisos de Ubuntu",
            ("Para inspeccionar la imagen, Ubuntu necesita permisos de administrador. "
             "En esta previsualización la imagen se monta SOLO EN LECTURA."
             if mode == "preview" else
             "Para modificar la copia de trabajo, Ubuntu necesita permisos de administrador.")
            + "\\n\\nIntroducí tu contraseña de Ubuntu (no la de Windows):",
            show="*",
            parent=self.root
        )
        if password is None: return
        if not password:
            messagebox.showwarning("Contraseña requerida", "No ingresaste la contraseña de Ubuntu.")
            return

        try: command = self.backend_command(vals, "sync" if mode == "full" else "preview")
        except Exception as e:
            messagebox.showerror("Backend no disponible", str(e)); return
        self.progress.start(10); self.status.set("Ejecutando en el entorno Linux…")
        self.log_line(f"--- {mode.upper()} ---")
        threading.Thread(target=self.worker, args=(command, password), daemon=True).start()

    def worker(self, command, password=None):
        try:
            # Binary pipes prevent Windows text mode from translating LF to CRLF.
            # Bash would otherwise parse "pipefail\\r" as an invalid option.
            proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=False, bufsize=0)
            assert proc.stdin and proc.stdout
            if password is not None:
                proc.stdin.write(password.encode("utf-8") + b"\n")
            proc.stdin.write(WORKER.encode("utf-8"))
            proc.stdin.close()
            for raw_line in proc.stdout:
                line = raw_line.decode("utf-8", errors="replace")
                self.root.after(0, self.log_line, line.rstrip())
            code = proc.wait()
            self.root.after(0, self.finish, code)
        except Exception as e:
            self.root.after(0, self.finish_error, str(e))

    def finish(self, code):
        self.progress.stop()
        if code == 0:
            self.status.set("Proceso terminado correctamente")
            messagebox.showinfo(APP_TITLE, "La operación terminó correctamente. Revisá el registro.")
        else:
            self.status.set(f"Error del backend: código {code}")
            messagebox.showerror(APP_TITLE, f"El proceso terminó con código {code}. Revisá el registro.")

    def finish_error(self, error):
        self.progress.stop(); self.status.set("Error al ejecutar")
        self.log_line("[ERROR] " + error); messagebox.showerror(APP_TITLE, error)

    def preview(self): self.execute("preview")
    def run_full(self):
        if sys.platform == "darwin":
            messagebox.showinfo("macOS", "Ejecutá esta aplicación dentro de una VM Ubuntu. Luego podremos habilitar el backend Linux.")
            return
        self.execute("full")

    def clear(self):
        self.repo.set(""); self.old_img.set(""); self.out_dir.set(""); self.status.set("Selección limpiada")


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()

if __name__ == "__main__":
    main()
