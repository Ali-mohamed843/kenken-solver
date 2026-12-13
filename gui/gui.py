import functools
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk, filedialog, messagebox

from algorithms import backtracking
from algorithms import genetic
from algorithms import memetic
from benchmark import constraint_accuracy
from core.common import (Puzzle, SolverStopped, generate, to_text, from_text, load_puzzle,
                    save_puzzle, empty_grid, copy_grid, fitness, normalize_puzzle)
from gui.compare_window import CompareWindow
from gui.theme import COLORS, apply_theme, font, make_card, make_divider, blend
from core.puzzles import PUZZLES

SOLVERS = {"Backtracking": backtracking.solve, "Genetic": genetic.solve, "Memetic": memetic.solve}
BOARD_PIXELS = 480
MARGIN_PIXELS = 12
BOARD = {"grid_line": "#CBD2E3", "cage_border": "#1B2540", "digit": "#23408E", "digit_ok": "#1E7B46",
         "digit_wrong": "#B42318", "cage_label": "#4A5578", "peer_tint": "#FFE9A8"}
# Soft background colours for the cages. Neighbouring cages never share one (see color_cages).
CAGE_TINTS = ["#E8F0FC", "#FDF0E1", "#E5F4EB", "#F1E9F8", "#FBF5D6"]
CHART_HEIGHT = 110
CHART_MAX_POINTS = 600
BOARD_HINT = "Click a cell and type 1 to N. Arrow keys move, Delete clears. Wrong digits turn red."
LIVE_LABELS = {"Backtracking": ("Placements", "Filled cells", "Accuracy"),
               "Evolution": ("Generation", "Best fitness", "Accuracy")}
ARROW_KEY_STEPS = {"Up": (-1, 0), "Down": (1, 0), "Left": (0, -1), "Right": (0, 1)}
TEXT_FORMAT_HELP = ("Line 1: size N (3-9). Next N lines: a cage label per cell (same label = same cage).\n"
                    "Then per cage: label target op, e.g. 'A 12+', 'B 2/', 'C 3' (op: + - * / or none).")

SETTINGS = [
    ("step_delay", "Backtracking step delay (ms)", int, 0, 0, 1000, 10),
    ("population_size", "Population size", int, 150, 2, 5000, 10),
    ("generations", "Generations", int, 1000, 1, 1000000, 100),
    ("mutation_rate", "Mutation rate (per row)", float, 0.15, 0.0, 1.0, 0.05),
    ("crossover_rate", "Crossover rate", float, 0.9, 0.0, 1.0, 0.05),
    ("tournament_size", "Tournament size", int, 3, 1, 50, 1),
    ("elite", "Elitism (kept best)", int, 2, 0, 100, 1),
    ("stall_limit", "Restart after N stuck gens (0=off)", int, 150, 0, 100000, 10),
    ("ls_steps", "MA local-search steps", int, 40, 0, 10000, 10),
    ("time_limit", "Time limit (s)", int, 60, 1, 600, 1),
]
# How the settings window groups the spinboxes above.
SETTING_GROUPS = [
    ("Run limits", ("time_limit", "step_delay")),
    ("Population", ("population_size", "generations", "elite", "stall_limit")),
    ("Variation", ("mutation_rate", "crossover_rate", "tournament_size", "ls_steps")),
]
EVOLUTION_SETTINGS = ("population_size", "generations", "mutation_rate", "crossover_rate",
                      "tournament_size", "elite", "stall_limit")
OPERATOR_SETTINGS = [
    ("selection", "Parent selection", {"Tournament": "tournament", "Roulette wheel": "roulette",
                                       "Rank": "rank"}),
    ("crossover_method", "Crossover", {"Row uniform": "row_uniform", "One-point (rows)": "one_point"}),
    ("mutation", "Mutation", {"Swap": "swap", "Inversion": "inversion", "Scramble": "scramble"}),
    ("survivor", "Survivor selection", {"Generational + elitism": "generational",
                                        "(mu + lambda)": "mu_plus_lambda"}),
]
RESULT_COLUMNS = [("algorithm", "Algorithm", 95), ("correct", "Correct?", 65), ("violations", "Violations", 75),
                  ("time", "Time (s)", 65), ("work", "Work", 120), ("note", "Note", 190)]


class App:
    def __init__(self, root):
        self.root = root
        root.title("KenKen Solver")
        apply_theme(root)
        self.solver_thread = None
        self.stop_requested = threading.Event()
        self.latest_progress = None
        self.final_outcome = None
        self.selected_cell = None
        self.wrong_cells = set()
        self.grid_is_solved = False
        self.cage_tints = []

        self.result_grids = {}
        self.history = []
        self.chart_mode = "Evolution"
        self.settings_window = None
        self.status_text = tk.StringVar(value="Pick a puzzle, then press Solve or play by hand.")
        self.create_settings()
        self.run_time_limit = self.setting("time_limit")

        self.build_header()
        self.build_controls()
        body = ttk.Frame(root)
        body.pack(fill="both", expand=True, padx=14, pady=(10, 0))
        board_card, board_inner = make_card(body, padding=12)
        board_card.pack(side="left", anchor="n")
        canvas_pixels = BOARD_PIXELS + 2 * MARGIN_PIXELS
        self.canvas = tk.Canvas(board_inner, width=canvas_pixels, height=canvas_pixels,
                                bg=COLORS["card"], highlightthickness=0)
        self.canvas.pack()
        ttk.Label(board_inner, text=BOARD_HINT, style="CardMuted.TLabel", wraplength=canvas_pixels).pack(
            anchor="w", padx=MARGIN_PIXELS, pady=(6, 0))
        side_panel = ttk.Frame(body)
        side_panel.pack(side="left", fill="both", expand=True, padx=(14, 0))
        self.build_progress(side_panel)
        self.build_results(side_panel)
        self.canvas.bind("<Button-1>", self.on_click)
        root.bind("<Key>", self.on_key)
        self.build_status_bar()
        self.set_puzzle(Puzzle.from_dict(PUZZLES["4x4"]))

    # ------------------------------------------------------------------ layout
    def build_header(self):
        header = tk.Frame(self.root, bg=COLORS["header"])
        header.pack(fill="x")

        logo = tk.Canvas(header, width=38, height=38, bg=COLORS["header"], highlightthickness=0)
        logo.create_rectangle(3, 3, 35, 35, outline=COLORS["accent"], width=2)
        logo.create_line(19, 3, 19, 22, fill=COLORS["accent"], width=2)
        logo.create_line(3, 22, 35, 22, fill=COLORS["accent"], width=2)
        logo.create_text(6, 5, text="6\u00d7", anchor="nw", fill="#FFFFFF", font=font(7, "bold"))
        logo.pack(side="left", padx=(16, 10), pady=8)

        titles = tk.Frame(header, bg=COLORS["header"])
        titles.pack(side="left")
        tk.Label(titles, text="KenKen Solver", bg=COLORS["header"], fg="#FFFFFF",
                 font=font(15, "bold")).pack(anchor="w")
        tk.Label(titles, text="Backtracking, genetic and memetic solvers", bg=COLORS["header"],
                 fg=COLORS["header_sub"], font=font(9)).pack(anchor="w")

        ttk.Button(header, text="Settings\u2026", style="Header.TButton",
                   command=self.open_settings).pack(side="right", padx=(6, 16))
        ttk.Button(header, text="Compare / Benchmark\u2026", style="Header.TButton",
                   command=self.open_compare).pack(side="right")

    def add_group(self, parent, title, first=False):
        """One labelled group of controls inside the toolbar; returns the row to pack widgets into."""
        if not first:
            make_divider(parent).pack(side="left", fill="y", padx=14)
        column = ttk.Frame(parent, style="Card.TFrame")
        column.pack(side="left")
        ttk.Label(column, text=title, style="CardMuted.TLabel").pack(anchor="w", pady=(0, 4))
        row = ttk.Frame(column, style="Card.TFrame")
        row.pack(anchor="w")
        return row

    def build_controls(self):
        toolbar_card, toolbar = make_card(self.root, padding=10)
        toolbar_card.pack(fill="x", padx=14, pady=(12, 0))

        puzzle_row = self.add_group(toolbar, "Puzzle", first=True)
        self.sample_box = ttk.Combobox(puzzle_row, values=list(PUZZLES), width=6, state="readonly")
        self.sample_box.set("4x4")
        self.sample_box.bind("<<ComboboxSelected>>", self.on_sample_selected)
        self.sample_box.pack(side="left", padx=(0, 10))
        ttk.Label(puzzle_row, text="Random size", style="Card.TLabel").pack(side="left", padx=(0, 4))
        self.random_size = tk.IntVar(value=4)
        ttk.Spinbox(puzzle_row, from_=3, to=9, textvariable=self.random_size, width=3).pack(
            side="left", padx=(0, 4))
        for button_text, button_action in [("New", self.new_random_puzzle), ("Enter\u2026", self.enter_puzzle),
                                           ("Load\u2026", self.load), ("Save\u2026", self.save)]:
            ttk.Button(puzzle_row, text=button_text, command=button_action).pack(side="left", padx=(4, 0))

        hand_row = self.add_group(toolbar, "Play by hand")
        for button_text, button_action in [("Check", self.check), ("Clear", self.clear)]:
            ttk.Button(hand_row, text=button_text, command=button_action).pack(side="left", padx=(0, 4))

        solve_row = self.add_group(toolbar, "Solve")
        self.solver_box = ttk.Combobox(solve_row, values=list(SOLVERS), width=12, state="readonly")
        self.solver_box.set("Backtracking")
        self.solver_box.pack(side="left", padx=(0, 8))
        self.solve_button = ttk.Button(solve_row, text="Solve", style="Accent.TButton", command=self.solve)
        self.solve_button.pack(side="left", padx=(0, 4))
        self.stop_button = ttk.Button(solve_row, text="Stop", style="Stop.TButton",
                                      command=self.stop_requested.set, state="disabled")
        self.stop_button.pack(side="left")

    def build_status_bar(self):
        bar = tk.Frame(self.root, bg=COLORS["card"], highlightbackground=COLORS["line"], highlightthickness=1)
        bar.pack(fill="x", pady=(12, 0))
        ttk.Label(bar, textvariable=self.status_text, style="Card.TLabel", anchor="w").pack(
            fill="x", padx=16, pady=6)

    # ---------------------------------------------------------------- settings
    def create_settings(self):
        self.settings = {}
        for key, label, kind, default, smallest, largest, step in SETTINGS:
            variable = tk.DoubleVar(value=default) if kind is float else tk.IntVar(value=default)
            self.settings[key] = (variable, kind, default, smallest, largest)
        self.operator_choices = {}
        for key, label, options in OPERATOR_SETTINGS:
            self.operator_choices[key] = tk.StringVar(value=next(iter(options)))

    def open_settings(self):
        if self.settings_window is not None and self.settings_window.winfo_exists():
            self.settings_window.lift()
            return
        window = tk.Toplevel(self.root)
        window.title("Settings")
        window.configure(bg=COLORS["bg"])
        window.resizable(False, False)
        window.transient(self.root)
        self.settings_window = window

        frame = ttk.Frame(window, padding=14)
        frame.pack()
        left_column = ttk.Frame(frame)
        left_column.grid(row=0, column=0, sticky="n")
        right_column = ttk.Frame(frame)
        right_column.grid(row=0, column=1, sticky="n", padx=(12, 0))
        columns = {"Run limits": left_column, "Population": left_column, "Variation": right_column}
        details = {setting[0]: setting for setting in SETTINGS}
        for title, keys in SETTING_GROUPS:
            card, inner = make_card(columns[title], title=title)
            card.pack(fill="x", pady=(0, 10))
            for row, key in enumerate(keys):
                _, label, kind, default, smallest, largest, step = details[key]
                ttk.Label(inner, text=label, style="Card.TLabel").grid(row=row, column=0, sticky="w", pady=3)
                spinbox = ttk.Spinbox(inner, from_=smallest, to=largest, increment=step,
                                      textvariable=self.settings[key][0], width=9)
                if kind is float:
                    spinbox.configure(format="%.2f")
                spinbox.grid(row=row, column=1, sticky="e", padx=(24, 0), pady=3)
            inner.columnconfigure(0, weight=1)

        card, inner = make_card(right_column, title="GA / MA operators")
        card.pack(fill="x", pady=(0, 10))
        for row, (key, label, options) in enumerate(OPERATOR_SETTINGS):
            ttk.Label(inner, text=label, style="Card.TLabel").grid(row=row, column=0, sticky="w", pady=3)
            ttk.Combobox(inner, values=list(options), textvariable=self.operator_choices[key],
                         state="readonly", width=20).grid(row=row, column=1, sticky="e", padx=(24, 0), pady=3)
        inner.columnconfigure(0, weight=1)

        def reset_defaults():
            for variable, kind, default, smallest, largest in self.settings.values():
                variable.set(default)
            for key, label, options in OPERATOR_SETTINGS:
                self.operator_choices[key].set(next(iter(options)))

        buttons = ttk.Frame(frame)
        buttons.grid(row=1, column=0, columnspan=2, sticky="e")
        ttk.Button(buttons, text="Done", style="Accent.TButton", command=window.destroy).pack(side="right")
        ttk.Button(buttons, text="Reset defaults", command=reset_defaults).pack(side="right", padx=(0, 8))

    def setting(self, key):
        variable, kind, default, smallest, largest = self.settings[key]
        try:
            value = kind(variable.get())
        except (tk.TclError, ValueError):
            return default
        return max(smallest, min(largest, value))

    def solver_options(self, solver_name, for_compare=False):
        options = {"time_limit": self.setting("time_limit")}
        if solver_name == "Backtracking":
            if not for_compare:
                options["step_delay"] = self.setting("step_delay")
            return options
        for key in EVOLUTION_SETTINGS:
            options[key] = self.setting(key)
        options.update(self.operator_options())
        if solver_name == "Memetic":
            options["ls_steps"] = self.setting("ls_steps")
        return options

    def operator_options(self):
        chosen = {}
        for key, label, options in OPERATOR_SETTINGS:
            shown_name = self.operator_choices[key].get()
            chosen[key] = options.get(shown_name, next(iter(options.values())))
        return chosen

    def operator_names(self):
        return {label: self.operator_choices[key].get() for key, label, options in OPERATOR_SETTINGS}

    # ---------------------------------------------------------- live progress
    def build_progress(self, parent):
        box, inner = make_card(parent, padding=12)
        box.pack(fill="x")
        heading = ttk.Frame(inner, style="Card.TFrame")
        heading.pack(fill="x")
        self.progress_title = tk.StringVar()
        self.progress_operators = tk.StringVar()
        ttk.Label(heading, textvariable=self.progress_title, style="CardBold.TLabel").pack(side="left")
        ttk.Label(heading, textvariable=self.progress_operators, style="CardMuted.TLabel").pack(
            side="right", padx=(16, 0))
        self.progress_bar = ttk.Progressbar(inner, mode="determinate", maximum=1.0)
        self.progress_bar.pack(fill="x", pady=(8, 4))
        self.progress_time = tk.StringVar()
        ttk.Label(inner, textvariable=self.progress_time, style="CardMuted.TLabel").pack(anchor="w")

        metrics = ttk.Frame(inner, style="Card.TFrame")
        metrics.pack(fill="x", pady=(8, 0))
        self.metric_names = []
        self.metric_values = []
        for column in range(3):
            metrics.columnconfigure(column, weight=1, uniform="metric")
            tile = tk.Frame(metrics, bg=COLORS["tile"], padx=10, pady=5)
            tile.grid(row=0, column=column, sticky="ew", padx=(0 if column == 0 else 8, 0))
            name = tk.StringVar()
            value = tk.StringVar()
            tk.Label(tile, textvariable=name, bg=COLORS["tile"], fg=COLORS["muted"], font=font(8)).pack(anchor="w")
            tk.Label(tile, textvariable=value, bg=COLORS["tile"], fg=COLORS["ink"],
                     font=font(15, "bold")).pack(anchor="w")
            self.metric_names.append(name)
            self.metric_values.append(value)

        chart_card, chart_inner = make_card(parent, title="", padding=10)
        chart_card.pack(fill="x", pady=(10, 0))
        self.chart_title = chart_card.title_label
        self.chart = tk.Canvas(chart_inner, height=CHART_HEIGHT, bg=COLORS["card"], highlightthickness=0)
        self.chart.pack(fill="x")
        self.chart.bind("<Configure>", lambda event: self.draw_chart())

    def reset_progress(self, solver_name=None):
        self.history = []
        self.chart_mode = "Backtracking" if solver_name == "Backtracking" else "Evolution"
        if solver_name is None:
            self.progress_title.set("No solver running")
            self.progress_operators.set("")
            self.progress_time.set("Press Solve to watch the search here.")
        else:
            self.progress_title.set(f"{solver_name} running\u2026")
            if solver_name == "Backtracking":
                self.progress_operators.set("MRV + cage pruning")
            else:
                self.progress_operators.set(" \u00b7 ".join(self.operator_names().values()))
            self.progress_time.set("Starting\u2026")
        self.progress_bar["value"] = 0
        for name, value in zip(LIVE_LABELS[self.chart_mode], self.metric_names):
            value.set(name)
        for value in self.metric_values:
            value.set("-")
        if self.chart_mode == "Backtracking":
            self.chart_title.configure(text="Filled cells per placement")
        else:
            self.chart_title.configure(text="Best fitness per generation (0 = solved)")
        self.draw_chart()

    def update_progress(self, grid, steps, elapsed):
        self.update_progress_time(elapsed)
        value = self.chart_value(grid)
        if self.chart_mode == "Backtracking":
            shown_value = f"{value} of {self.puzzle.size ** 2}"
        else:
            shown_value = f"{value:.1f}"
        accuracy = constraint_accuracy(grid, self.puzzle.to_dict())
        self.metric_values[0].set(f"{steps:,}")
        self.metric_values[1].set(shown_value)
        self.metric_values[2].set(f"{accuracy:.0%}")
        self.draw_chart((steps, value))

    def chart_value(self, grid):
        if self.chart_mode == "Backtracking":
            return sum(1 for row_values in grid for cell_value in row_values if cell_value)
        return fitness(grid, self.normalized_puzzle, normalized=True)

    def draw_chart(self, latest_point=None):
        history = list(self.history)
        if latest_point is not None and (not history or history[-1][0] < latest_point[0]):
            history.append(latest_point)
        chart = self.chart
        chart.delete("all")
        width = max(chart.winfo_width(), 200)
        height = max(chart.winfo_height(), CHART_HEIGHT)
        left, right, top, bottom = 40, width - 12, 12, height - 22
        small = font(8)
        for fraction in (0, 0.5, 1):
            y = bottom - (bottom - top) * fraction
            chart.create_line(left, y, right, y, fill=COLORS["line"] if fraction else COLORS["muted"])
        if self.chart_mode == "Backtracking":
            x_label = "placements"
        else:
            x_label = "generation"
        chart.create_text(left, bottom + 5, text=x_label, anchor="nw", fill=COLORS["muted"], font=small)
        if not history:
            chart.create_text((left + right) / 2, (top + bottom) / 2, text="The curve appears while a solver runs.",
                              fill=COLORS["muted"], font=font(9))
            return

        last_step = max(history[-1][0], 1)
        if self.chart_mode == "Backtracking":
            top_value = self.puzzle.size ** 2
            top_text = str(top_value)
        else:
            top_value = max(max(value for step, value in history), 1)
            top_text = f"{top_value:.1f}"
        chart.create_text(left - 6, top, text=top_text, anchor="e", fill=COLORS["muted"], font=small)
        chart.create_text(left - 6, bottom, text="0", anchor="e", fill=COLORS["muted"], font=small)
        chart.create_text(right, bottom + 5, text=f"{last_step:,}", anchor="ne", fill=COLORS["muted"], font=small)

        points = []
        for step, value in history:
            points.append(left + (right - left) * step / last_step)
            points.append(bottom - (bottom - top) * min(value, top_value) / top_value)
        if len(points) >= 4:
            chart.create_polygon(*points, points[-2], bottom, points[0], bottom,
                                 fill=COLORS["accent_soft"], outline="")
            chart.create_line(*points, fill=COLORS["accent"], width=2, joinstyle="round")
        last_x, last_y = points[-2], points[-1]
        chart.create_oval(last_x - 4, last_y - 4, last_x + 4, last_y + 4, fill=COLORS["accent"],
                          outline=COLORS["card"], width=2)
        last_value = history[-1][1]
        chart.create_text(last_x - 8, last_y - 4, text=f"{last_value:g}" if self.chart_mode == "Backtracking"
                          else f"{last_value:.1f}", anchor="se", fill=COLORS["accent_dark"],
                          font=font(9, "bold"))

    def update_progress_time(self, elapsed):
        self.progress_bar["value"] = min(1.0, elapsed / max(self.run_time_limit, 1e-9))
        self.progress_time.set(f"Time used: {elapsed:.1f} s of {self.run_time_limit} s")

    # ------------------------------------------------------------------ results
    def build_results(self, parent):
        card, inner = make_card(parent, title="Results", padding=12)
        card.pack(fill="both", expand=True, pady=(10, 0))
        ttk.Label(inner, text="Click a row to show that algorithm's grid", style="CardMuted.TLabel").pack(
            anchor="w", pady=(0, 6))
        table_frame = ttk.Frame(inner, style="Card.TFrame")
        table_frame.pack(fill="both", expand=True)
        self.results_table = ttk.Treeview(table_frame, columns=[key for key, _, _ in RESULT_COLUMNS],
                                          show="headings", height=4, selectmode="browse")
        for key, heading, width in RESULT_COLUMNS:
            self.results_table.heading(key, text=heading)
            self.results_table.column(key, width=width, anchor="w" if key == "note" else "center")
        self.results_table.tag_configure("yes", foreground=COLORS["ok"])
        self.results_table.tag_configure("no", foreground=COLORS["danger"])
        scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=self.results_table.yview)
        self.results_table.configure(yscrollcommand=scrollbar.set)
        self.results_table.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="left", fill="y")
        self.results_table.bind("<<TreeviewSelect>>", self.on_result_selected)

    def clear_results(self):
        self.results_table.delete(*self.results_table.get_children())
        self.result_grids = {}

    def add_result(self, solver_name, grid, steps, elapsed, how_it_ended):
        mistake_count, _ = self.puzzle.find_mistakes(grid)
        solved = self.puzzle.is_solved(grid)
        empty_count = sum(row.count(0) for row in grid)

        if solved:
            note = "Solved"
        elif how_it_ended == "stopped":
            note = "Stopped by user"
        elif how_it_ended == "no_solution":
            note = "Proved: no solution exists"
        elif how_it_ended.startswith("error"):
            note = how_it_ended
        elif solver_name == "Backtracking" or elapsed >= self.run_time_limit * 0.99:
            note = "Time limit reached"
        else:
            note = "Generation limit reached"
        if empty_count and not solved:
            note += f" ({empty_count} empty cells)"

        unit = "placements" if solver_name == "Backtracking" else "generations"
        row_values = [solver_name, "Yes" if solved else "No", mistake_count, f"{elapsed:.2f}",
                      f"{steps:,} {unit}", note]
        item = self.results_table.insert("", "end", values=row_values, tags=("yes" if solved else "no",))
        self.results_table.see(item)
        self.result_grids[item] = (solver_name, copy_grid(grid))

    def on_result_selected(self, event):
        selection = self.results_table.selection()
        if not selection or self.solver_is_running() or selection[0] not in self.result_grids:
            return
        solver_name, grid = self.result_grids[selection[0]]
        self.grid = copy_grid(grid)
        self.selected_cell = None
        mistake_count, self.wrong_cells = self.puzzle.find_mistakes(self.grid)
        self.grid_is_solved = self.puzzle.is_solved(self.grid)
        verdict = "solved" if self.grid_is_solved else f"{mistake_count} mistake(s)"
        self.status_text.set(f"Showing the {solver_name} result: {verdict}.")
        self.draw()

    # ------------------------------------------------------------------- puzzle
    def set_puzzle(self, puzzle):
        if self.solver_is_running():
            return
        if puzzle is not getattr(self, "puzzle", None):
            self.clear_results()
        size_name = f"{puzzle.size}x{puzzle.size}"
        if size_name in PUZZLES:
            self.sample_box.set(size_name)
        else:
            self.sample_box.set("")
        self.random_size.set(puzzle.size)
        self.puzzle = puzzle
        self.normalized_puzzle = normalize_puzzle(puzzle.to_dict())
        self.cage_tints = self.color_cages(puzzle)
        self.grid = empty_grid(puzzle.size)
        self.selected_cell = None
        self.wrong_cells = set()
        self.grid_is_solved = False
        self.status_text.set(f"{puzzle.size}x{puzzle.size} puzzle with {len(puzzle.cages)} cages.")
        self.reset_progress()
        self.draw()

    def color_cages(self, puzzle):
        """Give each cage a soft tint so that two cages sharing an edge never have the same one."""
        size = puzzle.size
        cage_index_at = puzzle.cage_index_at
        neighbours = [set() for _ in puzzle.cages]
        for row in range(size):
            for column in range(size):
                here = cage_index_at[row][column]
                for row_step, column_step in ((1, 0), (0, 1)):
                    next_row, next_column = row + row_step, column + column_step
                    if next_row < size and next_column < size:
                        there = cage_index_at[next_row][next_column]
                        if there != here:
                            neighbours[here].add(there)
                            neighbours[there].add(here)

        tint_of_cage = {}
        for cage_index in range(len(puzzle.cages)):
            used = {tint_of_cage[other] for other in neighbours[cage_index] if other in tint_of_cage}
            free = [tint for tint in range(len(CAGE_TINTS)) if tint not in used]
            tint_of_cage[cage_index] = free[0] if free else cage_index % len(CAGE_TINTS)
        return [CAGE_TINTS[tint_of_cage[cage_index]] for cage_index in range(len(puzzle.cages))]

    def on_sample_selected(self, event):
        self.set_puzzle(Puzzle.from_dict(PUZZLES[self.sample_box.get()]))

    def new_random_puzzle(self):
        size = read_number(self.random_size, default=4, smallest=3, largest=9)
        self.set_puzzle(generate(size, seed=time.time_ns()))

    def enter_puzzle(self):
        window = tk.Toplevel(self.root)
        window.title("Enter a puzzle")
        window.configure(bg=COLORS["bg"])
        window.transient(self.root)
        frame = ttk.Frame(window, padding=14)
        frame.pack()
        ttk.Label(frame, text=TEXT_FORMAT_HELP, style="Muted.TLabel", justify="left", wraplength=420).pack(
            anchor="w", pady=(0, 8))
        text_box = tk.Text(frame, width=44, height=20, font=("Consolas", 12), undo=True, relief="flat",
                           bg=COLORS["card"], fg=COLORS["ink"], insertbackground=COLORS["ink"],
                           highlightthickness=1, highlightbackground=COLORS["line"],
                           highlightcolor=COLORS["accent"], padx=10, pady=8)
        text_box.insert("1.0", to_text(self.puzzle))
        text_box.pack()

        def use_this_puzzle():
            try:
                puzzle = from_text(text_box.get("1.0", "end"))
                puzzle.validate()
            except ValueError as error:
                messagebox.showerror("Invalid puzzle", str(error), parent=window)
                return
            self.set_puzzle(puzzle)
            window.destroy()

        ttk.Button(frame, text="Use this puzzle", style="Accent.TButton", command=use_this_puzzle).pack(
            anchor="e", pady=(10, 0))

    def load(self):
        path = filedialog.askopenfilename(filetypes=[("KenKen", "*.txt *.json"), ("All", "*.*")])
        if not path:
            return
        try:
            if path.lower().endswith(".json"):
                puzzle = Puzzle.from_dict(load_puzzle(path))
            else:
                puzzle = from_text(Path(path).read_text(encoding="utf-8"))
                puzzle.validate()
        except Exception as error:
            messagebox.showerror("Load failed", str(error))
            return
        self.set_puzzle(puzzle)

    def save(self):
        path = filedialog.asksaveasfilename(defaultextension=".txt",
                                            filetypes=[("Text", "*.txt"), ("JSON", "*.json")])
        if not path:
            return
        if path.lower().endswith(".json"):
            save_puzzle(self.puzzle.to_dict(), path)
        else:
            Path(path).write_text(to_text(self.puzzle) + "\n", encoding="utf-8")
        self.status_text.set(f"Saved to {path}")

    def clear(self):
        self.set_puzzle(self.puzzle)

    def check(self):
        mistake_count, self.wrong_cells = self.puzzle.find_mistakes(self.grid)
        self.grid_is_solved = self.puzzle.is_solved(self.grid)
        if self.grid_is_solved:
            self.status_text.set("Solved!")
        else:
            self.status_text.set(f"{mistake_count} mistake(s) found.")
        self.draw()

    # -------------------------------------------------------------------- board
    def cell_color(self, row, column):
        if self.grid_is_solved:
            return COLORS["ok_soft"]
        if (row, column) in self.wrong_cells:
            return COLORS["danger_soft"]
        if self.selected_cell == (row, column):
            return COLORS["select"]
        tint = self.cage_tints[self.puzzle.cage_index_at[row][column]]
        if self.selected_cell is not None and (self.selected_cell[0] == row or self.selected_cell[1] == column):
            return blend(tint, BOARD["peer_tint"], 0.5)
        return tint

    def draw(self):
        canvas = self.canvas
        size = self.puzzle.size
        cell_pixels = BOARD_PIXELS / size
        cage_index_at = self.puzzle.cage_index_at
        canvas.delete("all")

        for row in range(size):
            for column in range(size):
                left = MARGIN_PIXELS + column * cell_pixels
                top = MARGIN_PIXELS + row * cell_pixels
                right = left + cell_pixels
                bottom = top + cell_pixels
                canvas.create_rectangle(left, top, right, bottom, fill=self.cell_color(row, column),
                                        outline=BOARD["grid_line"])
                value = self.grid[row][column]
                if value != 0:
                    if self.grid_is_solved:
                        digit_color = BOARD["digit_ok"]
                    elif (row, column) in self.wrong_cells:
                        digit_color = BOARD["digit_wrong"]
                    else:
                        digit_color = BOARD["digit"]
                    canvas.create_text(left + cell_pixels / 2, top + cell_pixels * 0.58, text=str(value),
                                       font=font(int(cell_pixels * 0.4), "bold"), fill=digit_color)

                if column + 1 < size and cage_index_at[row][column + 1] != cage_index_at[row][column]:
                    canvas.create_line(right, top, right, bottom, width=3, fill=BOARD["cage_border"],
                                       capstyle="projecting", tags="cage_border")
                if row + 1 < size and cage_index_at[row + 1][column] != cage_index_at[row][column]:
                    canvas.create_line(left, bottom, right, bottom, width=3, fill=BOARD["cage_border"],
                                       capstyle="projecting", tags="cage_border")
        canvas.tag_raise("cage_border")

        for cage in self.puzzle.cages:
            label_row, label_column = min(cage.cells)
            left = MARGIN_PIXELS + label_column * cell_pixels
            top = MARGIN_PIXELS + label_row * cell_pixels
            canvas.create_text(left + 5, top + 3, text=cage.label(), anchor="nw",
                               font=font(max(8, int(cell_pixels * 0.17)), "bold"), fill=BOARD["cage_label"])

        board_end = MARGIN_PIXELS + BOARD_PIXELS
        canvas.create_rectangle(MARGIN_PIXELS, MARGIN_PIXELS, board_end, board_end, width=4,
                                outline=BOARD["cage_border"])
        if self.selected_cell is not None:
            row, column = self.selected_cell
            left = MARGIN_PIXELS + column * cell_pixels
            top = MARGIN_PIXELS + row * cell_pixels
            canvas.create_rectangle(left + 3, top + 3, left + cell_pixels - 3, top + cell_pixels - 3, width=3,
                                    outline=COLORS["accent"])

    def on_click(self, event):
        cell_pixels = BOARD_PIXELS / self.puzzle.size
        row = int((event.y - MARGIN_PIXELS) // cell_pixels)
        column = int((event.x - MARGIN_PIXELS) // cell_pixels)
        click_is_on_board = 0 <= row < self.puzzle.size and 0 <= column < self.puzzle.size
        if click_is_on_board and not self.solver_is_running():
            self.selected_cell = (row, column)
            self.draw()

    def on_key(self, event):
        typing_in_a_field = isinstance(event.widget, (ttk.Spinbox, tk.Spinbox, ttk.Combobox))
        if self.selected_cell is None or self.solver_is_running() or typing_in_a_field:
            return
        row, column = self.selected_cell
        size = self.puzzle.size

        if event.keysym in ARROW_KEY_STEPS:
            row_step, column_step = ARROW_KEY_STEPS[event.keysym]
            self.selected_cell = ((row + row_step) % size, (column + column_step) % size)
        elif event.char.isdigit() and 1 <= int(event.char) <= size:
            self.grid[row][column] = int(event.char)
        elif event.keysym in ("BackSpace", "Delete", "0"):
            self.grid[row][column] = 0
        else:
            return
        mistake_count, self.wrong_cells = self.puzzle.find_mistakes(self.grid)
        self.grid_is_solved = self.puzzle.is_solved(self.grid)
        if self.grid_is_solved:
            self.status_text.set("Solved!")
        elif mistake_count:
            self.status_text.set(f"{mistake_count} mistake(s) so far.")
        else:
            self.status_text.set("No mistakes so far.")
        self.draw()

    # ------------------------------------------------------------------ solving
    def open_compare(self):
        if self.solver_is_running():
            return
        solvers = {}
        for name, solve_function in SOLVERS.items():
            solvers[name] = functools.partial(solve_function, **self.solver_options(name, for_compare=True))
        CompareWindow(self.root, self.puzzle, solvers, self.setting("time_limit"), self.operator_names())

    def solver_is_running(self):
        return self.solver_thread is not None and self.solver_thread.is_alive()

    def solve(self):
        if self.solver_is_running():
            return
        solver_name = self.solver_box.get()
        solve_function = SOLVERS[solver_name]
        puzzle_dict = self.puzzle.to_dict()
        options = self.solver_options(solver_name)
        self.run_time_limit = options["time_limit"]
        self.stop_requested.clear()
        self.latest_progress = None
        self.final_outcome = None
        self.selected_cell = None
        self.wrong_cells = set()
        self.grid_is_solved = False
        self.start_time = time.perf_counter()
        self.reset_progress(solver_name)

        history_stride = [1]

        def on_step(grid, steps):
            self.latest_progress = (copy_grid(grid), steps)
            if steps % history_stride[0] == 0:
                self.history.append((steps, self.chart_value(grid)))
                if len(self.history) >= 2 * CHART_MAX_POINTS:
                    self.history = self.history[::2]
                    history_stride[0] *= 2
            if self.stop_requested.is_set():
                raise SolverStopped

        def run_solver():
            try:
                result = solve_function(puzzle_dict, on_step=on_step, **options)
                how_it_ended = "finished"
                if result.get("no_solution"):
                    how_it_ended = "no_solution"
                self.final_outcome = (result["grid"], result["steps"], how_it_ended)
            except SolverStopped:
                last_grid, last_steps = self.latest_progress or (self.grid, 0)
                self.final_outcome = (last_grid, last_steps, "stopped")
            except Exception as error:
                self.final_outcome = (self.grid, 0, f"error: {error}")

        self.solve_button.config(state="disabled")
        self.stop_button.config(state="normal")
        self.status_text.set(f"{solver_name} running\u2026")
        self.solver_thread = threading.Thread(target=run_solver, daemon=True)
        self.solver_thread.start()
        self.root.after(100, self.show_progress, solver_name)

    def show_progress(self, solver_name):
        elapsed = time.perf_counter() - self.start_time
        if self.final_outcome is None:
            if self.latest_progress:
                self.grid, steps = self.latest_progress
                mistake_count, _ = self.puzzle.find_mistakes(self.grid)
                self.status_text.set(f"{solver_name} running\u2026  {elapsed:.1f}s  step {steps}  "
                                     f"mistakes {mistake_count}")
                self.update_progress(self.grid, steps, elapsed)
                self.draw()
            else:
                self.update_progress_time(elapsed)
            self.root.after(100, self.show_progress, solver_name)
            return

        self.solver_thread.join()
        self.grid, steps, how_it_ended = self.final_outcome
        mistake_count, self.wrong_cells = self.puzzle.find_mistakes(self.grid)
        self.grid_is_solved = self.puzzle.is_solved(self.grid)
        verdict = "SOLVED" if self.grid_is_solved else f"not solved ({mistake_count} mistakes)"
        self.status_text.set(f"{solver_name}: {verdict} in {elapsed:.2f}s, {steps} steps")
        self.solve_button.config(state="normal")
        self.stop_button.config(state="disabled")
        self.add_result(solver_name, self.grid, steps, elapsed, how_it_ended)
        self.update_progress(self.grid, steps, elapsed)
        if self.grid_is_solved:
            self.progress_title.set(f"{solver_name}: solved in {elapsed:.2f} s")
        elif how_it_ended == "stopped":
            self.progress_title.set(f"{solver_name}: stopped by user")
        elif how_it_ended == "no_solution":
            self.progress_title.set(f"{solver_name}: no solution exists")
        else:
            self.progress_title.set(f"{solver_name}: not solved, {mistake_count} mistake(s) left")
        self.draw()


def read_number(variable, default, smallest, largest):
    try:
        number = int(variable.get())
    except (tk.TclError, ValueError):
        return default
    return max(smallest, min(largest, number))


def launch():
    root = tk.Tk()
    root.resizable(False, False)
    App(root)
    root.mainloop()
