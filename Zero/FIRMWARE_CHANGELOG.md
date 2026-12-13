# Firmware Changelog

All notable changes to the ONYX-Pro RP2040 firmware are documented in this file.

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
- Added explicit homing-failure reporting for the J1, J2 and Z axes through the serial interface.
- Added a homing abort response so the Raspberry Pi can distinguish a failed homing sequence from a successful one.
- Added the `GAMESPEED` serial command to receive the requested HIGH or LOW game-speed mode from the Raspberry Pi.
- Added a serial acknowledgement confirming the selected Game Speed mode before gameplay continues.

### Changed
- Kept HIGH at the original full-speed game settings: J1/J2 maximum speed 55000 and acceleration 20000; Z maximum speed 55000 and acceleration 80000.
- Added LOW game settings at 50% of the HIGH values: J1/J2 maximum speed 27500 and acceleration 10000; Z maximum speed 27500 and acceleration 40000.
- Applied the selected Game Speed settings to gameplay movement without changing the homing procedure.
- Updated the homing state machine to stop the sequence when an axis reports a homing error, instead of waiting indefinitely for the next successful state.
- Stopped the affected motor driver when a homing failure is detected, preventing the firmware from continuing the initialization sequence.
- Changed shoulder (J1) and elbow (J2) homing search movements to use `slowSpeed` for safer Hall sensor detection.
- Kept the normal `fastSpeed` maximum-speed configuration after starting XY homing, so gameplay movement speeds remain unchanged.
- Left Z-axis homing movement behavior unchanged.

### Fixed
- Fixed the condition where a failed homing operation could leave the firmware waiting indefinitely and never report completion or failure to the Raspberry Pi.

### Security
---

## [2.0.0] - 2026-12-03

### Added
- Added XY motor control commands (`XYOFF` and `XYON`).

### Changed
- Changed the User Button GPIO assignment from GPIO26 to GPIO17.

### Security
---

## [1.1.0] - 2026-11-22

### Added
- Implemented the three-coordinate `REMOVE` command.
- Added a complete capture sequence state machine.
- Added automatic transfer of captured pieces to the Capture Board.
- Added automatic pickup and placement of the attacking piece at its destination.
- Implemented a single HOME return after the complete capture and attacking-piece movement sequence.
- Added serial command reception diagnostics (`RX=[...]`).
- Added dedicated Z-axis game speed and acceleration parameters.
- Implemented automatic XY position recovery when joint deviation exceeds 2.00 degrees.
- Added sequential XY recovery homing, starting with J1 (shoulder) followed by J2 (elbow).
- Added automatic XY position reference synchronization after successful recovery.
- Added XY recovery status reporting through the serial interface.
- Added maximum angular deviation reporting for J1 and J2.

### Changed
- Increased motor speeds.
- Adjusted motor acceleration values.
- Updated Z-axis mechanical reduction configuration to 2:1 (reference only).

### Security
---

## [1.0.0] - 2026-11-15

### Added
- Initial public firmware release.
- RP2040 motor control.
- Stepper motor control and homing.
- Robot movement and positioning commands.
- Serial communication with Raspberry Pi.