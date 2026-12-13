# =======================================================================
#                         ONYX-Pro
# Archivo: game_session.py
#
# Coordinador de partidas para la interfaz gráfica.
# La GUI inicia este módulo cuando el usuario pulsa START GAME.
# =======================================================================

from threading import Event, Lock, Thread
import traceback

import sensors

from robot import (
    initialize_serial,
    initialize_robot,
    do_homing,
    HomingError,
    reset_capture_board,
    shutdown_robot,
    set_game_speed,
)

from stockfish import (
    initialize_stockfish,
    shutdown_stockfish,
)

from game import (
    create_board,
    sensor_occupancy_from_board,
    is_game_over,
    get_result,
)

from controller import run_game_loop
from config import load_game_speed, load_low_profile


class GameSession:
    """Ejecuta la inicialización y la partida fuera del hilo de Tkinter."""

    def __init__(
        self,
        on_status=None,
        on_turn=None,
        on_finished=None,
        on_error=None,
        on_power_ready=None,
        on_home_ready=None,
        on_validation_status=None,
        on_promotion=None,
        on_homing_failed=None,
    ):
        self.on_status = on_status
        self.on_turn = on_turn
        self.on_finished = on_finished
        self.on_error = on_error
        self.on_power_ready = on_power_ready
        self.on_home_ready = on_home_ready
        self.on_validation_status = on_validation_status
        self.on_promotion = on_promotion
        self.on_homing_failed = on_homing_failed

        self._thread = None
        self._lock = Lock()
        self._stop_event = Event()
        self._board_confirmation_event = Event()
        self._promotion_event = Event()
        self._promotion_result = None
        self._power_action = None
        self._home_requested = False

    def _notify(self, callback, *args):
        """Notifica a la GUI sin permitir que un callback rompa la sesión."""
        if callback is None:
            return

        try:
            callback(*args)
        except Exception:
            traceback.print_exc()

    def start(self, player_color):
        """
        Inicia una partida en un hilo independiente.

        player_color debe ser 'WHITE' o 'BLACK'.
        Devuelve False si ya hay una sesión en ejecución.
        """
        color = str(player_color).strip().upper()

        if color not in ("WHITE", "BLACK"):
            raise ValueError("player_color must be 'WHITE' or 'BLACK'.")

        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return False

            self._stop_event.clear()
            self._board_confirmation_event.clear()
            self._promotion_event.clear()
            self._promotion_result = None
            self._power_action = None
            self._home_requested = False
            self._thread = Thread(
                target=self._run,
                args=(color,),
                name="ONYX-GameSession",
                daemon=True,
            )
            self._thread.start()

        return True

    def is_running(self):
        return self._thread is not None and self._thread.is_alive()

    def request_power_action(self, action):
        """Solicita apagar/reiniciar después de terminar la acción mecánica actual."""
        if action not in ("shutdown", "restart"):
            raise ValueError("action must be 'shutdown' or 'restart'.")

        with self._lock:
            if self._thread is None or not self._thread.is_alive():
                return False
            if self._power_action is not None or self._home_requested:
                return False
            self._power_action = action
            self._stop_event.set()
            return True

    def request_home_action(self):
        """Solicita volver a HOME después de completar la acción segura actual."""
        with self._lock:
            if self._thread is None or not self._thread.is_alive():
                return False
            if self._power_action is not None or self._home_requested:
                return False
            self._home_requested = True
            self._stop_event.set()
            return True

    def stop_requested(self):
        return self._stop_event.is_set()

    def confirm_board_and_start(self):
        """Autoriza el inicio solo después de que la GUI muestre BOARD READY."""
        if not self.is_running() or self.stop_requested():
            return False
        self._board_confirmation_event.set()
        return True

    def request_promotion(self, promotion_info):
        """Pause the game worker until the GUI confirms the physical promotion."""
        if self.stop_requested():
            self._check_stop_request()

        self._promotion_result = None
        self._promotion_event.clear()
        self._notify(self.on_promotion, promotion_info)

        while not self._promotion_event.wait(timeout=0.1):
            self._check_stop_request()

        self._check_stop_request()
        return self._promotion_result

    def confirm_promotion(self, promotion_suffix):
        """Resume the worker after the player replaces the pawn and confirms."""
        if promotion_suffix not in ("q", "r", "b", "n"):
            return False
        if not self.is_running() or self.stop_requested():
            return False

        self._promotion_result = promotion_suffix
        self._promotion_event.set()
        return True

    def _check_stop_request(self):
        sensors.check_session_stop(self.stop_requested)

    def _run(self, player_color):
        hardware_started = False
        homing_failure = None

        try:
            # 1. Comunicación USB y calibración persistente.
            self._notify(self.on_status, "INITIALIZING SYSTEM")
            initialize_serial()
            hardware_started = True
            self._check_stop_request()

            # 2. Preparar Stockfish y el botón físico.
            initialize_stockfish()
            self._check_stop_request()
            sensors.init_button()
            self._check_stop_request()

            # 3. Crear la posición inicial y preparar el robot.
            board = create_board()
            initialize_robot()
            self._check_stop_request()

            # 4. Homing.
            self._notify(self.on_status, "HOMING IN PROGRESS")
            do_homing()

            # Aplicar la preferencia persistente solo después del homing.
            # HIGH restaura exactamente los valores originales del firmware.
            selected_game_speed = load_game_speed()
            low_profile = load_low_profile() if selected_game_speed == "LOW" else None
            set_game_speed(selected_game_speed, low_profile)
            print(f"Game speed selected: {selected_game_speed}")

            # Las solicitudes se atienden después de completar el homing.
            self._check_stop_request()
            sensors.check_shutdown_request()

            # 5. Determinar quién juega con blancas.
            #    El tablero estándar de python-chess comienza con blancas.
            human_turn = player_color == "WHITE"
            mirror_coordinates = human_turn

            # 6. Inicializar y validar los 64 sensores.
            self._notify(self.on_status, "CHECKING CHESSBOARD")
            expected_state = sensor_occupancy_from_board(
                board,
                mirror_coordinates,
            )
            confirmed_state = sensors.initialize_and_validate_sensors(
                expected_state,
                stop_requested_callback=self.stop_requested,
                validation_status_callback=lambda status: self._notify(
                    self.on_validation_status, status
                ),
                confirmation_event=self._board_confirmation_event,
            )

            # 7. Mostrar el primer turno e iniciar la partida.
            change_history = []
            self._notify(self.on_status, "GAME IN PROGRESS")

            run_game_loop(
                board,
                human_turn,
                mirror_coordinates,
                confirmed_state,
                change_history,
                turn_callback=lambda turn: self._notify(self.on_turn, turn),
                stop_requested_callback=self.stop_requested,
                promotion_callback=self.request_promotion,
            )

            if is_game_over(board):
                self._notify(self.on_finished, get_result(board))
            else:
                self._notify(self.on_finished, "Game session ended.")

        except sensors.SessionStopRequested:
            if self._home_requested:
                self._notify(self.on_status, "RETURNING TO HOME")
            else:
                self._notify(self.on_status, "SAFE POWER ACTION REQUESTED")

        except HomingError as error:
            traceback.print_exc()
            homing_failure = {
                "axis": error.axis,
                "message": str(error),
            }

        except sensors.ShutdownRequested:
            self._notify(self.on_status, "SHUTDOWN REQUESTED")
            self._notify(
                self.on_error,
                "The physical button requested a system shutdown.",
            )

        except Exception as error:
            traceback.print_exc()
            self._notify(self.on_error, str(error))

        finally:
            # Si la sesión no llegó a iniciar el hardware, no hay nada que cerrar.
            # En caso de error o salida, dejamos los periféricos en estado seguro.
            if hardware_started:
                # El movimiento ya terminó en un punto seguro. Reiniciar el
                # contador antes de que shutdown_robot cierre el puerto serie.
                if self._home_requested:
                    try:
                        reset_capture_board()
                    except Exception:
                        traceback.print_exc()

                self._safe_shutdown()

            if self._power_action is not None:
                self._notify(self.on_power_ready, self._power_action)

            if self._home_requested:
                self._notify(self.on_home_ready)

            # The GUI is notified only after serial and motor cleanup has finished.
            if homing_failure is not None:
                self._notify(self.on_homing_failed, homing_failure)

    @staticmethod
    def _safe_shutdown():
        """Cierra sensores, Stockfish y robot, intentando completar cada paso."""
        shutdown_steps = (
            sensors.shutdown_sensors,
            shutdown_stockfish,
            shutdown_robot,
        )

        for close_function in shutdown_steps:
            try:
                close_function()
            except Exception:
                traceback.print_exc()
