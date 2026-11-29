import csv
import threading
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from benchmark import constraint_accuracy
from common import Puzzle, SolverStopped
from puzzles import PUZZLES

CURRENT_PUZZLE = "Current"
ALL_SIZES = "All sizes"
BAR_COLORS = {"Backtracking": "#4c6ef5", "Genetic": "#f59f00", "Memetic": "#37b24d"}
CHART_WIDTH = 420
CHART_HEIGHT = 220
COLUMNS = [("puzzle", "Puzzle", 70), ("algorithm", "Algorithm", 100), ("solved", "Solved", 65),
           ("success", "Success", 70), ("avg_time", "Avg time (s)", 90), ("min_time", "Min time (s)", 90),
           ("steps", "Avg steps", 80), ("accuracy", "Accuracy", 75), ("best_accuracy", "Best acc", 70),
           ("mistakes", "Mistakes", 70)]


class CompareWindow:
    def __init__(self, root, puzzle, solvers, time_limit):
        self.current_puzzle = puzzle
        self.solvers = solvers
        self.stop_requested = threading.Event()
        self.worker = None
        self.results = {}
        self.current_text = ""
        self.puzzle_names = []

        self.window = tk.Toplevel(root)
        self.window.title("Compare algorithms / Benchmark")
        self.window.resizable(False, False)
        self.window.protocol("WM_DELETE_WINDOW", self.close)

        controls = ttk.Frame(self.window, padding=(6, 6, 6, 0))
        controls.pack(fill="x")
        ttk.Label(controls, text="Puzzle:").pack(side="left", padx=2)
        self.puzzle_box = ttk.Combobox(controls, values=[CURRENT_PUZZLE] + list(PUZZLES) + [ALL_SIZES],
                                       width=9, state="readonly")
        self.puzzle_box.set(CURRENT_PUZZLE)
        self.puzzle_box.bind("<<ComboboxSelected>>", self.on_puzzle_selected)
        self.puzzle_box.pack(side="left", padx=2)
        ttk.Label(controls, text="  Runs per algorithm:").pack(side="left", padx=2)
        self.runs = tk.IntVar(value=3)
        ttk.Spinbox(controls, from_=1, to=20, textvariable=self.runs, width=4).pack(side="left", padx=2)
        ttk.Label(controls, text="  Time limit (s):").pack(side="left", padx=2)
        self.time_limit = tk.IntVar(value=time_limit)
        ttk.Spinbox(controls, from_=1, to=600, textvariable=self.time_limit, width=5).pack(side="left", padx=2)

        actions = ttk.Frame(self.window, padding=6)
        actions.pack(fill="x")
        ttk.Label(actions, text="Algorithms:").pack(side="left", padx=2)
        self.algorithm_chosen = {}
        for name in solvers:
            self.algorithm_chosen[name] = tk.BooleanVar(value=True)
            ttk.Checkbutton(actions, text=name, variable=self.algorithm_chosen[name]).pack(side="left", padx=2)
        self.start_button = ttk.Button(actions, text="Start", command=self.start)
        self.start_button.pack(side="left", padx=(12, 2))
        self.stop_button = ttk.Button(actions, text="Stop", command=self.stop_requested.set, state="disabled")
        self.stop_button.pack(side="left", padx=2)
        self.save_button = ttk.Button(actions, text="Save CSV…", command=self.save_csv, state="disabled")
        self.save_button.pack(side="left", padx=2)

        table_frame = ttk.Frame(self.window)
        table_frame.pack(padx=8, pady=4)
        self.table = ttk.Treeview(table_frame, columns=[key for key, _, _ in COLUMNS], show="headings", height=8)
        for key, heading, width in COLUMNS:
            self.table.heading(key, text=heading)
            self.table.column(key, width=width, anchor="center")
        scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=scrollbar.set)
        self.table.pack(side="left")
        scrollbar.pack(side="left", fill="y")

        charts = ttk.Frame(self.window)
        charts.pack(padx=8, pady=4)
        self.time_chart = tk.Canvas(charts, width=CHART_WIDTH, height=CHART_HEIGHT, bg="white",
                                    highlightthickness=1, highlightbackground="#cccccc")
        self.time_chart.pack(side="left", padx=4)
        self.accuracy_chart = tk.Canvas(charts, width=CHART_WIDTH, height=CHART_HEIGHT, bg="white",
                                        highlightthickness=1, highlightbackground="#cccccc")
        self.accuracy_chart.pack(side="left", padx=4)

        self.status_text = tk.StringVar()
        ttk.Label(self.window, textvariable=self.status_text, anchor="w").pack(fill="x", padx=8, pady=(0, 8))
        self.on_puzzle_selected(None)

    def chosen_puzzles(self):
        choice = self.puzzle_box.get()
        if choice == CURRENT_PUZZLE:
            size = self.current_puzzle.size
            return {f"{size}x{size}": self.current_puzzle}
        if choice == ALL_SIZES:
            puzzles = {}
            for name in PUZZLES:
                puzzles[name] = Puzzle.from_dict(PUZZLES[name])
            return puzzles
        return {choice: Puzzle.from_dict(PUZZLES[choice])}

    def chosen_algorithms(self):
        names = []
        for name in self.solvers:
            if self.algorithm_chosen[name].get():
                names.append(name)
        return names

    def on_puzzle_selected(self, event):
        if self.worker is not None and self.worker.is_alive():
            return
        self.puzzle_names = list(self.chosen_puzzles())
        self.results = {}
        self.fill_table()
        self.draw_charts()
        self.save_button.config(state="disabled")
        self.status_text.set(f"Selected: {', '.join(self.puzzle_names)}. Press Start.")

    def fill_table(self):
        self.table.delete(*self.table.get_children())
        for puzzle_name in self.puzzle_names:
            for algorithm in self.chosen_algorithms():
                row_values = [puzzle_name, algorithm, "-", "-", "-", "-", "-", "-", "-", "-"]
                result = self.results.get((puzzle_name, algorithm))
                if result:
                    row_values = [puzzle_name, algorithm, f"{result['solved']}/{result['runs']}",
                                  f"{result['success_rate']:.0%}", f"{result['avg_time']:.3f}",
                                  f"{result['min_time']:.3f}", f"{result['avg_steps']:.0f}",
                                  f"{result['avg_accuracy']:.1%}", f"{result['best_accuracy']:.1%}",
                                  f"{result['avg_mistakes']:.1f}"]
                self.table.insert("", "end", values=row_values)

    def start(self):
        if self.worker is not None and self.worker.is_alive():
            return
        algorithms = self.chosen_algorithms()
        if not algorithms:
            messagebox.showwarning("No algorithm", "Tick at least one algorithm.", parent=self.window)
            return
        puzzles = self.chosen_puzzles()
        self.puzzle_names = list(puzzles)
        runs = read_number(self.runs, 3, 1, 20)
        time_limit = read_number(self.time_limit, 30, 1, 600)
        self.results = {}
        self.stop_requested.clear()
        self.fill_table()
        self.draw_charts()
        self.puzzle_box.config(state="disabled")
        self.start_button.config(state="disabled")
        self.save_button.config(state="disabled")
        self.stop_button.config(state="normal")
        self.worker = threading.Thread(target=self.run_all, args=(puzzles, algorithms, runs, time_limit),
                                       daemon=True)
        self.worker.start()
        self.window.after(200, self.refresh)

    def run_all(self, puzzles, algorithms, runs, time_limit):
        def on_step(grid, steps):
            if self.stop_requested.is_set():
                raise SolverStopped

        for puzzle_name, puzzle in puzzles.items():
            puzzle_dict = puzzle.to_dict()
            for algorithm in algorithms:
                if self.stop_requested.is_set():
                    break
                result = self.run_one(puzzle, puzzle_dict, puzzle_name, algorithm, runs, time_limit, on_step)
                if result:
                    self.results[(puzzle_name, algorithm)] = result

        if self.stop_requested.is_set():
            self.current_text = "Stopped. Results show only the runs that finished."
        else:
            self.current_text = "Done. Lower time is better; higher accuracy is better."

    def run_one(self, puzzle, puzzle_dict, puzzle_name, algorithm, runs, time_limit, on_step):
        times = []
        steps = []
        accuracies = []
        mistakes = []
        solved_count = 0
        for run_number in range(1, runs + 1):
            if self.stop_requested.is_set():
                break
            self.current_text = f"Running {algorithm} on {puzzle_name}, run {run_number}/{runs}…"
            start_time = time.perf_counter()
            try:
                result = self.solvers[algorithm](puzzle_dict, on_step=on_step, time_limit=time_limit)
            except SolverStopped:
                break
            times.append(time.perf_counter() - start_time)
            steps.append(result["steps"])
            accuracies.append(constraint_accuracy(result["grid"], puzzle_dict))
            mistake_count, _ = puzzle.find_mistakes(result["grid"])
            mistakes.append(mistake_count)
            if puzzle.is_solved(result["grid"]):
                solved_count += 1
        if not times:
            return None
        return {
            "puzzle": puzzle_name,
            "algorithm": algorithm,
            "runs": len(times),
            "solved": solved_count,
            "success_rate": solved_count / len(times),
            "avg_time": sum(times) / len(times),
            "min_time": min(times),
            "avg_steps": sum(steps) / len(steps),
            "avg_accuracy": sum(accuracies) / len(accuracies),
            "best_accuracy": max(accuracies),
            "avg_mistakes": sum(mistakes) / len(mistakes),
        }

    def refresh(self):
        if not self.window.winfo_exists():
            return
        still_running = self.worker is not None and self.worker.is_alive()
        self.fill_table()
        self.draw_charts()
        self.status_text.set(self.current_text)
        if still_running:
            self.window.after(300, self.refresh)
        else:
            self.start_button.config(state="normal")
            self.stop_button.config(state="disabled")
            self.puzzle_box.config(state="readonly")
            if self.results:
                self.save_button.config(state="normal")

    def draw_charts(self):
        algorithms = self.chosen_algorithms()
        times = {}
        accuracies = {}
        for key, result in list(self.results.items()):
            times[key] = result["avg_time"]
            accuracies[key] = result["avg_accuracy"] * 100
        draw_grouped_chart(self.time_chart, "Average time (s)", times, self.puzzle_names, algorithms, "{:.2f}")
        draw_grouped_chart(self.accuracy_chart, "Accuracy (%)", accuracies, self.puzzle_names, algorithms,
                           "{:.0f}%", 100)

    def save_csv(self):
        path = filedialog.asksaveasfilename(parent=self.window, defaultextension=".csv",
                                            filetypes=[("CSV", "*.csv")])
        if not path:
            return
        rows = list(self.results.values())
        with open(path, "w", newline="", encoding="utf-8") as csv_file:
            writer = csv.DictWriter(csv_file, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        self.status_text.set(f"Saved {len(rows)} rows to {path}")

    def close(self):
        self.stop_requested.set()
        self.window.destroy()


def draw_grouped_chart(canvas, title, values, group_names, bar_names, number_format, largest_value=None):
    canvas.delete("all")
    canvas.create_text(10, 12, text=title, anchor="w", font=("Segoe UI", 10, "bold"))
    legend_x = CHART_WIDTH - 10
    for name in reversed(bar_names):
        canvas.create_text(legend_x, 12, text=name, anchor="e", font=("Segoe UI", 8))
        legend_x -= len(name) * 6 + 4
        canvas.create_rectangle(legend_x - 9, 7, legend_x - 1, 17, fill=BAR_COLORS.get(name, "#868e96"),
                                outline="")
        legend_x -= 16
    bottom = CHART_HEIGHT - 24
    top = 40
    canvas.create_line(8, bottom, CHART_WIDTH - 8, bottom, fill="#888888")
    if not group_names or not bar_names:
        return
    if largest_value is None:
        largest_value = max(list(values.values()) + [0.001])
    group_width = (CHART_WIDTH - 16) / len(group_names)
    bar_width = group_width * 0.8 / len(bar_names)
    show_numbers = bar_width >= 28
    for group_index, group_name in enumerate(group_names):
        group_left = 8 + group_index * group_width + group_width * 0.1
        canvas.create_text(group_left + group_width * 0.4, bottom + 11, text=group_name, font=("Segoe UI", 9))
        for bar_index, bar_name in enumerate(bar_names):
            value = values.get((group_name, bar_name))
            if value is None:
                continue
            left = group_left + bar_index * bar_width
            bar_height = (bottom - top) * min(value / largest_value, 1)
            canvas.create_rectangle(left + 1, bottom - bar_height, left + bar_width - 1, bottom,
                                    fill=BAR_COLORS.get(bar_name, "#868e96"), outline="")
            if show_numbers:
                canvas.create_text(left + bar_width / 2, bottom - bar_height - 8,
                                   text=number_format.format(value), font=("Segoe UI", 8))


def read_number(variable, default, smallest, largest):
    try:
        number = int(variable.get())
    except (tk.TclError, ValueError):
        return default
    return max(smallest, min(largest, number))
