import functools
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk, filedialog, messagebox

import backtracking
import genetic
import memetic
from common import (Puzzle, SolverStopped, generate, to_text, from_text, load_puzzle,
                    save_puzzle, empty_grid, copy_grid)
from compare_window import CompareWindow
from puzzles import PUZZLES

SOLVERS = {"Backtracking": backtracking.solve, "Genetic": genetic.solve, "Memetic": memetic.solve}
BOARD_PIXELS = 480
MARGIN_PIXELS = 10
COLORS = {"background": "#ffffff", "selected": "#fff3b0", "wrong": "#ffc9c9", "solved": "#d3f9d8",
          "thin_line": "#b0b0b0", "cage_border": "#222222", "digit": "#1c3d8c", "cage_label": "#333333"}
ARROW_KEY_STEPS = {"Up": (-1, 0), "Down": (1, 0), "Left": (0, -1), "Right": (0, 1)}
TEXT_FORMAT_HELP = ("Line 1: size N (3-9). Next N lines: a cage label per cell (same label = same cage).\n"
                    "Then per cage: label target op, e.g. 'A 12+', 'B 2/', 'C 3' (op: + - * / or none).")

# (key, label, type, default, smallest, largest, spin step)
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
        self.settings_window = None
        self.create_settings()

        self.build_controls()
        body = ttk.Frame(root)
        body.pack(fill="x")
        canvas_pixels = BOARD_PIXELS + 2 * MARGIN_PIXELS
        self.canvas = tk.Canvas(body, width=canvas_pixels, height=canvas_pixels,
                                bg=COLORS["background"], highlightthickness=0)
        self.canvas.pack(side="left", anchor="n", padx=8, pady=4)
        side_panel = ttk.Frame(body)
        side_panel.pack(side="left", fill="both", expand=True, padx=(0, 8), pady=4)
        self.build_results(side_panel)
        self.canvas.bind("<Button-1>", self.on_click)
        root.bind("<Key>", self.on_key)
        self.status_text = tk.StringVar(value="Pick a puzzle, then press Solve or play by hand.")
        ttk.Label(root, textvariable=self.status_text, anchor="w").pack(fill="x", padx=8, pady=(0, 8))
        self.set_puzzle(Puzzle.from_dict(PUZZLES["4x4"]))

    def build_controls(self):
        puzzle_row = ttk.Frame(self.root, padding=(6, 6, 6, 0))
        solver_row = ttk.Frame(self.root, padding=6)

        ttk.Label(puzzle_row, text="Puzzle:")
        self.sample_box = ttk.Combobox(puzzle_row, values=list(PUZZLES), width=6, state="readonly")
        self.sample_box.set("4x4")
        self.sample_box.bind("<<ComboboxSelected>>", self.on_sample_selected)
        ttk.Label(puzzle_row, text="  Random N:")
        self.random_size = tk.IntVar(value=4)
        ttk.Spinbox(puzzle_row, from_=3, to=9, textvariable=self.random_size, width=3)
        buttons = [("New", self.new_random_puzzle), ("Enter…", self.enter_puzzle), ("Load…", self.load),
                   ("Save…", self.save), ("Check", self.check), ("Clear", self.clear)]
        for button_text, button_action in buttons:
            ttk.Button(puzzle_row, text=button_text, command=button_action)

        ttk.Label(solver_row, text="Solver:")
        self.solver_box = ttk.Combobox(solver_row, values=list(SOLVERS), width=12, state="readonly")
        self.solver_box.set("Backtracking")
        self.solve_button = ttk.Button(solver_row, text="Solve", command=self.solve)
        self.stop_button = ttk.Button(solver_row, text="Stop", command=self.stop_requested.set,
                                      state="disabled")
        ttk.Button(solver_row, text="Compare / Benchmark…", command=self.open_compare)
        ttk.Button(solver_row, text="Settings…", command=self.open_settings)

        for row_frame in (puzzle_row, solver_row):
            row_frame.pack(fill="x")
            for widget in row_frame.winfo_children():
                widget.pack(side="left", padx=2)

    def create_settings(self):
        self.settings = {}
        for key, label, kind, default, smallest, largest, step in SETTINGS:
            variable = tk.DoubleVar(value=default) if kind is float else tk.IntVar(value=default)
            self.settings[key] = (variable, kind, default, smallest, largest)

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

        def reset_defaults():
            for variable, kind, default, smallest, largest in self.settings.values():
                variable.set(default)

        buttons = ttk.Frame(frame)
        buttons.grid(row=len(SETTINGS), column=0, columnspan=2, pady=(10, 0))
        ttk.Button(buttons, text="Reset defaults", command=reset_defaults).pack(side="left", padx=4)
        ttk.Button(buttons, text="Close", command=window.destroy).pack(side="left", padx=4)

    def build_results(self, parent):
        ttk.Label(parent, text="Results", font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(10, 0))
        ttk.Label(parent, text="Click a row to show that algorithm's grid", foreground="#777777").pack(anchor="w")
        table_frame = ttk.Frame(parent)
        table_frame.pack(fill="both", expand=True, pady=(2, 0))
        self.results_table = ttk.Treeview(table_frame, columns=[key for key, _, _ in RESULT_COLUMNS],
                                          show="headings", height=6, selectmode="browse")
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
        if solver_name == "Memetic":
            options["ls_steps"] = self.setting("ls_steps")
        return options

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
        self.grid = empty_grid(puzzle.size)
        self.selected_cell = None
        self.wrong_cells = set()
        self.grid_is_solved = False
        self.status_text.set(f"{puzzle.size}x{puzzle.size} puzzle with {len(puzzle.cages)} cages.")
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
        self.wrong_cells = set()
        self.grid_is_solved = False
        self.draw()

    def open_compare(self):
        if self.solver_is_running():
            return
        solvers = {}
        for name, solve_function in SOLVERS.items():
            solvers[name] = functools.partial(solve_function, **self.solver_options(name, for_compare=True))
        CompareWindow(self.root, self.puzzle, solvers, self.setting("time_limit"))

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

        def on_step(grid, steps):
            self.latest_progress = (copy_grid(grid), steps)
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
                self.draw()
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
