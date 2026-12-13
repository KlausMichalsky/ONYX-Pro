# Software Changelog

All notable changes to the ONYX-Pro Raspberry Pi software are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project follows Semantic Versioning.

## [Unreleased]

### Added

### Changed

### Fixed

### Removed

### Security

---

## [2.0.2] - 2026-12-13

### Added
- Added complete pawn-promotion handling for both human and ONYX moves.
- Added a GUI promotion chooser when a human promotes a pawn, allowing selection of Queen, Rook, Bishop or Knight.
- Added a promotion confirmation screen when ONYX promotes, displaying the selected piece and waiting for the human to replace the physical pawn before continuing.
- Added thread-safe promotion handling between the game worker thread and the Tkinter GUI.
- Added a HIGH/LOW Game Speed selector in Settings.
- Added persistent Game Speed selection on the Raspberry Pi, with HIGH selected by default when no saved setting exists.
- Added confirmation handling for the selected Game Speed mode from the RP2040 before gameplay continues.
- Added a dedicated `HOMING FAILED` error screen with axis-specific diagnostics for J1, J2 and Z.
- Added a `RETURN TO HOME` action so the user can leave the homing error screen and return to HOME without restarting the Raspberry Pi.

### Changed
- Kept HIGH as the original full-speed game configuration for 24 V operation.
- Added LOW game-speed settings using 50% of the HIGH maximum speed and acceleration values, intended for 12 V operation.
- Applied the selected Game Speed mode after homing completes, leaving the homing procedure unchanged.
- Updated the Settings layout so the 24 V and 12 V operating notes appear centered beneath their respective Game Speed buttons.
- Updated the robot initialization workflow to recognize explicit homing-failure responses from the RP2040.
- Updated homing response handling so a failed or unanswered homing operation cannot be mistaken for successful initialization.

### Fixed
- Fixed the Raspberry Pi software waiting indefinitely when the firmware failed to complete homing.
- Fixed the game startup flow so gameplay does not continue after a homing failure.
- Ensured homing errors are propagated from the robot-control layer to the game session and GUI, allowing the initialization worker to finish and the error screen to be displayed.

### Security
---

## [2.0.1] - 2026-12-06

### Added
Added passwordless sudo permissions for safe Raspberry Pi shutdown and restart operations.
Added automatic detection of the ONYX-Pro installation directory and associated system user in the GUI startup process.

### Changed
Updated the GUI startup script (onyx-gui-start.sh) for improved system integration.
Updated the onyx-gui.service configuration for automatic GUI startup.
Synchronized the development image with the tested commercial software configuration from v2.0.3.
Updated the development image using ONYX-Pro Image Builder v0.4.20.

### Fixed
Fixed shutdown and restart permissions for the ONYX-Pro GUI power options.
Improved compatibility between the GUI startup process and the commercial Raspberry Pi environment.

### Removed
Removed unnecessary remnants of the first-boot graphical dependency installer.

### Security
Configured restricted sudoers permissions for the ONYX-Pro system user to execute authorized shutdown and restart operations without a password.
---

## [2.0.0] - 2026-12-03

### Added
- Added a touchscreen graphical user interface for the Raspberry Pi display.
- Added a HOME screen for starting a game and selecting the player's color.
- Added dedicated game-screen controls, including a confirmed option to return safely to HOME without restarting the Raspberry Pi.
- Added Power Options for safe system shutdown and restart.
- Added automatic chessboard validation after homing, continuously checking piece positions until all 64 squares match the expected starting position.
- Added a BOARD READY state and a CONFIRM AND START GAME action before a new game begins.
- Added a final stable sensor-state check before starting a game.
- Added the `onyx-gui.service` system service for automatic GUI startup.

### Changed
- Changed the Raspberry Pi User Button GPIO configuration from GPIO26 to GPIO17 for the display/GUI generation.
- Routed GUI actions through the Python application layer rather than allowing the GUI to communicate directly with the RP2040 serial interface.

### Security
---

## [1.1.0] - 2026-11-22

### Added
- Implemented en passant capture-square detection in `game.py`.
- Added physical coordinate mirroring for captured and attacking squares.
- Extended robot capture commands to transmit the captured square, attacker starting square and destination square.
- Integrated the three-coordinate `REMOVE` command into the Raspberry Pi robot-control workflow.
- Added an optional maintenance mode accessible through the `--maintenance` startup argument.
- Added an interactive maintenance console available during human turns.
- Added `XYOFF` and `XYON` commands to disable and enable the XY motor drivers.
- Added `HELP` command to display available maintenance commands.
- Added `EXIT` command to deactivate the maintenance console.

### Changed
- User button pin configuration: `BUTTON_PIN = 26`.
- Updated `run_with_log.sh` to forward command-line arguments to `main.py`.
- Preserved standard gameplay behavior when maintenance mode is not enabled.

### Fixed
- Starting a new game after ending the previous game with a 1-second button press.
- Shutting down the Raspberry Pi after ending a game with a button press longer than 5 seconds.

### Security
---

## [1.0.0] - 2026-11-15

### Added
- Initial public software release.
- Stockfish chess engine integration.
- Chess game management using python-chess.
- Raspberry Pi communication with RP2040.
- MCP23017 I2C sensor management.
- Magnetic chess piece detection.
- Robot movement coordination.