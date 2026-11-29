# =======================================================================
#                         ONYX-Pro
# Archivo: game_session.py
#
# Coordinador de partidas para la interfaz gráfica.
# La GUI inicia este módulo cuando el usuario pulsa START GAME.
# =======================================================================

from threading import Lock, Thread
import traceback

import sensors

from robot import (
    initialize_serial,
    initialize_robot,
    do_homing,
    shutdown_robot,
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


class GameSession:
    """Ejecuta la inicialización y la partida fuera del hilo de Tkinter."""

    def __init__(
        self,
        on_status=None,
        on_turn=None,
        on_finished=None,
        on_error=None,
    ):
        self.on_status = on_status
        self.on_turn = on_turn
        self.on_finished = on_finished
        self.on_error = on_error

        self._thread = None
        self._lock = Lock()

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

    def _run(self, player_color):
        hardware_started = False

        try:
            # 1. Comunicación USB y calibración persistente.
            self._notify(self.on_status, "INITIALIZING SYSTEM")
            initialize_serial()
            hardware_started = True

            # 2. Preparar Stockfish y el botón físico.
            initialize_stockfish()
            sensors.init_button()

            # 3. Crear la posición inicial y preparar el robot.
            board = create_board()
            initialize_robot()

            # 4. Homing.
            self._notify(self.on_status, "HOMING IN PROGRESS")
            do_homing()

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
            )

            if is_game_over(board):
                self._notify(self.on_finished, get_result(board))
            else:
                self._notify(self.on_finished, "Game session ended.")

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
                self._safe_shutdown()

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
