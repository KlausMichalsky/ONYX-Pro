import robot
import tkinter as tk
from tkinter import messagebox
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# ONYX-Pro MACHINE CALIBRATION | 800 x 480
BG = "#10151D"
PANEL = "#1C2633"
PANEL_LIGHT = "#253344"
TEXT = "#E8EDF5"
MUTED = "#8292A7"
GREEN = "#38C98A"
RED = "#F06464"
YELLOW = "#F5C451"
BORDER = "#344154"
DISABLED = "#465365"

XY_COLOR = "#38BFA5"       # Teal for the XY plane
XY_HOVER = "#50D7BC"
Z_COLOR = "#168BE1"        # Electric blue for independent Z axis
Z_HOVER = "#269FF5"

X_MIN, X_MAX = -145.0, -135.0
Y_MIN, Y_MAX = 116.0, 126.0
Z_MIN, Z_MAX = 3000, 3600
DEFAULT_X, DEFAULT_Y, DEFAULT_Z = -140.0, 120.0, 3300
XY_STEP_UNITS = 1          # 0.5 mm, represented as half-mm units
Z_STEP = 10                # 10 steps per button press


class CalibrationScreen:
    def __init__(self, parent, app):
        self.parent = parent
        self.app = app
        self.offset_x = tk.IntVar(value=round(DEFAULT_X * 2))
        self.offset_y = tk.IntVar(value=round(DEFAULT_Y * 2))
        self.z_steps = tk.IntVar(value=DEFAULT_Z)
        self.connection_status = tk.StringVar(value="DISCONNECTED")
        self.build_screen()

    def build_screen(self):
        header = tk.Frame(self.parent, bg=BG)
        header.pack(fill="x", padx=24, pady=(9, 3))
        tk.Button(header, text="←", font=("Arial", 18, "bold"), bg=PANEL,
                  fg=TEXT, activebackground=XY_COLOR, activeforeground="white",
                  relief="flat", bd=0, width=3, command=self.close_screen).pack(side="left", padx=(0, 12))
        tk.Label(header, text="MACHINE CALIBRATION", font=("Arial", 15, "bold"),
                 bg=BG, fg=TEXT).pack(side="left", pady=5)
        self.status_label = tk.Label(header, textvariable=self.connection_status,
                                     font=("Arial", 9, "bold"), bg=BG, fg=MUTED)
        self.status_label.pack(side="right", pady=8)
        tk.Frame(self.parent, bg=BORDER, height=1).pack(
            fill="x", padx=24, pady=4)

        main = tk.Frame(self.parent, bg=BG)
        main.pack(fill="both", expand=True, padx=26, pady=(3, 4))

        xy_header = tk.Label(main, text="XY COORDINATE OFFSETS", font=(
            "Arial", 11, "bold"), bg=BG, fg=XY_COLOR)
        xy_header.pack(anchor="w", pady=(0, 4))
        xy_frame = tk.Frame(main, bg=BG)
        xy_frame.pack(fill="x")
        xy_frame.columnconfigure(0, weight=1)
        xy_frame.columnconfigure(1, weight=1)
        self.x_widgets = self.create_xy_panel(
            xy_frame, 0, "OFFSET X", self.offset_x, X_MIN, X_MAX)
        self.y_widgets = self.create_xy_panel(
            xy_frame, 1, "OFFSET Y", self.offset_y, Y_MIN, Y_MAX)

        xy_actions = tk.Frame(main, bg=BG)
        xy_actions.pack(fill="x", pady=(5, 7))
        self.create_action_button(
            xy_actions, "READ XY", self.read_xy, PANEL_LIGHT, XY_COLOR)
        self.create_action_button(
            xy_actions, "SAVE XY", self.save_xy, XY_COLOR, "#073C34")

        z_panel = tk.Frame(
            main, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)
        z_panel.pack(fill="x")
        z_top = tk.Frame(z_panel, bg=PANEL)
        z_top.pack(fill="x", padx=13, pady=(5, 2))
        tk.Label(z_top, text="Z AXIS", font=("Arial", 11, "bold"),
                 bg=PANEL, fg=Z_COLOR).pack(side="left")
        tk.Label(z_top, text="STEPS DOWN", font=("Arial", 8, "bold"),
                 bg=PANEL, fg=MUTED).pack(side="right")

        z_controls = tk.Frame(z_panel, bg=PANEL)
        z_controls.pack(fill="x", padx=13, pady=(0, 3))
        self.z_value_label = tk.Label(z_controls, text="", font=("Arial", 20, "bold"),
                                      bg=PANEL_LIGHT, fg=Z_COLOR, width=9, pady=2)
        self.z_value_label.pack(side="left", fill="x", expand=True)
        z_arrows = tk.Frame(z_controls, bg=PANEL)
        z_arrows.pack(side="right", padx=(10, 0))
        self.z_up = tk.Button(z_arrows, text="▲", font=("Arial", 12, "bold"), width=3,
                              bg=Z_COLOR, fg="white", activebackground=Z_HOVER,
                              relief="flat", bd=0, command=lambda: self.change_z(Z_STEP))
        self.z_up.pack(side="left", padx=(0, 4), ipady=3)
        self.z_down = tk.Button(z_arrows, text="▼", font=("Arial", 12, "bold"), width=3,
                                bg=Z_COLOR, fg="white", activebackground=Z_HOVER,
                                relief="flat", bd=0, command=lambda: self.change_z(-Z_STEP))
        self.z_down.pack(side="left", ipady=3)
        tk.Label(z_panel, text="STEP: 10 STEPS", font=("Arial", 8, "bold"),
                 bg=PANEL, fg=MUTED).pack(anchor="w", padx=14, pady=(0, 4))
        z_actions = tk.Frame(main, bg=BG)
        z_actions.pack(fill="x", pady=(5, 0))
        self.create_action_button(
            z_actions, "READ Z", self.read_z, PANEL_LIGHT, Z_COLOR)
        self.create_action_button(
            z_actions, "SAVE Z", self.save_z, Z_COLOR, "#082F50")

        self.update_xy_panel(self.offset_x, self.x_widgets, X_MIN, X_MAX)
        self.update_xy_panel(self.offset_y, self.y_widgets, Y_MIN, Y_MAX)
        self.update_z_panel()

    def create_xy_panel(self, parent, column, title, value_var, minimum, maximum):
        panel = tk.Frame(parent, bg=PANEL,
                         highlightbackground=BORDER, highlightthickness=1)
        panel.grid(row=0, column=column, sticky="nsew",
                   padx=(0, 5) if column == 0 else (5, 0))
        tk.Label(panel, text=title, font=("Arial", 9, "bold"),
                 bg=PANEL, fg=MUTED).pack(anchor="w", padx=12, pady=(5, 2))
        controls = tk.Frame(panel, bg=PANEL)
        controls.pack(fill="x", padx=12, pady=(0, 2))
        value_label = tk.Label(controls, text="", font=(
            "Arial", 19, "bold"), bg=PANEL_LIGHT, fg=XY_COLOR, width=9, pady=3)
        value_label.pack(side="left", fill="x", expand=True)
        arrows = tk.Frame(controls, bg=PANEL)
        arrows.pack(side="right", padx=(8, 0))
        up = tk.Button(arrows, text="▲", font=("Arial", 12, "bold"), width=3, bg=XY_COLOR, fg="white",
                       activebackground=XY_HOVER, relief="flat", bd=0,
                       command=lambda: self.change_xy(value_var, 1, value_label, up, down, minimum, maximum))
        up.pack(pady=(0, 3), ipady=1)
        down = tk.Button(arrows, text="▼", font=("Arial", 12, "bold"), width=3, bg=XY_COLOR, fg="white",
                         activebackground=XY_HOVER, relief="flat", bd=0,
                         command=lambda: self.change_xy(value_var, -1, value_label, up, down, minimum, maximum))
        down.pack(ipady=1)
        tk.Label(panel, text="STEP: 0.5 mm", font=("Arial", 7, "bold"),
                 bg=PANEL, fg=MUTED).pack(anchor="w", padx=12, pady=(0, 4))
        return value_label, up, down

    def change_xy(self, value_var, direction, value_label, up, down, minimum, maximum):
        new_value = value_var.get() + direction * XY_STEP_UNITS
        if round(minimum * 2) <= new_value <= round(maximum * 2):
            value_var.set(new_value)
            self.update_xy_panel(
                value_var, (value_label, up, down), minimum, maximum)

    def update_xy_panel(self, value_var, widgets, minimum, maximum):
        label, up, down = widgets
        value = value_var.get() / 2
        label.configure(text=f"{value:.1f} mm")
        up.configure(state=tk.NORMAL if value < maximum else tk.DISABLED,
                     bg=XY_COLOR if value < maximum else DISABLED)
        down.configure(state=tk.NORMAL if value > minimum else tk.DISABLED,
                       bg=XY_COLOR if value > minimum else DISABLED)

    def change_z(self, delta):
        value = self.z_steps.get() + delta
        if Z_MIN <= value <= Z_MAX:
            self.z_steps.set(value)
            self.update_z_panel()

    def update_z_panel(self):
        value = self.z_steps.get()
        self.z_value_label.configure(text=f"{value} steps")
        self.z_up.configure(state=tk.NORMAL if value < Z_MAX else tk.DISABLED,
                            bg=Z_COLOR if value < Z_MAX else DISABLED)
        self.z_down.configure(state=tk.NORMAL if value > Z_MIN else tk.DISABLED,
                              bg=Z_COLOR if value > Z_MIN else DISABLED)

    @staticmethod
    def create_action_button(parent, text, command, color, active_color):
        button = tk.Button(parent, text=text, command=command, font=("Arial", 9, "bold"),
                           bg=color, fg="white", activebackground=active_color,
                           activeforeground="white", relief="flat", bd=0, cursor="hand2")
        button.pack(side="left", expand=True, fill="x", padx=4, ipady=5)
        return button

    def update_status(self, text, color, system_status=None, detail=None):
        self.connection_status.set(text)
        self.status_label.configure(fg=color)
        if system_status:
            self.app.set_status(system_status, detail or text)

    def ensure_connection(self):
        if robot.ser is None or not robot.ser.is_open:
            self.update_status("CONNECTING...", Z_COLOR,
                               "BUSY", "CONNECTING TO RP2040")
            # Also restores saved calibration automatically.
            robot.initialize_serial()
        if robot.ser is None or not robot.ser.is_open:
            raise RuntimeError("Could not establish serial connection.")

    def read_xy(self):
        try:
            self.ensure_connection()
            self.update_status("READING XY...", XY_COLOR,
                               "BUSY", "READING XY OFFSETS")
            x, y = robot.get_offsets()
            if not (math.isfinite(x) and X_MIN <= x <= X_MAX and abs(x * 2 - round(x * 2)) < 1e-6):
                raise ValueError(f"Invalid X offset returned by RP2040: {x}")
            if not (math.isfinite(y) and Y_MIN <= y <= Y_MAX and abs(y * 2 - round(y * 2)) < 1e-6):
                raise ValueError(f"Invalid Y offset returned by RP2040: {y}")
            self.offset_x.set(round(x * 2))
            self.offset_y.set(round(y * 2))
            self.update_xy_panel(self.offset_x, self.x_widgets, X_MIN, X_MAX)
            self.update_xy_panel(self.offset_y, self.y_widgets, Y_MIN, Y_MAX)
            self.update_status("CONNECTED", GREEN, "READY", "XY OFFSETS READ")
        except Exception as error:
            self.update_status("COMMUNICATION ERROR", RED,
                               "ERROR", "RP2040 COMMUNICATION FAILED")
            messagebox.showerror(
                "ONYX-Pro", f"Could not read XY offsets:\n\n{error}")

    def save_xy(self):
        x, y = self.offset_x.get() / 2, self.offset_y.get() / 2
        try:
            if not (X_MIN <= x <= X_MAX and Y_MIN <= y <= Y_MAX):
                raise ValueError(
                    "XY offsets are outside the permitted ranges.")
            self.ensure_connection()
            self.update_status("SAVING XY...", XY_COLOR,
                               "BUSY", "SAVING XY OFFSETS")
            robot.set_offsets(x, y)
            actual_x, actual_y = robot.get_offsets()
            if abs(actual_x - x) > 0.001 or abs(actual_y - y) > 0.001:
                raise RuntimeError(
                    "RP2040 XY read-back does not match the requested values.")
            z = robot.get_z_steps()
            robot.save_calibration(actual_x, actual_y, z)
            self.update_status("SAVED", GREEN, "READY",
                               "XY CALIBRATION STORED")
            messagebox.showinfo(
                "ONYX-Pro", "XY calibration saved on the Raspberry Pi.")
        except Exception as error:
            self.update_status("SAVE ERROR", RED, "ERROR",
                               "XY CALIBRATION NOT SAVED")
            messagebox.showerror(
                "ONYX-Pro", f"Could not save XY calibration:\n\n{error}")

    def read_z(self):
        try:
            self.ensure_connection()
            self.update_status("READING Z...", Z_COLOR,
                               "BUSY", "READING Z CALIBRATION")
            value = robot.get_z_steps()
            self.z_steps.set(value)
            self.update_z_panel()
            self.update_status("CONNECTED", GREEN, "READY",
                               "Z CALIBRATION READ")
        except Exception as error:
            self.update_status("COMMUNICATION ERROR", RED,
                               "ERROR", "RP2040 COMMUNICATION FAILED")
            messagebox.showerror(
                "ONYX-Pro", f"Could not read Z calibration:\n\n{error}")

    def save_z(self):
        value = self.z_steps.get()
        try:
            if not Z_MIN <= value <= Z_MAX:
                raise ValueError(
                    "Z STEPS DOWN is outside the permitted range.")
            self.ensure_connection()
            self.update_status("SAVING Z...", Z_COLOR,
                               "BUSY", "SAVING Z CALIBRATION")
            robot.set_z_steps(value)
            actual_z = robot.get_z_steps()
            if actual_z != value:
                raise RuntimeError(
                    "RP2040 Z read-back does not match the requested value.")
            x, y = robot.get_offsets()
            robot.save_calibration(x, y, actual_z)
            self.update_status("SAVED", GREEN, "READY", "Z CALIBRATION STORED")
            messagebox.showinfo(
                "ONYX-Pro", "Z calibration saved on the Raspberry Pi.")
        except Exception as error:
            self.update_status("SAVE ERROR", RED, "ERROR",
                               "Z CALIBRATION NOT SAVED")
            messagebox.showerror(
                "ONYX-Pro", f"Could not save Z calibration:\n\n{error}")

    def close_screen(self):
        try:
            if robot.ser is not None and robot.ser.is_open:
                robot.ser.close()
        except Exception:
            pass
        self.app.set_status("IDLE", "ROBOT NOT INITIALIZED")
        self.app.show_home()
