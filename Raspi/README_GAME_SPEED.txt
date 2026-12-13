ONYX-Pro Game Speed patch

Files to replace in the existing project:

Raspberry Pi / Raspi:
  app.py
  config.py
  game_session.py
  robot.py

RP2040 / Zero:
  command.cpp
  motors.cpp
  motors.h
  z_Axis.cpp

Behavior:
- HIGH is the existing full-speed configuration:
  J1/J2: max speed 55000, acceleration 20000
  Z:     max speed 55000, acceleration 80000
- LOW applies 50% to both max speed and acceleration:
  J1/J2: max speed 27500, acceleration 10000
  Z:     max speed 27500, acceleration 40000
- Homing is not changed. The selected mode is sent after homing completes.
- The GUI stores the selection in Raspi/game_settings.json. If the file does not exist,
  HIGH is selected by default.
- The RP2040 acknowledges the requested mode before the game continues.

Important:
This patch was syntax-checked for Python. It has not yet been compiled with the complete
RP2040 firmware project or tested on the physical robot. Keep a backup of the current files
and test HIGH first, then LOW at 24 V, before testing at 12 V.
