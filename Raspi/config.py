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
# GAME SPEED PROFILES (persistencia en Raspberry Pi)
# ======================================================================

GAME_SETTINGS_FILE = Path(__file__).resolve().parent / "game_settings.json"
GAME_SPEED_DEFAULT = "HIGH"

# Valores iniciales LOW: equivalen al antiguo 50%, pero ahora son
# independientes y editables. No se consideran validados mecánicamente.
DEFAULT_LOW_PROFILE = {
    "j1_speed": 27500,
    "j1_acceleration": 10000,
    "j2_speed": 27500,
    "j2_acceleration": 10000,
    "z_speed": 27500,
    "z_acceleration": 40000,
}

PROFILE_LIMITS = {
    "j1_speed": (1000, 55000),
    "j1_acceleration": (1000, 20000),
    "j2_speed": (1000, 55000),
    "j2_acceleration": (1000, 20000),
    "z_speed": (1000, 55000),
    "z_acceleration": (2000, 100000),
}

def _read_game_settings():
    try:
        with GAME_SETTINGS_FILE.open("r", encoding="utf-8") as file:
            data = json.load(file)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}

def load_game_speed():
    """Carga HIGH/LOW; HIGH es el valor seguro por defecto."""
    value = str(_read_game_settings().get("game_speed", GAME_SPEED_DEFAULT)).strip().upper()
    return value if value in ("HIGH", "LOW") else GAME_SPEED_DEFAULT

def save_game_speed(value):
    """Guarda la preferencia sin sobrescribir el perfil LOW."""
    value = str(value).strip().upper()
    if value not in ("HIGH", "LOW"):
        raise ValueError("game_speed must be HIGH or LOW")
    data = _read_game_settings()
    data["game_speed"] = value
    GAME_SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    temporary = GAME_SETTINGS_FILE.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    temporary.replace(GAME_SETTINGS_FILE)

def load_low_profile():
    """Carga LOW y valida cada parámetro; usa defaults si faltan o son inválidos."""
    stored = _read_game_settings().get("low_profile", {})
    result = dict(DEFAULT_LOW_PROFILE)
    if isinstance(stored, dict):
        for key, limits in PROFILE_LIMITS.items():
            try:
                value = int(stored.get(key, result[key]))
                if limits[0] <= value <= limits[1]:
                    result[key] = value
            except (TypeError, ValueError):
                pass
    return result

def save_low_profile(profile):
    """Valida y guarda los seis parámetros LOW de forma atómica."""
    if not isinstance(profile, dict):
        raise ValueError("LOW profile must be a dictionary")
    clean = {}
    for key, limits in PROFILE_LIMITS.items():
        value = int(profile[key])
        if not limits[0] <= value <= limits[1]:
            raise ValueError(f"{key} must be between {limits[0]} and {limits[1]}")
        clean[key] = value
    data = _read_game_settings()
    data.setdefault("game_speed", GAME_SPEED_DEFAULT)
    data["low_profile"] = clean
    GAME_SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    temporary = GAME_SETTINGS_FILE.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    temporary.replace(GAME_SETTINGS_FILE)
    return clean
