import bisect
import csv
import math
import threading
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from benchmark import constraint_accuracy
from core.common import Puzzle, SolverStopped, fitness, normalize_puzzle
from core.puzzles import PUZZLES
from gui.theme import COLORS, font, make_card, make_divider

CURRENT_PUZZLE = "Current"
ALL_SIZES = "All sizes"
BAR_COLORS = {"Backtracking": "#3F5EDB", "Genetic": "#F0A030", "Memetic": "#0E9F8E"}
CURVE_COLORS = {"Genetic": ("#F6D29B", "#C97A0B"), "Memetic": ("#9ADBD1", "#0A7C6F")}
ROW_COLORS = {"all": "#E6F6EE", "some": "#FFF6DD", "none": "#FDEBEB"}
MUTED = COLORS["muted"]
LIMIT_COLOR = COLORS["danger"]
GRID_LINE = "#E6E9F2"
BAR_CHART_WIDTH = 300
BAR_CHART_HEIGHT = 170
CURVE_WIDTH = 3 * BAR_CHART_WIDTH + 16
CURVE_HEIGHT = 230
AVERAGE_POINTS = 200
COLUMNS = [("puzzle", "Puzzle", 75), ("algorithm", "Algorithm", 110), ("solved", "Solved", 75),
           ("success", "Success", 80), ("avg_time", "Avg time (s)", 100), ("min_time", "Min time (s)", 100),
           ("steps", "Avg steps", 95), ("accuracy", "Accuracy", 90), ("best_accuracy", "Best acc", 85),
           ("mistakes", "Mistakes", 90)]


class CompareWindow:
    def __init__(self, root, puzzle, solvers, time_limit, operators=None):
        self.current_puzzle = puzzle
        self.solvers = solvers
        self.operators = dict(operators or {})
        self.stop_requested = threading.Event()
        self.worker = None
        self.results = {}
        self.curves = {}
        self.current_text = ""
        self.puzzle_names = []
        self.running_puzzle = None
        self.running_label = ""
        self.total_runs = 0
        self.done_runs = 0
        self.start_clock = 0.0
        self.finish_clock = 0.0
        self.run_time_limit = time_limit

        self.window = tk.Toplevel(root)
        self.window.title("Compare algorithms / Benchmark")
        self.window.configure(bg=COLORS["bg"])
        self.window.resizable(False, False)
        self.window.protocol("WM_DELETE_WINDOW", self.close)

        self.build_toolbar(time_limit)
        self.build_progress()
        self.build_table()
        self.build_charts()

        self.status_text = tk.StringVar()
        bar = tk.Frame(self.window, bg=COLORS["card"], highlightbackground=COLORS["line"], highlightthickness=1)
        bar.pack(fill="x", pady=(12, 0))
        ttk.Label(bar, textvariable=self.status_text, style="Card.TLabel", anchor="w").pack(
            fill="x", padx=16, pady=6)
        self.on_puzzle_selected(None)

    def add_group(self, parent, title, first=False):
        if not first:
            make_divider(parent).pack(side="left", fill="y", padx=14)
        column = ttk.Frame(parent, style="Card.TFrame")
        column.pack(side="left")
        ttk.Label(column, text=title, style="CardMuted.TLabel").pack(anchor="w", pady=(0, 4))
        row = ttk.Frame(column, style="Card.TFrame")
        row.pack(anchor="w")
        return row

    def build_toolbar(self, time_limit):
        toolbar_card, toolbar = make_card(self.window, padding=10)
        toolbar_card.pack(fill="x", padx=14, pady=(14, 0))

        setup_row = self.add_group(toolbar, "Setup", first=True)
        ttk.Label(setup_row, text="Puzzle", style="Card.TLabel").pack(side="left", padx=(0, 4))
        self.puzzle_box = ttk.Combobox(setup_row, values=[CURRENT_PUZZLE] + list(PUZZLES) + [ALL_SIZES],
                                       width=9, state="readonly")
        self.puzzle_box.set(CURRENT_PUZZLE)
        self.puzzle_box.bind("<<ComboboxSelected>>", self.on_puzzle_selected)
        self.puzzle_box.pack(side="left", padx=(0, 10))
        ttk.Label(setup_row, text="Runs", style="Card.TLabel").pack(side="left", padx=(0, 4))
        self.runs = tk.IntVar(value=3)
        ttk.Spinbox(setup_row, from_=1, to=20, textvariable=self.runs, width=3).pack(side="left", padx=(0, 10))
        ttk.Label(setup_row, text="Time limit (s)", style="Card.TLabel").pack(side="left", padx=(0, 4))
        self.time_limit = tk.IntVar(value=time_limit)
        ttk.Spinbox(setup_row, from_=1, to=600, textvariable=self.time_limit, width=4).pack(side="left")

        algorithm_row = self.add_group(toolbar, "Algorithms")
        self.algorithm_chosen = {}
        for name in self.solvers:
            self.algorithm_chosen[name] = tk.BooleanVar(value=True)
            ttk.Checkbutton(algorithm_row, text=name, variable=self.algorithm_chosen[name],
                            style="Card.TCheckbutton", command=self.redraw).pack(side="left", padx=(0, 8))

        run_row = self.add_group(toolbar, "Run")
        self.start_button = ttk.Button(run_row, text="Start", style="Accent.TButton", command=self.start)
        self.stop_button = ttk.Button(run_row, text="Stop", style="Stop.TButton",
                                      command=self.stop_requested.set, state="disabled")
        self.save_button = ttk.Button(run_row, text="Save CSV\u2026", command=self.save_csv, state="disabled")
        self.save_charts_button = ttk.Button(run_row, text="Save charts\u2026", command=self.save_charts,
                                             state="disabled")
        for button in (self.start_button, self.stop_button, self.save_button, self.save_charts_button):
            button.pack(side="left", padx=(0, 4))

    def build_progress(self):
        progress = ttk.Frame(self.window)
        progress.pack(fill="x", padx=16, pady=(10, 0))
        heading = ttk.Frame(progress)
        heading.pack(fill="x")
        self.progress_text = tk.StringVar()
        ttk.Label(heading, textvariable=self.progress_text).pack(side="left")
        if self.operators:
            operator_text = " \u00b7 ".join(self.operators.values())
            ttk.Label(heading, text=f"GA / MA operators (from Settings): {operator_text}",
                      style="Muted.TLabel").pack(side="right")
        self.progress_bar = ttk.Progressbar(progress, mode="determinate", maximum=1.0)
        self.progress_bar.pack(fill="x", pady=(4, 0))

    def build_table(self):
        card, inner = make_card(self.window, padding=8)
        card.pack(fill="x", padx=14, pady=(10, 0))
        self.table = ttk.Treeview(inner, columns=[key for key, _, _ in COLUMNS], show="headings", height=5)
        for key, heading, width in COLUMNS:
            self.table.heading(key, text=heading)
            self.table.column(key, width=width, anchor="center")
        for tag, color in ROW_COLORS.items():
            self.table.tag_configure(tag, background=color)
        scrollbar = ttk.Scrollbar(inner, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=scrollbar.set)
        self.table.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="left", fill="y")

    def build_charts(self):
        card, self.charts_frame = make_card(self.window, padding=10)
        card.pack(fill="x", padx=14, pady=(10, 0))
        bars = tk.Frame(self.charts_frame, bg=COLORS["card"])
        bars.pack()
        self.bar_charts = []
        for index in range(3):
            canvas = tk.Canvas(bars, width=BAR_CHART_WIDTH, height=BAR_CHART_HEIGHT, bg=COLORS["card"],
                               highlightthickness=0)
            canvas.pack(side="left", padx=(0 if index == 0 else 8, 0))
            self.bar_charts.append(canvas)

        legend = tk.Frame(self.charts_frame, bg=COLORS["card"])
        legend.pack(anchor="w", pady=(3, 6))
        for name in self.solvers:
            swatch = tk.Canvas(legend, width=12, height=12, bg=COLORS["card"], highlightthickness=0)
            swatch.create_rectangle(1, 1, 11, 11, fill=BAR_COLORS.get(name, "#868E96"), outline="")
            swatch.pack(side="left", padx=(6, 3))
            tk.Label(legend, text=name, bg=COLORS["card"], fg=COLORS["ink_soft"], font=font(8)).pack(side="left")

        heading = tk.Frame(self.charts_frame, bg=COLORS["card"])
        heading.pack(fill="x")
        tk.Label(heading, text="Best fitness over time (0 = solved)", bg=COLORS["card"], fg=COLORS["ink"],
                 font=font(10, "bold")).pack(side="left")
        self.curve_puzzle_box = ttk.Combobox(heading, width=7, state="readonly")
        self.curve_puzzle_box.bind("<<ComboboxSelected>>", lambda event: self.draw_curves())
        self.curve_puzzle_box.pack(side="right")
        tk.Label(heading, text="Puzzle", bg=COLORS["card"], fg=COLORS["ink_soft"], font=font(9)).pack(
            side="right", padx=4)
        self.curve_chart = tk.Canvas(self.charts_frame, width=CURVE_WIDTH, height=CURVE_HEIGHT,
                                     bg=COLORS["card"], highlightthickness=0)
        self.curve_chart.pack(pady=(2, 0))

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

    def worker_is_running(self):
        return self.worker is not None and self.worker.is_alive()

    def on_puzzle_selected(self, event):
        if self.worker_is_running():
            return
        self.puzzle_names = list(self.chosen_puzzles())
        self.results = {}
        self.curves = {}
        self.total_runs = 0
        self.done_runs = 0
        self.progress_bar["value"] = 0
        self.progress_text.set("Choose the puzzle, runs and algorithms, then press Start.")
        self.curve_puzzle_box.configure(values=self.puzzle_names)
        self.curve_puzzle_box.set(self.puzzle_names[0])
        self.redraw()
        self.save_button.config(state="disabled")
        self.save_charts_button.config(state="disabled")
        self.status_text.set(f"Selected: {', '.join(self.puzzle_names)}. Press Start.")

    def fill_table(self):
        self.table.delete(*self.table.get_children())
        for puzzle_name in self.puzzle_names:
            for algorithm in self.chosen_algorithms():
                row_values = [puzzle_name, algorithm, "-", "-", "-", "-", "-", "-", "-", "-"]
                tags = ()
                result = self.results.get((puzzle_name, algorithm))
                if result:
                    row_values = [puzzle_name, algorithm, f"{result['solved']}/{result['runs']}",
                                  f"{result['success_rate']:.0%}", f"{result['avg_time']:.3f}",
                                  f"{result['min_time']:.3f}", f"{result['avg_steps']:.0f}",
                                  f"{result['avg_accuracy']:.1%}", f"{result['best_accuracy']:.1%}",
                                  f"{result['avg_mistakes']:.1f}"]
                    if result["solved"] == result["runs"]:
                        tags = ("all",)
                    elif result["solved"] == 0:
                        tags = ("none",)
                    else:
                        tags = ("some",)
                self.table.insert("", "end", values=row_values, tags=tags)

    def start(self):
        if self.worker_is_running():
            return
        algorithms = self.chosen_algorithms()
        if not algorithms:
            messagebox.showwarning("No algorithm", "Tick at least one algorithm.", parent=self.window)
            return
        puzzles = self.chosen_puzzles()
        self.puzzle_names = list(puzzles)
        runs = read_number(self.runs, 3, 1, 20)
        time_limit = read_number(self.time_limit, 30, 1, 600)
        self.run_time_limit = time_limit
        self.results = {}
        self.curves = {}
        self.total_runs = len(puzzles) * len(algorithms) * runs
        self.done_runs = 0
        self.running_puzzle = self.puzzle_names[0]
        self.running_label = ""
        self.start_clock = time.perf_counter()
        self.stop_requested.clear()
        self.curve_puzzle_box.configure(values=self.puzzle_names)
        self.curve_puzzle_box.set(self.running_puzzle)
        self.redraw()
        self.puzzle_box.config(state="disabled")
        self.start_button.config(state="disabled")
        self.save_button.config(state="disabled")
        self.save_charts_button.config(state="disabled")
        self.stop_button.config(state="normal")
        self.worker = threading.Thread(target=self.run_all, args=(puzzles, algorithms, runs, time_limit),
                                       daemon=True)
        self.worker.start()
        self.window.after(200, self.refresh)

    def run_all(self, puzzles, algorithms, runs, time_limit):
        for puzzle_name, puzzle in puzzles.items():
            puzzle_dict = puzzle.to_dict()
            for algorithm in algorithms:
                if self.stop_requested.is_set():
                    break
                result = self.run_one(puzzle, puzzle_dict, puzzle_name, algorithm, runs, time_limit)
                if result:
                    self.results[(puzzle_name, algorithm)] = result

        self.finish_clock = time.perf_counter()
        if self.stop_requested.is_set():
            self.current_text = "Stopped. Results show only the runs that finished."
        else:
            self.current_text = "Done. Lower time is better; higher success and accuracy are better."

    def run_one(self, puzzle, puzzle_dict, puzzle_name, algorithm, runs, time_limit):
        times = []
        steps = []
        accuracies = []
        mistakes = []
        solved_count = 0
        normalized_puzzle = normalize_puzzle(puzzle_dict)
        records_curve = algorithm in CURVE_COLORS
        curve_runs = self.curves.setdefault((puzzle_name, algorithm), []) if records_curve else []
        self.running_puzzle = puzzle_name

        for run_number in range(1, runs + 1):
            if self.stop_requested.is_set():
                break
            self.running_label = f"{algorithm} on {puzzle_name}, run {run_number}/{runs}"
            self.current_text = f"Running {self.running_label}\u2026"
            points = []
            curve = {"points": points, "solved": False, "end": None}
            if records_curve:
                curve_runs.append(curve)
            start_time = time.perf_counter()

            def on_step(grid, step_count):
                if records_curve:
                    value = fitness(grid, normalized_puzzle, normalized=True)
                    if not points or points[-1][1] != value:
                        points.append((time.perf_counter() - start_time, value))
                if self.stop_requested.is_set():
                    raise SolverStopped

            try:
                result = self.solvers[algorithm](puzzle_dict, on_step=on_step, time_limit=time_limit)
            except SolverStopped:
                if records_curve:
                    curve_runs.remove(curve)
                break
            elapsed = time.perf_counter() - start_time
            times.append(elapsed)
            steps.append(result["steps"])
            accuracies.append(constraint_accuracy(result["grid"], puzzle_dict))
            mistake_count, _ = puzzle.find_mistakes(result["grid"])
            mistakes.append(mistake_count)
            solved = puzzle.is_solved(result["grid"])
            if solved:
                solved_count += 1
            if records_curve:
                points.append((elapsed, fitness(result["grid"], normalized_puzzle, normalized=True)))
                curve["solved"] = solved
                curve["end"] = elapsed
            self.done_runs += 1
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
        still_running = self.worker_is_running()
        if still_running and self.curve_puzzle_box.get() != self.running_puzzle:
            self.curve_puzzle_box.set(self.running_puzzle)
        self.update_progress(still_running)
        self.redraw()
        self.status_text.set(self.current_text)
        if still_running:
            self.window.after(300, self.refresh)
        else:
            self.start_button.config(state="normal")
            self.stop_button.config(state="disabled")
            self.puzzle_box.config(state="readonly")
            if self.results:
                self.save_button.config(state="normal")
                self.save_charts_button.config(state="normal")

    def update_progress(self, still_running):
        self.progress_bar["value"] = self.done_runs / max(self.total_runs, 1)
        if still_running:
            elapsed = time.perf_counter() - self.start_clock
            current_run = min(self.done_runs + 1, self.total_runs)
            self.progress_text.set(f"Run {current_run} of {self.total_runs} \u00b7 {self.running_label} \u00b7 "
                                   f"{format_duration(elapsed)} elapsed")
        else:
            elapsed = self.finish_clock - self.start_clock
            word = "Stopped after" if self.stop_requested.is_set() else "Done:"
            self.progress_text.set(f"{word} {self.done_runs} of {self.total_runs} runs \u00b7 "
                                   f"{format_duration(elapsed)}")

    def redraw(self):
        self.fill_table()
        self.draw_charts()
        self.draw_curves()

    def draw_charts(self):
        algorithms = self.chosen_algorithms()
        successes = {}
        times = {}
        accuracies = {}
        for key, result in list(self.results.items()):
            successes[key] = result["success_rate"] * 100
            times[key] = result["avg_time"]
            accuracies[key] = result["avg_accuracy"] * 100
        success_chart, time_chart, accuracy_chart = self.bar_charts
        draw_grouped_chart(success_chart, "Success rate (%)", successes, self.puzzle_names, algorithms,
                           lambda value: f"{value:.0f}", largest_value=100)
        draw_grouped_chart(time_chart, "Average time (s, log scale)", times, self.puzzle_names, algorithms,
                           lambda value: f"{value:.3g}", log_scale=True)
        draw_grouped_chart(accuracy_chart, "Accuracy (%)", accuracies, self.puzzle_names, algorithms,
                           lambda value: f"{value:.0f}", largest_value=100)

    def draw_curves(self):
        canvas = self.curve_chart
        canvas.delete("all")
        left, right, top, bottom = 52, CURVE_WIDTH - 18, 16, CURVE_HEIGHT - 36
        canvas.create_line(left, top, left, bottom, fill=MUTED)
        canvas.create_line(left, bottom, right, bottom, fill=MUTED)
        canvas.create_text((left + right) / 2, bottom + 22, text="time (s)", fill=MUTED, font=font(8))
        canvas.create_text(14, (top + bottom) / 2, text="best fitness", angle=90, fill=MUTED, font=font(8))

        puzzle_name = self.curve_puzzle_box.get()
        series = {}
        for algorithm in self.chosen_algorithms():
            runs = [run for run in list(self.curves.get((puzzle_name, algorithm), [])) if run["points"]]
            if algorithm in CURVE_COLORS and runs:
                series[algorithm] = runs
        if not series:
            canvas.create_text((left + right) / 2, (top + bottom) / 2, fill=MUTED, font=font(9),
                               text="Run Genetic or Memetic to see how their best fitness falls over time.")
            return

        all_points = [point for runs in series.values() for run in runs for point in list(run["points"])]
        latest_time = max(point_time for point_time, value in all_points)
        show_limit = latest_time >= 0.9 * self.run_time_limit
        x_step = nice_step((self.run_time_limit if show_limit else latest_time) / 6)
        x_max = self.run_time_limit if show_limit else x_step * math.ceil(latest_time / x_step)
        y_step = nice_step(max(value for point_time, value in all_points) / 4)
        y_max = y_step * max(1, math.ceil(max(value for point_time, value in all_points) / y_step))

        def x_of(point_time):
            return left + (right - left) * min(point_time, x_max) / x_max

        def y_of(value):
            return bottom - (bottom - top) * value / y_max

        tick = 0.0
        while tick <= y_max + 1e-9:
            canvas.create_line(left, y_of(tick), right, y_of(tick), fill=GRID_LINE)
            canvas.create_text(left - 6, y_of(tick), text=f"{tick:g}", anchor="e", fill=MUTED, font=font(8))
            tick += y_step
        tick = 0.0
        while tick <= x_max + 1e-9:
            canvas.create_text(x_of(tick), bottom + 8, text=f"{tick:g}", fill=MUTED, font=font(8))
            tick += x_step
        if show_limit:
            canvas.create_line(right, top, right, bottom, fill=LIMIT_COLOR, dash=(4, 3))
            canvas.create_text(right - 4, (top + bottom) / 2, text="time limit", anchor="e", fill=LIMIT_COLOR,
                               font=font(8))

        legend_y = top + 8
        for algorithm, runs in series.items():
            light, dark = CURVE_COLORS[algorithm]
            for run in runs:
                points = list(run["points"])
                coordinates = step_coordinates(points, x_of, y_of)
                if len(coordinates) >= 4:
                    canvas.create_line(*coordinates, fill=light, width=1)
            finished = [run for run in runs if run["end"] is not None]
            for run in finished:
                end_x = x_of(run["end"])
                if run["solved"]:
                    canvas.create_oval(end_x - 4, bottom - 4, end_x + 4, bottom + 4, fill=dark, outline=dark)
                else:
                    end_y = y_of(run["points"][-1][1])
                    canvas.create_oval(end_x - 4, end_y - 4, end_x + 4, end_y + 4, outline=dark, width=2)
            if finished:
                average = average_curve(finished)
                coordinates = [number for point_time, value in average for number in (x_of(point_time), y_of(value))]
                if len(coordinates) >= 4:
                    canvas.create_line(*coordinates, fill=dark, width=3)
            solved_count = sum(1 for run in finished if run["solved"])
            canvas.create_line(right - 300, legend_y, right - 278, legend_y, fill=dark, width=3)
            if finished:
                run_word = "run" if len(finished) == 1 else "runs"
                legend_text = f"{algorithm}: average of {len(finished)} {run_word} ({solved_count} solved)"
            else:
                legend_text = f"{algorithm}: first run in progress"
            canvas.create_text(right - 272, legend_y, anchor="w", font=font(8), fill=COLORS["ink"],
                               text=legend_text)
            legend_y += 15
        canvas.create_text(right - 300, legend_y, anchor="w", fill=MUTED, font=font(8),
                           text="thin line = one run \u00b7 dot = solved \u00b7 ring = ended unsolved")

    def save_csv(self):
        path = filedialog.asksaveasfilename(parent=self.window, defaultextension=".csv",
                                            filetypes=[("CSV", "*.csv")])
        if not path:
            return
        rows = [dict(row, **self.operators) for row in self.results.values()]
        with open(path, "w", newline="", encoding="utf-8") as csv_file:
            writer = csv.DictWriter(csv_file, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        self.status_text.set(f"Saved {len(rows)} rows to {path}")

    def save_charts(self):
        path = filedialog.asksaveasfilename(parent=self.window, defaultextension=".png",
                                            filetypes=[("PNG image", "*.png")])
        if not path:
            return
        self.window.lift()
        self.window.update()
        try:
            from PIL import ImageGrab
        except ImportError:
            base = path.rsplit(".", 1)[0]
            canvases = {"success": self.bar_charts[0], "time": self.bar_charts[1],
                        "accuracy": self.bar_charts[2], "fitness": self.curve_chart}
            for name, canvas in canvases.items():
                canvas.postscript(file=f"{base}_{name}.ps", colormode="color")
            self.status_text.set(f"Pillow is not installed, so the charts were saved as {base}_*.ps files.")
            return
        frame = self.charts_frame
        left, top = frame.winfo_rootx(), frame.winfo_rooty()
        ImageGrab.grab((left, top, left + frame.winfo_width(), top + frame.winfo_height()),
                       all_screens=True).save(path)
        self.status_text.set(f"Saved the charts to {path}")

    def close(self):
        self.stop_requested.set()
        self.window.destroy()


def draw_grouped_chart(canvas, title, values, group_names, bar_names, label_of, largest_value=None,
                       log_scale=False):
    canvas.delete("all")
    canvas.create_text(8, 12, text=title, anchor="w", font=font(10, "bold"), fill=COLORS["ink"])
    left = 40 if log_scale else 8
    right = BAR_CHART_WIDTH - 8
    bottom = BAR_CHART_HEIGHT - 24
    top = 40
    canvas.create_line(left, bottom, right, bottom, fill=MUTED)
    if not group_names or not bar_names:
        return

    if log_scale:
        positive_values = [value for value in values.values() if value > 0] or [1.0]
        low = 10 ** math.floor(math.log10(min(positive_values) / 1.5))
        high = 10 ** math.ceil(math.log10(max(positive_values)))
        if high <= low:
            high = low * 10
        span = math.log10(high) - math.log10(low)

        def fraction_of(value):
            return (math.log10(max(value, low)) - math.log10(low)) / span

        decade = low
        while decade <= high * 1.0001:
            y = bottom - (bottom - top) * fraction_of(decade)
            canvas.create_line(left, y, right, y, fill=GRID_LINE)
            canvas.create_text(left - 4, y, text=f"{decade:g}", anchor="e", fill=MUTED, font=font(7))
            decade *= 10
    else:
        if largest_value is None:
            largest_value = max(list(values.values()) + [0.001])

        def fraction_of(value):
            return min(value / largest_value, 1)

        for fraction in (0.5, 1):
            y = bottom - (bottom - top) * fraction
            canvas.create_line(left, y, right, y, fill=GRID_LINE)

    group_width = (right - left) / len(group_names)
    bar_width = group_width * 0.8 / len(bar_names)
    show_numbers = bar_width >= 24
    for group_index, group_name in enumerate(group_names):
        group_left = left + group_index * group_width + group_width * 0.1
        canvas.create_text(group_left + group_width * 0.4, bottom + 11, text=group_name, font=font(8),
                           fill=COLORS["ink_soft"])
        for bar_index, bar_name in enumerate(bar_names):
            value = values.get((group_name, bar_name))
            if value is None:
                continue
            bar_left = group_left + bar_index * bar_width
            bar_height = max((bottom - top) * fraction_of(value), 1)
            canvas.create_rectangle(bar_left + 1, bottom - bar_height, bar_left + bar_width - 1, bottom,
                                    fill=BAR_COLORS.get(bar_name, "#868E96"), outline="")
            if show_numbers:
                canvas.create_text(bar_left + bar_width / 2, bottom - bar_height - 8, text=label_of(value),
                                   font=font(8), fill=COLORS["ink"])


def step_coordinates(points, x_of, y_of):
    coordinates = []
    for point_time, value in points:
        x, y = x_of(point_time), y_of(value)
        if coordinates:
            coordinates += [x, coordinates[-1]]
        coordinates += [x, y]
    return coordinates


def average_curve(runs):
    end_time = max(run["end"] for run in runs)
    run_times = [[point_time for point_time, value in run["points"]] for run in runs]
    average = []
    for index in range(AVERAGE_POINTS + 1):
        moment = end_time * index / AVERAGE_POINTS
        total = 0.0
        for run, times in zip(runs, run_times):
            position = bisect.bisect_right(times, moment) - 1
            total += run["points"][max(position, 0)][1]
        average.append((moment, total / len(runs)))
    return average


def nice_step(raw_step):
    if raw_step <= 0:
        return 1.0
    magnitude = 10 ** math.floor(math.log10(raw_step))
    for multiple in (1, 2, 5, 10):
        if multiple * magnitude >= raw_step:
            return multiple * magnitude
    return 10 * magnitude


def format_duration(seconds):
    if seconds < 60:
        return f"{seconds:.0f} s"
    return f"{int(seconds // 60)} min {seconds % 60:.0f} s"


def read_number(variable, default, smallest, largest):
    try:
        number = int(variable.get())
    except (tk.TclError, ValueError):
        return default
    return max(smallest, min(largest, number))
