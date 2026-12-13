# =======================================================================
#                     🔹 O N Y X - P R O 🔹
# =======================================================================
# Archivo : controller.py
# Descripción:
#     - Coordinación de los turnos de la partida.
#     - Gestión del turno humano.
# =======================================================================

import sensors

from robot import (
    clear_input_buffer,
    execute_robot_move,
)

from stockfish import get_best_move

from game import (
    process_human_move,
    create_move,
    push_move,
    mirror_move,
    prepare_robot_move,
    sensor_occupancy_from_board,
    is_game_over,
)

from maintenance import MaintenanceConsole

# =========================
# TURNO HUMANO
# =========================


def run_human_turn(
    board,
    confirmed_state,
    change_history,
    mirror_coordinates,
    maintenance_callback=None,
    stop_requested_callback=None,
    promotion_callback=None,
):
    """Gestiona el turno humano y devuelve el estado confirmado."""

    print("\n♟️ Mové tus piezas y pulsá el botón para confirmar.")
    print("Podés corregir tus movimientos antes de confirmar.")

    while True:

        # Esperar el botón y obtener el estado del tablero.
        current_state = sensors.wait_for_human_confirmation(
            confirmed_state,
            change_history,
            maintenance_callback=maintenance_callback,
            stop_requested_callback=stop_requested_callback,
        )

        # Si el tablero volvió a la posición confirmada.
        if current_state is None:
            print("↩️ Tablero restaurado. Podés volver a mover.")
            continue

        try:
            # Identificar y validar la jugada humana.
            logical_move, human_move = process_human_move(
                board,
                confirmed_state,
                current_state,
                change_history,
                mirror_coordinates,
            )

        except (ValueError, IndexError) as error:
            print(f"❌ Jugada no confirmada: {error}")
            print("Corregí las piezas y volvé a pulsar.")
            continue

        # Si el peón llegó a la última fila, los sensores no pueden saber
        # qué pieza eligió el jugador. La GUI solicita la elección y espera
        # a que el jugador sustituya físicamente el peón y confirme.
        if human_move is None:
            if promotion_callback is None:
                raise RuntimeError("Human pawn promotion requires GUI confirmation.")

            promotion_suffix = promotion_callback({
                "side": "HUMAN",
                "from": logical_move[:2],
                "to": logical_move[2:4],
            })
            if promotion_suffix not in ("q", "r", "b", "n"):
                raise RuntimeError("Invalid human promotion selection.")

            logical_move = logical_move + promotion_suffix
            human_move = create_move(logical_move)
            if human_move not in board.legal_moves:
                raise ValueError("Selected promotion is not a legal move.")

        # Mostrar las coordenadas físicas y lógicas.
        physical_move = (
            mirror_move(logical_move)
            if mirror_coordinates
            else logical_move
        )

        push_move(board, human_move)

        print("👤 Human_Physical_Board:", physical_move)
        print("👤 Human_Stockfish_Board:", logical_move)

        # Actualizar la posición confirmada.
        confirmed_state = current_state.copy()
        change_history.clear()

        return confirmed_state


# =========================
# TURNO ROBOT
# =========================

def run_robot_turn(
    board,
    mirror_coordinates,
    change_history,
    stop_requested_callback=None,
    promotion_callback=None,
):
    """Ejecuta la jugada del robot y sincroniza los sensores."""

    # Limpiar mensajes pendientes del puerto serie.
    clear_input_buffer()

    # Obtener la mejor jugada de Stockfish.
    stockfish_move = get_best_move(board)

    # Si la solicitud llegó antes de iniciar el movimiento, no comenzar otro.
    sensors.check_session_stop(stop_requested_callback)

    # Preparar las coordenadas físicas y los datos de captura.
    move, robot_move, capture_square, from_square = prepare_robot_move(
        board,
        stockfish_move,
        mirror_coordinates,
    )

    print("🤖 Robot_Stockfish_Board:", stockfish_move)
    print("🤖 Robot_Physical_Board:", robot_move)

    # Última comprobación antes de iniciar una nueva secuencia mecánica.
    sensors.check_session_stop(stop_requested_callback)

    # Ejecutar el movimiento o la captura. Una vez iniciado, se deja terminar
    # por completo para que ONYX nunca abandone una pieza sujetada.
    if capture_square is not None and from_square is not None:
        execute_robot_move(
            robot_move,
            capture_square,
            from_square,
        )
    else:
        execute_robot_move(robot_move)

    # Actualizar el tablero lógico.
    push_move(board, move)

    # Stockfish ya ha elegido la pieza de promoción (incluido el sufijo UCI).
    # Tras mover el peón, ONYX espera a que el humano sustituya físicamente
    # la pieza y confirme en la pantalla antes de continuar.
    if move.promotion is not None:
        if promotion_callback is None:
            raise RuntimeError("ONYX pawn promotion requires GUI confirmation.")

        promotion_names = {
            5: "Queen",
            4: "Rook",
            3: "Bishop",
            2: "Knight",
        }
        promotion_suffix = move.uci()[-1]
        confirmed_suffix = promotion_callback({
            "side": "ONYX",
            "piece": promotion_names[move.promotion],
            "suffix": promotion_suffix,
            "from": move.uci()[:2],
            "to": move.uci()[2:4],
        })
        if confirmed_suffix != promotion_suffix:
            raise RuntimeError("The confirmed promotion does not match Stockfish's move.")

    # Sincronizar los sensores con la posición esperada.
    confirmed_state = sensors.read_stable_sensor_state()

    expected_state = sensor_occupancy_from_board(
        board,
        mirror_coordinates,
    )

    confirmed_state = sensors.synchronize_board(
        expected_state,
        confirmed_state,
        change_history,
        stop_requested_callback=stop_requested_callback,
    )

    return confirmed_state


# =========================
# BUCLE PRINCIPAL DE PARTIDA
# =========================
def run_game_loop(
    board,
    human_turn,
    mirror_coordinates,
    confirmed_state,
    change_history,
    maintenance_mode=False,
    turn_callback=None,
    stop_requested_callback=None,
    promotion_callback=None,
):
    """Coordina los turnos hasta que termina la partida."""
    maintenance_console = (
        MaintenanceConsole() if maintenance_mode else None
    )
    while True:

        # La parada se atiende entre turnos, nunca durante el transporte.
        sensors.check_session_stop(stop_requested_callback)

        # Informar a la GUI quién debe mover antes de cada turno.
        if turn_callback is not None:
            turn_callback("YOUR TURN" if human_turn else "ONYX'S TURN")

        if human_turn:
            confirmed_state = run_human_turn(
                board,
                confirmed_state,
                change_history,
                mirror_coordinates,
                maintenance_callback=(
                    maintenance_console.poll if maintenance_console else None
                ),
                stop_requested_callback=stop_requested_callback,
                promotion_callback=promotion_callback,
            )

            human_turn = False

        else:
            confirmed_state = run_robot_turn(
                board,
                mirror_coordinates,
                change_history,
                stop_requested_callback=stop_requested_callback,
                promotion_callback=promotion_callback,
            )

            human_turn = True

        # Comprobar el final después de cada turno.
        if is_game_over(board):
            return
