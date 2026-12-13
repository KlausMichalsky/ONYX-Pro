import tkinter as tk
from tkinter import messagebox
import subprocess
import queue
import sys
from pathlib import Path

# Allow imports from the Raspi project root.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from home_screen import HomeScreen
from calibration import CalibrationScreen
from game_session import GameSession
from config import (load_game_speed, save_game_speed, load_low_profile, save_low_profile)

# =========================================================
# ONYX-Pro GUI
# Main Application Controller
# =========================================================

# COLORS
BG = "#10151D"
PANEL = "#1C2633"
PANEL_LIGHT = "#253344"

BLUE = "#168BE1"
BLUE_HOVER = "#269FF5"

TEXT = "#E8EDF5"
MUTED = "#8292A7"

GREEN = "#38C98A"
YELLOW = "#F5C451"
RED = "#F06464"
GRAY = "#8292A7"

BORDER = "#344154"


class OnyxApp:

    def __init__(self, root):

        self.root = root

        self.root.title("ONYX-Pro")
        self.root.geometry("800x480")
        self.root.resizable(False, False)
        self.root.configure(bg=BG)

        self.selected_color = None
        self.game_speed = load_game_speed()
        self.current_screen = None
        self.session_events = queue.Queue()
        self.power_action_pending = False
        self.home_action_pending = False
        self.game_session = GameSession(
            on_status=lambda value: self.session_events.put(("status", value)),
            on_turn=lambda value: self.session_events.put(("turn", value)),
            on_finished=lambda value: self.session_events.put(("finished", value)),
            on_error=lambda value: self.session_events.put(("error", value)),
            on_power_ready=lambda value: self.session_events.put(("power_ready", value)),
            on_home_ready=lambda: self.session_events.put(("home_ready", None)),
            on_validation_status=lambda value: self.session_events.put(
                ("validation_status", value)
            ),
            on_promotion=lambda value: self.session_events.put(("promotion", value)),
            on_homing_failed=lambda value: self.session_events.put(
                ("homing_failed", value)
            ),
        )

        # Main screen container
        self.container = tk.Frame(root, bg=BG)
        self.container.pack(fill="both", expand=True)

        # Persistent status bar
        self.status_bar = tk.Frame(root, bg=BG)
        self.status_bar.pack(fill="x", side="bottom", padx=24, pady=(0, 12))

        tk.Frame(root, bg=BORDER, height=1).pack(fill="x", side="bottom", padx=24)

        self.status_indicator = tk.Label(
            self.status_bar, text="●", font=("Arial", 12, "bold"), bg=BG, fg=GRAY
        )
        self.status_indicator.pack(side="left")

        self.status_label = tk.Label(
            self.status_bar,
            text="SYSTEM IDLE",
            font=("Arial", 9, "bold"),
            bg=BG,
            fg=GRAY,
        )
        self.status_label.pack(side="left", padx=(7, 0))

        self.status_detail = tk.Label(
            self.status_bar,
            text="ROBOT NOT INITIALIZED",
            font=("Arial", 8),
            bg=BG,
            fg=MUTED,
        )
        self.status_detail.pack(side="right")

        # Start at Home and poll worker-thread events on the Tkinter thread.
        self.show_home()
        self.root.after(100, self.process_session_events)

    # -----------------------------------------------------
    # SCREEN MANAGEMENT
    # -----------------------------------------------------

    def clear_screen(self):

        for widget in self.container.winfo_children():
            widget.destroy()

    def show_home(self):

        self.clear_screen()
        self.current_screen = "home"

        HomeScreen(self.container, self)

    def show_screen(self, name):

        self.clear_screen()
        self.current_screen = name

        if name == "start":
            self.show_color_selection()

        elif name == "calibration":
            CalibrationScreen(self.container, self)

        elif name == "settings":
            self.show_settings()

    def show_settings(self):
        """Select HIGH/LOW and edit the independent LOW motor profile."""
        self.clear_screen()
        self.current_screen = "settings"
        self.create_header("SETTINGS", self.show_home)

        tk.Label(self.container, text="GAME SPEED", font=("Arial", 18, "bold"),
                 bg=BG, fg=TEXT).pack(pady=(8, 2))
        tk.Label(self.container, text="HIGH keeps the original firmware values.",
                 font=("Arial", 9), bg=BG, fg=MUTED).pack(pady=(0, 7))

        choices = tk.Frame(self.container, bg=BG)
        choices.pack()
        self.game_speed_status = tk.Label(self.container, text="",
                                           font=("Arial", 8), bg=BG, fg=GREEN)
        self.game_speed_status.pack(pady=(3, 3))
        self._refresh_game_speed_buttons(choices)

        tk.Label(self.container, text="LOW PROFILE  |  editable values",
                 font=("Arial", 10, "bold"), bg=BG, fg=TEXT).pack(pady=(3, 4))
        profile = load_low_profile()
        fields = (
            ("J1 MAX SPEED", "j1_speed"),
            ("J1 ACCELERATION", "j1_acceleration"),
            ("J2 MAX SPEED", "j2_speed"),
            ("J2 ACCELERATION", "j2_acceleration"),
            ("Z MAX SPEED", "z_speed"),
            ("Z ACCELERATION", "z_acceleration"),
        )
        editor = tk.Frame(self.container, bg=BG)
        editor.pack(padx=30)
        self.low_profile_entries = {}
        for index, (label, key) in enumerate(fields):
            row, col = divmod(index, 3)
            cell = tk.Frame(editor, bg=BG)
            cell.grid(row=row, column=col, padx=13, pady=3)
            tk.Label(cell, text=label, font=("Arial", 7, "bold"),
                     bg=BG, fg=MUTED).pack()
            entry = tk.Entry(cell, width=10, justify="center", font=("Arial", 10),
                             bg=PANEL, fg=TEXT, insertbackground=TEXT, relief="flat")
            entry.insert(0, str(profile[key]))
            entry.pack(ipady=3)
            self.low_profile_entries[key] = entry

        tk.Button(self.container, text="SAVE LOW PROFILE",
                  font=("Arial", 9, "bold"), bg=GREEN, fg="#10151D",
                  activebackground=GREEN, relief="flat", bd=0,
                  command=self.save_low_game_profile).pack(pady=(7, 2), ipadx=16, ipady=5)
        tk.Label(self.container,
                 text="LOW defaults are starting values, not mechanically validated.",
                 font=("Arial", 7), bg=BG, fg=YELLOW).pack(pady=(1, 0))

    def _refresh_game_speed_buttons(self, parent):
        for widget in parent.winfo_children():
            widget.destroy()
        for mode, description in (("HIGH", "Original"), ("LOW", "Custom profile")):
            selected = self.game_speed == mode
            color = BLUE if selected else PANEL
            tk.Button(
                parent, text=f"{mode}\n{description}" + ("\n✓ SELECTED" if selected else ""),
                font=("Arial", 10, "bold"), bg=color, fg="white",
                activebackground=BLUE_HOVER, activeforeground="white",
                relief="flat", bd=0, width=19, height=3,
                command=lambda value=mode, frame=parent: self.select_game_speed(value, frame),
            ).pack(side="left", padx=8)

    def select_game_speed(self, mode, parent):
        try:
            save_game_speed(mode)
        except (OSError, ValueError) as error:
            messagebox.showerror("ONYX-Pro", f"Could not save game speed:\n{error}")
            return
        self.game_speed = mode
        self.game_speed_status.config(text=f"{mode} selected for the next game", fg=GREEN)
        self._refresh_game_speed_buttons(parent)

    def save_low_game_profile(self):
        try:
            values = {key: int(entry.get().strip())
                      for key, entry in self.low_profile_entries.items()}
            save_low_profile(values)
        except (ValueError, KeyError, OSError) as error:
            messagebox.showerror("ONYX-Pro", f"Invalid LOW profile:\n{error}")
            return
        self.game_speed_status.config(text="LOW profile saved on Raspberry Pi", fg=GREEN)

    # -----------------------------------------------------
    # COLOR SELECTION
    # -----------------------------------------------------

    def show_color_selection(self):

        self.clear_screen()
        self.current_screen = "color_selection"

        header = self.create_header("NEW GAME", self.show_home)

        tk.Label(
            self.container,
            text="SELECT YOUR COLOR",
            font=("Arial", 21, "bold"),
            bg=BG,
            fg=TEXT,
        ).pack(pady=(30, 5))

        tk.Label(
            self.container,
            text="Choose the side you want to play",
            font=("Arial", 10),
            bg=BG,
            fg=MUTED,
        ).pack(pady=(0, 22))

        choices = tk.Frame(self.container, bg=BG)
        choices.pack(fill="x", padx=100)

        choices.columnconfigure(0, weight=1)
        choices.columnconfigure(1, weight=1)

        self.create_color_button(choices, "WHITE", "♔", 0, "#E8EDF5", "#202A38")

        self.create_color_button(choices, "BLACK", "♚", 1, PANEL_LIGHT, TEXT)

    def create_color_button(
        self, parent, color_name, symbol, column, background, foreground
    ):

        button = tk.Button(
            parent,
            text=f"{symbol}\n\n{color_name}",
            font=("Arial", 19, "bold"),
            bg=background,
            fg=foreground,
            activebackground=BLUE_HOVER,
            activeforeground="white",
            relief="flat",
            bd=0,
            cursor="hand2",
            command=lambda: self.select_color(color_name),
        )

        button.grid(row=0, column=column, sticky="nsew", padx=10, ipady=22)

    def select_color(self, color):

        self.selected_color = color
        self.show_game_ready()

    def show_game_ready(self):

        self.clear_screen()
        self.current_screen = "game_ready"

        self.create_header("GAME READY", self.show_color_selection)

        tk.Label(
            self.container,
            text="YOUR OPPONENT IS WAITING",
            font=("Arial", 10, "bold"),
            bg=BG,
            fg=MUTED,
        ).pack(pady=(14, 12))

        color_panel = tk.Frame(
            self.container,
            bg=PANEL,
            highlightthickness=1,
            highlightbackground=BORDER,
        )
        color_panel.pack(padx=220, fill="x", pady=(0, 14))

        tk.Label(
            color_panel,
            text="YOU PLAY AS",
            font=("Arial", 9, "bold"),
            bg=PANEL,
            fg=MUTED,
        ).pack(pady=(8, 1))

        symbol = "♔" if self.selected_color == "WHITE" else "♚"
        color_fg = "#E8EDF5" if self.selected_color == "WHITE" else "#38C98A"

        tk.Label(
            color_panel,
            text=f"{symbol}  {self.selected_color}",
            font=("Arial", 21, "bold"),
            bg=PANEL,
            fg=color_fg,
        ).pack(pady=(0, 8))

        self.create_action_button(
            self.container,
            "START GAME",
            self.start_game,
            BLUE,
        )

        tk.Label(
            self.container,
            text="PRESS TO BEGIN",
            font=("Arial", 9, "bold"),
            bg=BG,
            fg=MUTED,
        ).pack(pady=(0, 9))

        info_row = tk.Frame(self.container, bg=BG)
        info_row.pack()

        tk.Label(
            info_row,
            text="ⓘ",
            font=("Arial", 11, "bold"),
            bg=BG,
            fg=BLUE,
        ).pack(side="left", padx=(0, 7))

        tk.Label(
            info_row,
            text="Make sure all chess pieces are in their starting positions",
            font=("Arial", 9),
            bg=BG,
            fg=MUTED,
        ).pack(side="left")

    def start_game(self):

        if self.selected_color not in ("WHITE", "BLACK"):
            messagebox.showerror("ONYX-Pro", "Please select a player color first.")
            return

        started = self.game_session.start(self.selected_color)

        if not started:
            messagebox.showwarning(
                "ONYX-Pro",
                "A game session is already running.",
            )
            return

        self.show_session_progress(
            "INITIALIZING SYSTEM",
            "Connecting to ONYX hardware...",
        )
        self.set_status("BUSY", "INITIALIZING ROBOT")

    # -----------------------------------------------------
    # GAME SESSION UI
    # -----------------------------------------------------

    def process_session_events(self):

        try:
            while True:
                event, value = self.session_events.get_nowait()

                if event == "status":
                    self.handle_session_status(value)

                elif event == "turn":
                    self.show_turn_screen(value)

                elif event == "finished":
                    self.show_finished_screen(value)

                elif event == "error":
                    self.show_error_screen(value)

                elif event == "power_ready":
                    self.wait_for_session_exit(value)

                elif event == "home_ready":
                    self.wait_for_home_exit()

                elif event == "validation_status":
                    self.handle_validation_status(value)

                elif event == "promotion":
                    self.show_promotion_screen(value)

                elif event == "homing_failed":
                    self.show_homing_failed_screen(value)

        except queue.Empty:
            pass

        if self.root.winfo_exists():
            self.root.after(100, self.process_session_events)

    def handle_session_status(self, status):

        if status == "INITIALIZING SYSTEM":
            self.show_session_progress(
                status,
                "Connecting to ONYX hardware...",
            )
            self.set_status("BUSY", "INITIALIZING SYSTEM")

        elif status == "HOMING IN PROGRESS":
            self.show_session_progress(
                status,
                "Finding robot reference position...",
            )
            self.set_status("BUSY", "ROBOT HOMING")

        elif status == "CHECKING CHESSBOARD":
            self.show_session_progress(
                "CHECK PIECE POSITIONS",
                "Please wait while ONYX checks the starting position...",
            )
            self.set_status("BUSY", "VALIDATING CHESSBOARD")

        elif status == "GAME IN PROGRESS":
            self.set_status("READY", "GAME IN PROGRESS")

        elif status == "SHUTDOWN REQUESTED":
            self.set_status("WARNING", "SHUTDOWN REQUESTED")

    def show_session_progress(self, title, description):

        self.clear_screen()
        self.current_screen = "session_progress"

        self.create_header(title, lambda: None)

        tk.Label(
            self.container,
            text="",
            font=("Arial", 10),
            bg=BG,
            fg=MUTED,
        ).pack(pady=(28, 5))

        tk.Label(
            self.container,
            text="◉",
            font=("Arial", 42, "bold"),
            bg=BG,
            fg=BLUE,
        ).pack(pady=(8, 12))

        tk.Label(
            self.container,
            text=title,
            font=("Arial", 22, "bold"),
            bg=BG,
            fg=TEXT,
        ).pack(pady=(0, 10))

        tk.Label(
            self.container,
            text=description,
            font=("Arial", 11),
            bg=BG,
            fg=MUTED,
        ).pack()

        tk.Label(
            self.container,
            text="PLEASE WAIT",
            font=("Arial", 9, "bold"),
            bg=BG,
            fg=BLUE,
        ).pack(pady=(22, 0))

    def handle_validation_status(self, status):
        if status == "CHECK PIECE POSITIONS":
            self.show_board_validation(
                ready=False,
                title="CHECK PIECE POSITIONS",
                description="Please place all chess pieces in their correct starting positions.",
            )
            self.set_status("WARNING", "WAITING FOR CORRECT PIECE POSITIONS")

        elif status == "BOARD READY":
            self.show_board_validation(
                ready=True,
                title="BOARD READY",
                description="All chess pieces are correctly positioned.\n\n"
                            "Please remove your hands from the board, then confirm to start.",
            )
            self.set_status("READY", "WAITING FOR YOUR CONFIRMATION")

    def show_board_validation(self, ready, title, description):
        self.clear_screen()
        self.current_screen = "board_validation"

        self.create_header(title, lambda: None)

        tk.Label(
            self.container,
            text="✓" if ready else "♟",
            font=("Arial", 48, "bold"),
            bg=BG,
            fg=GREEN if ready else YELLOW,
        ).pack(pady=(22, 8))

        tk.Label(
            self.container,
            text=title,
            font=("Arial", 21, "bold"),
            bg=BG,
            fg=GREEN if ready else TEXT,
        ).pack(pady=(0, 10))

        tk.Label(
            self.container,
            text=description,
            font=("Arial", 11),
            bg=BG,
            fg=MUTED,
            justify="center",
            wraplength=690,
        ).pack(padx=35, pady=(0, 12))

        if ready:
            self.board_confirm_button = tk.Button(
                self.container,
                text="CONFIRM AND START GAME",
                font=("Arial", 12, "bold"),
                bg=GREEN,
                fg="#10151D",
                activebackground="#52D99D",
                activeforeground="#10151D",
                relief="flat",
                bd=0,
                cursor="hand2",
                command=self.confirm_board_and_start,
            )
            self.board_confirm_button.pack(pady=(5, 12), ipadx=28, ipady=12)

    def confirm_board_and_start(self):
        button = getattr(self, "board_confirm_button", None)
        if button is not None:
            button.configure(state="disabled", text="CONFIRMING...")

        if not self.game_session.confirm_board_and_start():
            if button is not None and button.winfo_exists():
                button.configure(state="normal", text="CONFIRM AND START GAME")

    def show_turn_screen(self, turn):

        self.clear_screen()
        self.current_screen = "turn"

        self.create_header("GAME IN PROGRESS", lambda: None)

        is_human = turn == "YOUR TURN"
        accent = GREEN if is_human else BLUE
        symbol = "♔" if is_human else "♚"

        tk.Label(
            self.container,
            text=symbol,
            font=("Arial", 58, "bold"),
            bg=BG,
            fg=accent,
        ).pack(pady=(28, 4))

        tk.Label(
            self.container,
            text=turn,
            font=("Arial", 27, "bold"),
            bg=BG,
            fg=accent,
        ).pack(pady=(0, 12))

        detail = (
            "Move your pieces and press the physical button to confirm."
            if is_human
            else "ONYX is calculating and executing its move."
        )

        tk.Label(
            self.container,
            text=detail,
            font=("Arial", 10),
            bg=BG,
            fg=MUTED,
        ).pack()

        self.set_status("READY", "GAME IN PROGRESS")

    def show_promotion_screen(self, promotion_info):
        """Show the promotion workflow on Tkinter's main thread."""
        self.clear_screen()
        self.current_screen = "promotion"
        self.promotion_info = promotion_info
        self.selected_promotion_suffix = None

        self.create_header("PAWN PROMOTION", lambda: None)

        tk.Label(
            self.container,
            text="♟  →  ♕",
            font=("Arial", 38, "bold"),
            bg=BG,
            fg=YELLOW,
        ).pack(pady=(12, 4))

        side = promotion_info.get("side")
        piece_names = {
            "q": "Queen",
            "r": "Rook",
            "b": "Bishop",
            "n": "Knight",
        }

        if side == "ONYX":
            suffix = promotion_info["suffix"]
            piece_name = promotion_info["piece"]
            tk.Label(
                self.container,
                text=f"ONYX has promoted its pawn to a {piece_name}!",
                font=("Arial", 15, "bold"),
                bg=BG,
                fg=TEXT,
            ).pack(pady=(4, 8))

            instruction = (
                f"Please replace the pawn with a {piece_name} "
                "to continue the game."
            )
            self.promotion_instruction = tk.Label(
                self.container,
                text=instruction,
                font=("Arial", 12),
                bg=BG,
                fg=MUTED,
                wraplength=700,
                justify="center",
            )
            self.promotion_instruction.pack(pady=(0, 12))
            self.selected_promotion_suffix = suffix
            self._create_promotion_confirm_button()
        else:
            tk.Label(
                self.container,
                text="Choose the piece for your promotion.",
                font=("Arial", 14, "bold"),
                bg=BG,
                fg=TEXT,
            ).pack(pady=(4, 10))

            options = tk.Frame(self.container, bg=BG)
            options.pack(pady=(0, 8))

            for suffix, name in piece_names.items():
                tk.Button(
                    options,
                    text=name.upper(),
                    font=("Arial", 10, "bold"),
                    bg=PANEL_LIGHT,
                    fg=TEXT,
                    activebackground=BLUE_HOVER,
                    activeforeground="white",
                    relief="flat",
                    bd=0,
                    cursor="hand2",
                    command=lambda choice=suffix: self.select_human_promotion(choice),
                ).pack(side="left", padx=6, ipadx=12, ipady=9)

            self.promotion_instruction = tk.Label(
                self.container,
                text="Select a piece to continue.",
                font=("Arial", 10),
                bg=BG,
                fg=MUTED,
            )
            self.promotion_instruction.pack(pady=(2, 8))
            self._create_promotion_confirm_button()
            self.promotion_confirm_button.configure(state="disabled")

        self.set_status("WARNING", "PAWN PROMOTION - ACTION REQUIRED")

    def _create_promotion_confirm_button(self):
        self.promotion_confirm_button = tk.Button(
            self.container,
            text="PIECE REPLACED · CONTINUE",
            font=("Arial", 11, "bold"),
            bg=GREEN,
            fg="#10151D",
            activebackground="#52D99D",
            activeforeground="#10151D",
            relief="flat",
            bd=0,
            cursor="hand2",
            command=self.confirm_promotion,
        )
        self.promotion_confirm_button.pack(pady=(4, 8), ipadx=24, ipady=10)

    def select_human_promotion(self, suffix):
        if self.current_screen != "promotion":
            return

        names = {"q": "Queen", "r": "Rook", "b": "Bishop", "n": "Knight"}
        self.selected_promotion_suffix = suffix
        piece_name = names[suffix]
        self.promotion_instruction.configure(
            text=(
                f"Please replace the pawn with a {piece_name}, "
                "then confirm to continue the game."
            ),
            fg=TEXT,
        )
        self.promotion_confirm_button.configure(state="normal")

    def confirm_promotion(self):
        suffix = self.selected_promotion_suffix
        if suffix not in ("q", "r", "b", "n"):
            return

        self.promotion_confirm_button.configure(
            state="disabled",
            text="CONFIRMING...",
        )

        if not self.game_session.confirm_promotion(suffix):
            self.promotion_confirm_button.configure(
                state="normal",
                text="PIECE REPLACED · CONTINUE",
            )

    def show_finished_screen(self, result):

        self.clear_screen()
        self.current_screen = "game_finished"

        self.create_header("GAME OVER", self.show_home)

        tk.Label(
            self.container,
            text="♟",
            font=("Arial", 54, "bold"),
            bg=BG,
            fg=GREEN,
        ).pack(pady=(28, 8))

        tk.Label(
            self.container,
            text="GAME FINISHED",
            font=("Arial", 23, "bold"),
            bg=BG,
            fg=TEXT,
        ).pack(pady=(0, 10))

        tk.Label(
            self.container,
            text=f"Result: {result}",
            font=("Arial", 12),
            bg=BG,
            fg=MUTED,
        ).pack()

        self.create_action_button(
            self.container,
            "BACK TO HOME",
            self.show_home,
            PANEL_LIGHT,
        )

        self.set_status("IDLE", "GAME FINISHED")

    def show_error_screen(self, error):

        self.clear_screen()
        self.current_screen = "session_error"

        self.create_header("SYSTEM ERROR", self.show_home)

        tk.Label(
            self.container,
            text="!",
            font=("Arial", 48, "bold"),
            bg=BG,
            fg=RED,
        ).pack(pady=(28, 8))

        tk.Label(
            self.container,
            text="GAME INITIALIZATION FAILED",
            font=("Arial", 18, "bold"),
            bg=BG,
            fg=TEXT,
        ).pack(pady=(0, 10))

        tk.Label(
            self.container,
            text=str(error),
            font=("Arial", 9),
            bg=BG,
            fg=MUTED,
            wraplength=650,
            justify="center",
        ).pack(padx=40)

        self.create_action_button(
            self.container,
            "BACK TO HOME",
            self.show_home,
            PANEL_LIGHT,
        )

        self.set_status("ERROR", "CHECK SYSTEM")

    def show_homing_failed_screen(self, failure):
        """Display a dedicated homing fault after the worker has secured hardware."""
        axis = str(failure.get("axis", "UNKNOWN")).upper()
        if axis not in ("J1", "J2", "Z"):
            axis = "UNKNOWN"

        self.clear_screen()
        self.current_screen = "homing_failed"
        self.create_header("HOMING FAILED", self.return_home_after_homing_failure)

        tk.Label(
            self.container,
            text="⚠",
            font=("Arial", 42, "bold"),
            bg=BG,
            fg=RED,
        ).pack(pady=(8, 2))

        tk.Label(
            self.container,
            text="ROBOT INITIALIZATION FAILED",
            font=("Arial", 17, "bold"),
            bg=BG,
            fg=TEXT,
        ).pack(pady=(0, 5))

        axis_text = (
            f"{axis} AXIS HOMING FAILED"
            if axis != "UNKNOWN"
            else "HOMING SEQUENCE FAILED"
        )
        tk.Label(
            self.container,
            text=axis_text,
            font=("Arial", 11, "bold"),
            bg=BG,
            fg=RED,
        ).pack(pady=(0, 8))

        tk.Label(
            self.container,
            text=(
                "Robot initialization was unsuccessful. Please check that all motors, "
                "motor drivers and electrical connections are properly connected and "
                "functioning.\n\nPlease correct the issue and try again."
            ),
            font=("Arial", 10),
            bg=BG,
            fg=MUTED,
            wraplength=680,
            justify="center",
        ).pack(padx=42, pady=(0, 12))

        self.create_action_button(
            self.container,
            "RETURN TO HOME",
            self.return_home_after_homing_failure,
            PANEL_LIGHT,
        )
        self.set_status("ERROR", "HOMING FAILED - CHECK MOTORS AND CONNECTIONS")

    def return_home_after_homing_failure(self):
        """Return HOME only after the GameSession worker has fully exited."""
        if self.game_session.is_running():
            self.root.after(100, self.return_home_after_homing_failure)
            return

        self.show_home()
        self.set_status("IDLE", "ROBOT NOT INITIALIZED")

    # -----------------------------------------------------
    # GENERIC PAGE
    # -----------------------------------------------------

    def show_placeholder(self, title, description, back_label):

        self.create_header(title, self.show_home)

        tk.Label(
            self.container, text=title, font=("Arial", 21, "bold"), bg=BG, fg=TEXT
        ).pack(pady=(65, 12))

        tk.Label(
            self.container, text=description, font=("Arial", 10), bg=BG, fg=MUTED
        ).pack()

        self.create_action_button(
            self.container, f"← {back_label}", self.show_home, PANEL_LIGHT
        )

    # -----------------------------------------------------
    # SHARED UI COMPONENTS
    # -----------------------------------------------------

    def create_header(self, title, back_command):

        # During an active game, the back arrow directly offers QUIT to HOME.
        # All other screens retain their existing back navigation.
        if self.current_screen == "turn":
            back_command = self.quit_current_game

        header = tk.Frame(self.container, bg=BG)
        header.pack(fill="x", padx=24, pady=(15, 5))

        back_button = tk.Button(
            header,
            text="←",
            font=("Arial", 20, "bold"),
            bg=PANEL,
            fg=TEXT,
            activebackground=BLUE,
            activeforeground="white",
            relief="flat",
            bd=0,
            width=3,
            command=back_command,
        )
        back_button.pack(side="left", padx=(0, 14))

        tk.Label(header, text=title, font=("Arial", 15, "bold"), bg=BG, fg=TEXT).pack(
            side="left", pady=7
        )

        self.create_power_button(header)

    def create_action_button(self, parent, text, command, color=BLUE):

        button = tk.Button(
            parent,
            text=text,
            font=("Arial", 11, "bold"),
            bg=color,
            fg="white",
            activebackground=BLUE_HOVER,
            activeforeground="white",
            relief="flat",
            bd=0,
            command=command,
        )

        button.pack(pady=25, ipadx=35, ipady=10)

    # -----------------------------------------------------
    # POWER MENU
    # -----------------------------------------------------

    def create_power_button(self, parent):

        button = tk.Button(
            parent,
            text="⏻",
            font=("Arial", 19, "bold"),
            bg=BG,
            fg=MUTED,
            activebackground=PANEL,
            activeforeground=TEXT,
            relief="flat",
            bd=0,
            width=3,
            command=self.show_power_menu,
        )

        button.pack(side="right")

    def show_power_menu(self):

        dialog = tk.Toplevel(self.root)
        dialog.title("ONYX-Pro Power")
        dialog.geometry("340x225")
        dialog.resizable(False, False)
        dialog.configure(bg=PANEL)
        dialog.transient(self.root)
        dialog.grab_set()

        tk.Label(
            dialog, text="POWER OPTIONS", font=("Arial", 14, "bold"), bg=PANEL, fg=TEXT
        ).pack(pady=(18, 12))

        tk.Button(
            dialog,
            text="SHUTDOWN",
            font=("Arial", 10, "bold"),
            bg=RED,
            fg="white",
            relief="flat",
            command=lambda: self.confirm_power(dialog, "shutdown"),
        ).pack(fill="x", padx=35, pady=5, ipady=7)

        tk.Button(
            dialog,
            text="RESTART",
            font=("Arial", 10, "bold"),
            bg=PANEL_LIGHT,
            fg=TEXT,
            relief="flat",
            command=lambda: self.confirm_power(dialog, "restart"),
        ).pack(fill="x", padx=35, pady=5, ipady=7)

        tk.Button(
            dialog,
            text="CANCEL",
            font=("Arial", 10, "bold"),
            bg=PANEL_LIGHT,
            fg=TEXT,
            activebackground=BLUE_HOVER,
            activeforeground="white",
            relief="flat",
            bd=0,
            cursor="hand2",
            command=dialog.destroy,
        ).pack(fill="x", padx=35, pady=5, ipady=7)

    def confirm_power(self, dialog, action):

        dialog.grab_release()
        dialog.destroy()

        if self.power_action_pending:
            return

        label = "shut down" if action == "shutdown" else "restart"

        if not messagebox.askyesno(
            "ONYX-Pro", f"Are you sure you want to {label} ONYX-Pro?"
        ):
            return

        # Si hay una sesión activa, solicitar una parada coordinada.
        # El worker espera a que termine el movimiento/captura en curso.
        if self.game_session.is_running():
            if self.game_session.request_power_action(action):
                self.power_action_pending = True
                self.show_session_progress(
                    "SAFE SHUTDOWN" if action == "shutdown" else "SAFE RESTART",
                    "Finishing the current robot action and securing the chess piece...",
                )
                self.set_status("WARNING", "WAITING FOR SAFE ROBOT POSITION")
            else:
                messagebox.showwarning(
                    "ONYX-Pro",
                    "Another session action is already in progress. Please wait.",
                )
            return

        # En HOME o sin una sesión activa, no hay una acción de juego que esperar.
        self.execute_power_action(action)

    def quit_current_game(self):
        """Ask directly before safely quitting the active game and returning HOME."""
        if self.home_action_pending or self.power_action_pending:
            return

        confirmed = messagebox.askyesno(
            "QUIT GAME",
            "Are you sure you want to quit the current game and return to HOME?",
        )
        if not confirmed:
            return

        self._begin_return_home()

    def _begin_return_home(self):
        """Reuse the coordinated, safe HOME transition from every entry point."""
        if self.home_action_pending or self.power_action_pending:
            return

        if self.game_session.request_home_action():
            self.home_action_pending = True
            self.show_session_progress(
                "RETURNING TO HOME",
                "Finishing the current robot action and resetting the Capture Board...",
            )
            self.set_status("WARNING", "WAITING FOR SAFE ROBOT POSITION")
            return

        if self.game_session.is_running():
            messagebox.showwarning(
                "ONYX-Pro",
                "Another session action is already in progress. Please wait.",
            )
            return

        self.show_home()
        self.set_status("IDLE", "ROBOT NOT INITIALIZED")

    def confirm_home(self, dialog):
        dialog.grab_release()
        dialog.destroy()

        if self.home_action_pending or self.power_action_pending:
            return

        confirmed = messagebox.askyesno(
            "Return to HOME",
            "Are you sure you want to abandon the current game and return to HOME?\n\n"
            "Before starting another game, restore all chess pieces to their starting positions.",
        )
        if not confirmed:
            return

        self._begin_return_home()

    def wait_for_home_exit(self):
        """Wait until hardware cleanup is complete before showing HOME."""
        if self.game_session.is_running():
            self.root.after(100, self.wait_for_home_exit)
            return

        self.home_action_pending = False
        self.power_action_pending = False
        self.show_home()
        self.set_status("IDLE", "ROBOT NOT INITIALIZED")

    def wait_for_session_exit(self, action):
        """Espera a que el hilo termine también su limpieza de hardware."""
        if self.game_session.is_running():
            self.root.after(100, lambda: self.wait_for_session_exit(action))
            return

        self.execute_power_action(action)

    def execute_power_action(self, action):
        command = (
            ["sudo", "/usr/sbin/shutdown", "-h", "now"]
            if action == "shutdown"
            else ["sudo", "/usr/sbin/shutdown", "-r", "now"]
        )

        try:
            subprocess.Popen(command)
        except Exception as error:
            self.power_action_pending = False
            messagebox.showerror("Power error", str(error))

    # -----------------------------------------------------
    # STATUS MANAGEMENT
    # -----------------------------------------------------

    def set_status(self, status, detail=""):

        states = {
            "READY": (GREEN, "SYSTEM READY"),
            "WARNING": (YELLOW, "WARNING"),
            "ERROR": (RED, "SYSTEM ERROR"),
            "BUSY": (BLUE, "SYSTEM BUSY"),
            "IDLE": (GRAY, "SYSTEM IDLE"),
        }

        color, label = states.get(status, (GRAY, "SYSTEM IDLE"))

        self.status_indicator.configure(fg=color)
        self.status_label.configure(text=label, fg=color)

        self.status_detail.configure(text=detail)


# =========================================================
# APPLICATION START
# =========================================================

if __name__ == "__main__":

    root = tk.Tk()
    app = OnyxApp(root)

    app.set_status("IDLE", "ROBOT NOT INITIALIZED")

    root.mainloop()
