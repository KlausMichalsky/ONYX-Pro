# =======================================================================
#                         🔹 O N Y X - P R O 🔹
# =======================================================================
#  Archivo   : config.py
#  Autor     : Klaus Michalsky
#  Fecha     : Oct-2026
# -----------------------------------------------------------------------
#  ▫️ DESCRIPCIÓN
#     - Configuración general de ONYX-Pro
#     - Comunicación serie USB con RP2040
#     - Configuración de Stockfish
# =======================================================================


# =======================================================================
# SERIAL / RP2040
# =======================================================================

BAUDRATE = 115200
SERIAL_TIMEOUT = 1  # espera 1 segundo si no hay respuesta del RP2040


# =======================================================================
# STOCKFISH
# =======================================================================

STOCKFISH_PATH = "/usr/games/stockfish"
THINK_TIME = 0.1


import json
from pathlib import Path


# ======================================================================
# GAME SPEED (preferencia persistente)
# ======================================================================

GAME_SETTINGS_FILE = Path(__file__).resolve().parent / "game_settings.json"
GAME_SPEED_DEFAULT = "HIGH"

def load_game_speed():
    """Carga HIGH/LOW; usa HIGH si el archivo aún no existe o es inválido."""
    try:
        with GAME_SETTINGS_FILE.open("r", encoding="utf-8") as file:
            value = json.load(file).get("game_speed", GAME_SPEED_DEFAULT)
        value = str(value).strip().upper()
        return value if value in ("HIGH", "LOW") else GAME_SPEED_DEFAULT
    except (OSError, ValueError, TypeError, AttributeError):
        return GAME_SPEED_DEFAULT

def save_game_speed(value):
    """Guarda la preferencia de velocidad de juego en la Raspberry Pi."""
    value = str(value).strip().upper()
    if value not in ("HIGH", "LOW"):
        raise ValueError("game_speed must be HIGH or LOW")
    with GAME_SETTINGS_FILE.open("w", encoding="utf-8") as file:
        json.dump({"game_speed": value}, file, indent=2)
