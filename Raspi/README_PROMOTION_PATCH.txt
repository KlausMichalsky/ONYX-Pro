# ONYX-Pro - Pawn Promotion Patch

Archivos incluidos:
- app.py: pantalla de promoción y confirmación táctil.
- game_session.py: puente seguro entre el hilo de juego y Tkinter mediante Event.
- controller.py: pausa y reanudación de los turnos para las dos promociones.
- game.py: detección de promoción humana y separación entre UCI lógico y comando físico.
- sensors.py: sin cambios.
- robot.py: sin cambios.

Flujo humano:
1. El jugador mueve el peón a la última fila y confirma con el botón físico habitual.
2. La GUI ofrece Queen, Rook, Bishop o Knight.
3. El jugador selecciona la pieza, sustituye físicamente el peón y toca PIECE REPLACED · CONTINUE.
4. El worker valida la elección legal y continúa.

Flujo ONYX:
1. Stockfish elige la promoción.
2. ONYX mueve físicamente el peón. El sufijo UCI de promoción no se envía al RP2040, que solo recibe las cuatro coordenadas.
3. La GUI indica la pieza elegida por Stockfish.
4. El jugador sustituye físicamente el peón y confirma en pantalla.
5. El worker continúa y sincroniza los sensores.

Los sensores Hall detectan ocupación, no identidad de pieza. Por eso la sustitución física se confirma mediante la pantalla táctil; no se puede verificar si la pieza colocada es una reina, torre, alfil o caballo usando únicamente esos sensores.

Validación realizada: compilación sintáctica (py_compile) de los cuatro archivos modificados.
No se ejecutó una partida real ni una prueba de hardware.
