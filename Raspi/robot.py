# =======================================================================
#                         🔹 O N Y X - P R O 🔹
# =======================================================================
#  Archivo   : robot.py
#  Autor     : Klaus Michalsky
#  Fecha     : Oct-2026
# -----------------------------------------------------------------------
#  ▫️ DESCRIPCIÓN
#     - Comunicación con el RP2040
#     - Detección del puerto serie
#     - Envío y recepción de comandos
#     - Reset y homing del robot
# =======================================================================

import glob  # glob es un módulo de Python que permite buscar archivos

# o rutas que coincidan con un patrón. Es decir, para encontrar automáticamente el puerto donde Linux detectó el RP2040.
import time
import json
import os
from pathlib import Path
import serial

from config import BAUDRATE, SERIAL_TIMEOUT

# =========================
# SERIAL INIT
# =========================

SERIAL_PORT = None
ser = None

# Stored locally on the Raspberry Pi, outside Git version control.
CALIBRATION_FILE = Path(__file__).resolve().parent / "calibration.json"
Z_STEPS_MIN = 3000
Z_STEPS_MAX = 3600
Z_STEPS_DEFAULT = 3300
HOMING_TIMEOUT = 50.0  # 15 s J1 + 15 s J2 + 12 s Z, with communication margin


class HomingError(RuntimeError):
    """Raised when the RP2040 reports or fails to complete the homing sequence."""

    def __init__(self, axis, message):
        self.axis = axis
        super().__init__(message)


def load_calibration():
    """Load persistent calibration. Return None when no file exists."""
    if not CALIBRATION_FILE.exists():
        return None

    try:
        data = json.loads(CALIBRATION_FILE.read_text(encoding="utf-8"))
        x = float(data["offset_x"])
        y = float(data["offset_y"])
        z = int(data["z_steps_down"])
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError) as error:
        raise RuntimeError(f"Calibration file is invalid: {error}") from error

    if not (-145.0 <= x <= -135.0 and 116.0 <= y <= 126.0):
        raise RuntimeError("Stored XY calibration is outside the permitted range.")
    if not (Z_STEPS_MIN <= z <= Z_STEPS_MAX):
        raise RuntimeError("Stored Z calibration is outside the permitted range.")

    return {"offset_x": x, "offset_y": y, "z_steps_down": z}


def save_calibration(offset_x, offset_y, z_steps_down):
    """Atomically save all three confirmed calibration values on the Pi."""
    data = {
        "offset_x": round(float(offset_x), 2),
        "offset_y": round(float(offset_y), 2),
        "z_steps_down": int(z_steps_down),
    }
    if not (-145.0 <= data["offset_x"] <= -135.0):
        raise ValueError("OFFSET X is outside the permitted range.")
    if not (116.0 <= data["offset_y"] <= 126.0):
        raise ValueError("OFFSET Y is outside the permitted range.")
    if not (Z_STEPS_MIN <= data["z_steps_down"] <= Z_STEPS_MAX):
        raise ValueError("Z STEPS DOWN is outside the permitted range.")

    CALIBRATION_FILE.parent.mkdir(parents=True, exist_ok=True)
    temporary = CALIBRATION_FILE.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(data, indent=4) + "\n", encoding="utf-8")
    os.replace(temporary, CALIBRATION_FILE)


def apply_saved_calibration():
    """Apply stored values to the RP2040 immediately after serial connection."""
    data = load_calibration()
    if data is None:
        print("No saved calibration found; RP2040 factory defaults remain active.")
        return

    set_offsets(data["offset_x"], data["offset_y"])
    set_z_steps(data["z_steps_down"])
    print("Saved XY/Z calibration applied to RP2040.")


def check_shutdown_request():
    """Comprueba si se solicitó apagar la Raspberry Pi."""

    import sensors

    sensors.check_shutdown_request()


def initialize_serial():
    """Detecta el puerto USB e inicia la conexión serie con el RP2040."""

    global SERIAL_PORT, ser

    if ser is not None and ser.is_open:
        return

    ports = glob.glob("/dev/ttyACM*") + glob.glob("/dev/ttyUSB*")

    if not ports:
        raise RuntimeError("No se encontró RP2040 conectado")

    SERIAL_PORT = ports[0]

    print("Usando puerto:", SERIAL_PORT)
    print("🤖 Iniciando ONYX-Pro...")

    ser = serial.Serial(
        SERIAL_PORT,
        BAUDRATE,
        timeout=SERIAL_TIMEOUT,
    )

    time.sleep(2)
    apply_saved_calibration()


# =========================
# RESET ROBOT
# =========================


def reset_robot():
    ser.write(b"RESET\n")
    time.sleep(0.5)
    ser.reset_input_buffer()


# =========================
# SEND COMMAND
# =========================
def send_to_robot(cmd):
    print(f"📤 Enviando al RP2040: [{cmd}]")
    ser.write((cmd + "\n").encode())
    # encode() convierte el texto en bytes


# "e2e4\n"
#       ↓ encode()
# b"e2e4\n"
# ser.write() envía solo bytes al RP2040 a través del puerto serial.


# =========================
# LIMPIAR BUFFER SERIE
# =========================


def clear_input_buffer():
    """Descarta mensajes pendientes en la entrada serie del RP2040."""
    ser.reset_input_buffer()


# =========================
# INICIALIZAR ROBOT
# =========================
def initialize_robot():
    """Reinicia el RP2040 y prepara el contador de capturas."""

    print("Reset RP2040...")
    reset_robot()

    # Esperar a que el RP2040 esté listo.
    time.sleep(1)

    # Reiniciar el contador del Capture-Board.
    send_to_robot("CAPTURERESET")



def reset_capture_board():
    """Reinicia el contador de capturas antes de cerrar la sesión serie."""
    if ser is None or not ser.is_open:
        raise RuntimeError("Cannot reset Capture Board: serial connection is not open.")

    send_to_robot("CAPTURERESET")
    ser.flush()
    print("Capture Board counter reset command sent.")


# =========================
# LEER RESPUESTA SERIE
# =========================


def read_robot_line():
    """Lee y muestra una línea recibida del RP2040."""

    line = ser.readline().decode(errors="ignore").strip()

    if line:
        print("RP2040:", line)

    return line


# =========================
# CONFIGURACIÓN DE OFFSETS
# =========================


def get_offsets():
    """Consulta los offsets actuales del RP2040."""

    send_to_robot("GET_OFFSETS")
    ser.flush()

    deadline = time.monotonic() + 3

    while time.monotonic() < deadline:

        line = read_robot_line()

        if line.startswith("OFFSETS X="):
            try:
                values = line.replace("OFFSETS ", "").split()

                offset_x = float(values[0].split("=")[1])
                offset_y = float(values[1].split("=")[1])

                return offset_x, offset_y

            except (ValueError, IndexError):
                raise RuntimeError("Respuesta de offsets inválida")

    raise TimeoutError("El RP2040 no respondió a GET_OFFSETS")


def set_offsets(offset_x, offset_y):
    """Envía nuevos offsets al RP2040."""

    command = f"SET_OFFSETS {offset_x:.2f} {offset_y:.2f}"

    send_to_robot(command)
    ser.flush()

    deadline = time.monotonic() + 3

    while time.monotonic() < deadline:

        line = read_robot_line()

        if line.startswith("OFFSETS OK"):
            return True

        if line.startswith("ERROR"):
            raise RuntimeError(line)

    raise TimeoutError("El RP2040 no confirmó SET_OFFSETS")


def get_z_steps():
    """Read the active Z down-step value from the RP2040."""
    send_to_robot("GET_Z_STEPS")
    ser.flush()
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        line = read_robot_line()
        if line.startswith("Z_STEPS="):
            try:
                value = int(line.split("=", 1)[1])
            except ValueError as error:
                raise RuntimeError("Invalid Z steps response") from error
            if not Z_STEPS_MIN <= value <= Z_STEPS_MAX:
                raise RuntimeError(f"RP2040 returned Z steps outside range: {value}")
            return value
        if line.startswith("ERROR"):
            raise RuntimeError(line)
    raise TimeoutError("RP2040 did not respond to GET_Z_STEPS")


def set_z_steps(value):
    """Set the active Z down-step value on the RP2040."""
    value = int(value)
    if not Z_STEPS_MIN <= value <= Z_STEPS_MAX:
        raise ValueError("Z STEPS DOWN is outside the permitted range.")
    send_to_robot(f"SET_Z_STEPS {value}")
    ser.flush()
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        line = read_robot_line()
        if line.startswith("Z_STEPS OK"):
            return True
        if line.startswith("ERROR"):
            raise RuntimeError(line)
    raise TimeoutError("RP2040 did not confirm SET_Z_STEPS")


# =========================
# WAIT DONE
# =========================


def wait_done():

    while True:

        line = read_robot_line()

        if line and "DONE" in line:
            break


# =========================
# HOMING
# =========================


def do_homing():
    """Run homing and fail explicitly instead of waiting forever for DONE."""
    if ser is None or not ser.is_open:
        raise HomingError("UNKNOWN", "Serial connection is not available for homing.")

    print("🤖 Enviando HOMING...")
    ser.write(b"HOMING\n")
    ser.flush()
    deadline = time.monotonic() + HOMING_TIMEOUT

    while time.monotonic() < deadline:
        line = read_robot_line()
        if not line:
            continue

        if line == "DONE":
            print("✅ HOMING COMPLETO")
            return True

        if line.startswith("HOMING ERROR "):
            axis = line.rsplit(" ", 1)[-1].strip().upper()
            if axis not in ("J1", "J2", "Z"):
                axis = "UNKNOWN"
            raise HomingError(axis, f"{axis} AXIS HOMING FAILED")

        if line.startswith("ERROR"):
            raise HomingError("UNKNOWN", f"RP2040 reported a homing error: {line}")

    # The RP2040 may still be running a homing state. Explicitly abort it before
    # the session cleanup closes the serial port. This does not assign a new zero.
    try:
        send_to_robot("HOMING_ABORT")
        ser.flush()
    except Exception as error:
        print(f"⚠️ Could not send HOMING_ABORT: {error}")

    raise HomingError(
        "UNKNOWN",
        f"The RP2040 did not complete homing within {HOMING_TIMEOUT:.0f} seconds.",
    )


def set_game_speed(mode, low_profile=None):
    """Aplica HIGH original o envía los seis parámetros independientes de LOW."""
    mode = str(mode).strip().upper()
    if mode not in ("HIGH", "LOW"):
        raise ValueError("Game speed must be HIGH or LOW")
    if ser is None or not ser.is_open:
        raise RuntimeError("Serial connection is not available for game speed setup")

    if mode == "HIGH":
        command = "GAMESPEED HIGH"
    else:
        if not isinstance(low_profile, dict):
            raise ValueError("LOW profile is required")
        keys = ("j1_speed", "j1_acceleration", "j2_speed",
                "j2_acceleration", "z_speed", "z_acceleration")
        values = [int(low_profile[key]) for key in keys]
        command = "GAMESPEED LOW " + " ".join(str(value) for value in values)

    ser.reset_input_buffer()
    send_to_robot(command)
    ser.flush()
    deadline = time.monotonic() + 3.0
    expected = f"GAME SPEED OK {mode}"

    while time.monotonic() < deadline:
        line = read_robot_line()
        if line == expected:
            return True
        if line.startswith("ERROR GAMESPEED"):
            raise RuntimeError(f"RP2040 rejected game speed: {line}")

    raise TimeoutError(f"RP2040 did not confirm game speed {mode}")


# =========================
# WAIT ANY
# =========================


def wait_any(*expected):

    while True:

        line = read_robot_line()

        if line and any(e in line for e in expected):
            return


# =========================
# SHUTDOWN
# =========================


def shutdown_robot():
    try:
        if ser.is_open:
            ser.write(b"MOTOROFF\n")
            ser.flush()
            time.sleep(0.2)
    except Exception as e:
        print(f"⚠️ Error al apagar los motores: {e}")
    finally:
        try:
            if ser.is_open:
                ser.close()
        except Exception:
            pass


def execute_robot_move(robot_move, capture_square=None, from_square=None):
    if capture_square is not None and from_square is not None:
        destination_square = robot_move[2:4]

        send_to_robot(f"REMOVE {capture_square} {from_square} {destination_square}")
        wait_any("MOVE DONE", "CAPTURE DONE")
        print("✅ Captura completada")

    else:
        send_to_robot(robot_move)
        wait_done()
