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
from core.puzzles import PUZZLES

SOLVERS = {"Backtracking": backtracking.solve, "Genetic": genetic.solve, "Memetic": memetic.solve}
BOARD_PIXELS = 480
MARGIN_PIXELS = 10
COLORS = {"background": "#ffffff", "selected": "#fff3b0", "wrong": "#ffc9c9", "solved": "#d3f9d8",
          "peer": "#fff9db", "thin_line": "#b0b0b0", "cage_border": "#222222", "digit": "#1c3d8c",
          "cage_label": "#333333", "focus": "#1c7ed6", "chart_line": "#1c7ed6", "chart_axis": "#999999",
          "metric_box": "#f1f3f5", "muted": "#777777"}
CHART_HEIGHT = 150
CHART_MAX_POINTS = 600
BOARD_HINT = "Click a cell, type 1 to N, move with the arrow keys, Delete clears. Wrong digits turn red."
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
RESULT_COLUMNS = [("algorithm", "Algorithm", 95), ("correct", "Correct?", 65), ("violations", "Violations", 70),
                  ("time", "Time (s)", 65), ("work", "Work", 120), ("note", "Note", 190)]


class App:
    def __init__(self, root):
        self.root = root
        root.title("KenKen Solver")
        self.solver_thread = None
        self.stop_requested = threading.Event()
        self.latest_progress = None
        self.final_outcome = None
        self.selected_cell = None
        self.wrong_cells = set()
        self.grid_is_solved = False

        self.result_grids = {}
        self.history = []
        self.chart_mode = "Evolution"
        self.settings_window = None
        self.create_settings()

        self.build_controls()
        body = ttk.Frame(root)
        body.pack(fill="x")
        board_panel = ttk.Frame(body)
        board_panel.pack(side="left", anchor="n", padx=8, pady=4)
        canvas_pixels = BOARD_PIXELS + 2 * MARGIN_PIXELS
        self.canvas = tk.Canvas(board_panel, width=canvas_pixels, height=canvas_pixels,
                                bg=COLORS["background"], highlightthickness=0)
        self.canvas.pack()
        ttk.Label(board_panel, text=BOARD_HINT, foreground=COLORS["muted"]).pack(anchor="w", padx=MARGIN_PIXELS)
        side_panel = ttk.Frame(body)
        side_panel.pack(side="left", fill="both", expand=True, padx=(0, 8), pady=4)
        self.build_progress(side_panel)
        self.build_results(side_panel)
        self.canvas.bind("<Button-1>", self.on_click)
        root.bind("<Key>", self.on_key)
        self.status_text = tk.StringVar(value="Pick a puzzle, then press Solve or play by hand.")
        ttk.Label(root, textvariable=self.status_text, anchor="w").pack(fill="x", padx=8, pady=(0, 8))
        self.set_puzzle(Puzzle.from_dict(PUZZLES["4x4"]))

    def build_controls(self):
        toolbar = ttk.Frame(self.root, padding=(8, 6, 8, 2))
        toolbar.pack(fill="x")
        puzzle_group = ttk.LabelFrame(toolbar, text="Puzzle", padding=(6, 2, 6, 6))
        hand_group = ttk.LabelFrame(toolbar, text="Play by hand", padding=(6, 2, 6, 6))
        solve_group = ttk.LabelFrame(toolbar, text="Solve", padding=(6, 2, 6, 6))
        for group in (puzzle_group, hand_group, solve_group):
            group.pack(side="left", fill="y", padx=(0, 8))

        self.sample_box = ttk.Combobox(puzzle_group, values=list(PUZZLES), width=6, state="readonly")
        self.sample_box.set("4x4")
        self.sample_box.bind("<<ComboboxSelected>>", self.on_sample_selected)
        ttk.Label(puzzle_group, text=" Random N:")
        self.random_size = tk.IntVar(value=4)
        ttk.Spinbox(puzzle_group, from_=3, to=9, textvariable=self.random_size, width=3)
        puzzle_buttons = [("New", self.new_random_puzzle), ("Enter…", self.enter_puzzle),
                          ("Load…", self.load), ("Save…", self.save)]
        for button_text, button_action in puzzle_buttons:
            ttk.Button(puzzle_group, text=button_text, command=button_action, width=7)

        for button_text, button_action in [("Check", self.check), ("Clear", self.clear)]:
            ttk.Button(hand_group, text=button_text, command=button_action, width=7)

        ttk.Style(self.root).configure("Solve.TButton", font=("Segoe UI", 9, "bold"))
        self.solver_box = ttk.Combobox(solve_group, values=list(SOLVERS), width=12, state="readonly")
        self.solver_box.set("Backtracking")
        self.solve_button = ttk.Button(solve_group, text="Solve", style="Solve.TButton", width=7,
                                       command=self.solve)
        self.stop_button = ttk.Button(solve_group, text="Stop", command=self.stop_requested.set,
                                      state="disabled", width=7)
        ttk.Button(solve_group, text="Compare / Benchmark…", command=self.open_compare)
        ttk.Button(solve_group, text="Settings…", command=self.open_settings)

        for group in (puzzle_group, hand_group, solve_group):
            for widget in group.winfo_children():
                widget.pack(side="left", padx=2)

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
        window.resizable(False, False)
        window.transient(self.root)
        self.settings_window = window

        frame = ttk.Frame(window, padding=10)
        frame.pack()
        for row, (key, label, kind, default, smallest, largest, step) in enumerate(SETTINGS):
            ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", pady=1)
            spinbox = ttk.Spinbox(frame, from_=smallest, to=largest, increment=step,
                                  textvariable=self.settings[key][0], width=9)
            if kind is float:
                spinbox.configure(format="%.2f")
            spinbox.grid(row=row, column=1, sticky="e", padx=(16, 0), pady=1)

        first_operator_row = len(SETTINGS)
        ttk.Label(frame, text="GA / MA operators", font=("Segoe UI", 9, "bold")).grid(
            row=first_operator_row, column=0, columnspan=2, sticky="w", pady=(8, 1))
        for offset, (key, label, options) in enumerate(OPERATOR_SETTINGS, start=1):
            ttk.Label(frame, text=label).grid(row=first_operator_row + offset, column=0, sticky="w", pady=1)
            ttk.Combobox(frame, values=list(options), textvariable=self.operator_choices[key],
                         state="readonly", width=20).grid(row=first_operator_row + offset, column=1,
                                                          sticky="e", padx=(16, 0), pady=1)

        def reset_defaults():
            for variable, kind, default, smallest, largest in self.settings.values():
                variable.set(default)
            for key, label, options in OPERATOR_SETTINGS:
                self.operator_choices[key].set(next(iter(options)))

        buttons = ttk.Frame(frame)
        buttons.grid(row=first_operator_row + len(OPERATOR_SETTINGS) + 1, column=0, columnspan=2, pady=(10, 0))
        ttk.Button(buttons, text="Reset defaults", command=reset_defaults).pack(side="left", padx=4)
        ttk.Button(buttons, text="Close", command=window.destroy).pack(side="left", padx=4)

    def build_progress(self, parent):
        box = ttk.LabelFrame(parent, text="Live progress", padding=(8, 2, 8, 8))
        box.pack(fill="x")
        heading = ttk.Frame(box)
        heading.pack(fill="x")
        self.progress_title = tk.StringVar()
        self.progress_operators = tk.StringVar()
        ttk.Label(heading, textvariable=self.progress_title, font=("Segoe UI", 9, "bold")).pack(side="left")
        ttk.Label(heading, textvariable=self.progress_operators, foreground=COLORS["muted"]).pack(side="right")
        self.progress_bar = ttk.Progressbar(box, mode="determinate", maximum=1.0)
        self.progress_bar.pack(fill="x", pady=(4, 2))
        self.progress_time = tk.StringVar()
        ttk.Label(box, textvariable=self.progress_time, foreground=COLORS["muted"]).pack(anchor="w")

        metrics = ttk.Frame(box)
        metrics.pack(fill="x", pady=(6, 0))
        self.metric_names = []
        self.metric_values = []
        for column in range(3):
            metrics.columnconfigure(column, weight=1, uniform="metric")
            metric_box = tk.Frame(metrics, bg=COLORS["metric_box"], padx=8, pady=3)
            metric_box.grid(row=0, column=column, sticky="ew", padx=(0 if column == 0 else 6, 0))
            name = tk.StringVar()
            value = tk.StringVar()
            tk.Label(metric_box, textvariable=name, bg=COLORS["metric_box"], fg=COLORS["muted"],
                     font=("Segoe UI", 8)).pack(anchor="w")
            tk.Label(metric_box, textvariable=value, bg=COLORS["metric_box"],
                     font=("Segoe UI", 14, "bold")).pack(anchor="w")
            self.metric_names.append(name)
            self.metric_values.append(value)

        self.chart_box = ttk.LabelFrame(parent, padding=(6, 2, 6, 6))
        self.chart_box.pack(fill="x", pady=(6, 0))
        self.chart = tk.Canvas(self.chart_box, height=CHART_HEIGHT, bg=COLORS["background"],
                               highlightthickness=0)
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
            self.progress_title.set(f"{solver_name} running…")
            if solver_name == "Backtracking":
                self.progress_operators.set("MRV + cage pruning")
            else:
                self.progress_operators.set(" · ".join(self.operator_names().values()))
            self.progress_time.set("Starting…")
        self.progress_bar["value"] = 0
        for name, value in zip(LIVE_LABELS[self.chart_mode], self.metric_names):
            value.set(name)
        for value in self.metric_values:
            value.set("-")
        if self.chart_mode == "Backtracking":
            self.chart_box.configure(text="Filled cells per placement")
        else:
            self.chart_box.configure(text="Best fitness per generation (0 = solved)")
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
        left, right, top, bottom = 44, width - 14, 20, height - 26
        chart.create_line(left, top, left, bottom, fill=COLORS["chart_axis"])
        chart.create_line(left, bottom, right, bottom, fill=COLORS["chart_axis"])
        if self.chart_mode == "Backtracking":
            x_label = "placements"
        else:
            x_label = "generation"
        chart.create_text((left + right) / 2, bottom + 6, text=x_label, anchor="n", fill=COLORS["muted"],
                          font=("Segoe UI", 8))
        if not history:
            chart.create_text((left + right) / 2, (top + bottom) / 2, text="The curve appears while a solver runs.",
                              fill=COLORS["muted"], font=("Segoe UI", 9))
            return

        last_step = max(history[-1][0], 1)
        if self.chart_mode == "Backtracking":
            top_value = self.puzzle.size ** 2
            top_text = str(top_value)
        else:
            top_value = max(max(value for step, value in history), 1)
            top_text = f"{top_value:.1f}"
        chart.create_text(left - 4, top, text=top_text, anchor="e", fill=COLORS["muted"],
                          font=("Segoe UI", 8))
        chart.create_text(left - 4, bottom, text="0", anchor="e", fill=COLORS["muted"], font=("Segoe UI", 8))
        chart.create_text(right, bottom + 6, text=f"{last_step:,}", anchor="ne", fill=COLORS["muted"],
                          font=("Segoe UI", 8))

        points = []
        for step, value in history:
            points.append(left + (right - left) * step / last_step)
            points.append(bottom - (bottom - top) * min(value, top_value) / top_value)
        if len(points) >= 4:
            chart.create_line(*points, fill=COLORS["chart_line"], width=2)
        last_x, last_y = points[-2], points[-1]
        chart.create_oval(last_x - 3, last_y - 3, last_x + 3, last_y + 3, fill=COLORS["chart_line"],
                          outline=COLORS["chart_line"])
        last_value = history[-1][1]
        chart.create_text(last_x - 6, last_y - 6, text=f"{last_value:g}" if self.chart_mode == "Backtracking"
                          else f"{last_value:.1f}", anchor="se", fill=COLORS["chart_line"],
                          font=("Segoe UI", 9, "bold"))

    def update_progress_time(self, elapsed):
        self.progress_bar["value"] = min(1.0, elapsed / max(self.run_time_limit, 1e-9))
        self.progress_time.set(f"Time used: {elapsed:.1f} s of {self.run_time_limit} s")

    def build_results(self, parent):
        ttk.Label(parent, text="Results", font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(6, 0))
        ttk.Label(parent, text="Click a row to show that algorithm's grid", foreground=COLORS["muted"]).pack(
            anchor="w")
        table_frame = ttk.Frame(parent)
        table_frame.pack(fill="both", expand=True, pady=(2, 0))
        self.results_table = ttk.Treeview(table_frame, columns=[key for key, _, _ in RESULT_COLUMNS],
                                          show="headings", height=5, selectmode="browse")
        for key, heading, width in RESULT_COLUMNS:
            self.results_table.heading(key, text=heading)
            self.results_table.column(key, width=width, anchor="w" if key == "note" else "center")
        scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=self.results_table.yview)
        self.results_table.configure(yscrollcommand=scrollbar.set)
        self.results_table.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="left", fill="y")
        self.results_table.bind("<<TreeviewSelect>>", self.on_result_selected)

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
        item = self.results_table.insert("", "end", values=row_values)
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
        self.grid = empty_grid(puzzle.size)
        self.selected_cell = None
        self.wrong_cells = set()
        self.grid_is_solved = False
        self.status_text.set(f"{puzzle.size}x{puzzle.size} puzzle with {len(puzzle.cages)} cages.")
        self.reset_progress()
        self.draw()

    def on_sample_selected(self, event):
        self.set_puzzle(Puzzle.from_dict(PUZZLES[self.sample_box.get()]))

    def new_random_puzzle(self):
        size = read_number(self.random_size, default=4, smallest=3, largest=9)
        self.set_puzzle(generate(size, seed=time.time_ns()))

    def enter_puzzle(self):
        window = tk.Toplevel(self.root)
        window.title("Enter a puzzle")
        ttk.Label(window, text=TEXT_FORMAT_HELP, justify="left", wraplength=420).pack(
            anchor="w", padx=8, pady=(8, 0))
        text_box = tk.Text(window, width=44, height=22, font=("Consolas", 12), undo=True)
        text_box.insert("1.0", to_text(self.puzzle))
        text_box.pack(padx=8, pady=6)

        def use_this_puzzle():
            try:
                puzzle = from_text(text_box.get("1.0", "end"))
                puzzle.validate()
            except ValueError as error:
                messagebox.showerror("Invalid puzzle", str(error), parent=window)
                return
            self.set_puzzle(puzzle)
            window.destroy()

        ttk.Button(window, text="Use this puzzle", command=use_this_puzzle).pack(pady=(0, 8))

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

    def cell_color(self, row, column):
        if self.grid_is_solved:
            return COLORS["solved"]
        if (row, column) in self.wrong_cells:
            return COLORS["wrong"]
        if self.selected_cell == (row, column):
            return COLORS["selected"]
        if self.selected_cell is not None and (self.selected_cell[0] == row or self.selected_cell[1] == column):
            return COLORS["peer"]
        return COLORS["background"]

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
                                        outline=COLORS["thin_line"])
                value = self.grid[row][column]
                if value != 0:
                    canvas.create_text(left + cell_pixels / 2, top + cell_pixels * 0.58, text=str(value),
                                       font=("Segoe UI", int(cell_pixels * 0.4), "bold"), fill=COLORS["digit"])

                if column + 1 < size and cage_index_at[row][column + 1] != cage_index_at[row][column]:
                    canvas.create_line(right, top, right, bottom, width=3, fill=COLORS["cage_border"],
                                       tags="cage_border")
                if row + 1 < size and cage_index_at[row + 1][column] != cage_index_at[row][column]:
                    canvas.create_line(left, bottom, right, bottom, width=3, fill=COLORS["cage_border"],
                                       tags="cage_border")
        canvas.tag_raise("cage_border")

        for cage in self.puzzle.cages:
            label_row, label_column = min(cage.cells)
            left = MARGIN_PIXELS + label_column * cell_pixels
            top = MARGIN_PIXELS + label_row * cell_pixels
            canvas.create_text(left + 4, top + 3, text=cage.label(), anchor="nw",
                               font=("Segoe UI", max(8, int(cell_pixels * 0.17))), fill=COLORS["cage_label"])

        board_end = MARGIN_PIXELS + BOARD_PIXELS
        canvas.create_rectangle(MARGIN_PIXELS, MARGIN_PIXELS, board_end, board_end, width=4,
                                outline=COLORS["cage_border"])
        if self.selected_cell is not None:
            row, column = self.selected_cell
            left = MARGIN_PIXELS + column * cell_pixels
            top = MARGIN_PIXELS + row * cell_pixels
            canvas.create_rectangle(left + 3, top + 3, left + cell_pixels - 3, top + cell_pixels - 3, width=3,
                                    outline=COLORS["focus"])

    def on_click(self, event):
        cell_pixels = BOARD_PIXELS / self.puzzle.size
        row = int((event.y - MARGIN_PIXELS) // cell_pixels)
        column = int((event.x - MARGIN_PIXELS) // cell_pixels)
        click_is_on_board = 0 <= row < self.puzzle.size and 0 <= column < self.puzzle.size
        if click_is_on_board and not self.solver_is_running():
            self.selected_cell = (row, column)
            self.draw()

    def on_key(self, event):
        typing_in_spinbox = isinstance(event.widget, (ttk.Spinbox, tk.Spinbox))
        if self.selected_cell is None or self.solver_is_running() or typing_in_spinbox:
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
        self.status_text.set(f"{solver_name} running…")
        self.solver_thread = threading.Thread(target=run_solver, daemon=True)
        self.solver_thread.start()
        self.root.after(100, self.show_progress, solver_name)

    def show_progress(self, solver_name):
        elapsed = time.perf_counter() - self.start_time
        if self.final_outcome is None:
            if self.latest_progress:
                self.grid, steps = self.latest_progress
                mistake_count, _ = self.puzzle.find_mistakes(self.grid)
                self.status_text.set(f"{solver_name} running…  {elapsed:.1f}s  step {steps}  "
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
