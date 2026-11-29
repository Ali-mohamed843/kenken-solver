# KenKen Puzzle Solver

Solves KenKen puzzles (3x3 to 9x9) with three algorithms: **Backtracking**, a **Genetic Algorithm (GA)** and a **Memetic Algorithm (MA)**.

## How to run

```
python main.py                      # GUI
python benchmark.py --runs 3        # command-line benchmark (add --csv out.csv)
```

Only the Python standard library is needed (Tkinter for the GUI).

## Features

- **Choose a solver:** Backtracking, Genetic or Memetic, from the GUI dropdown.
- **Input puzzles:** sample puzzles (4x4 to 9x9), random puzzle generator, typed text format (*Enter…*), and load/save as `.txt` or `.json`.
- **Play by hand:** click a cell and type digits. *Check* highlights mistakes.
- **Watch the solving process:** the grid updates live, with the step count, elapsed time and number of mistakes. *Backtracking step delay* slows the search down so you can follow it.
- **Results table:** every run adds a row: algorithm, correct or not, number of violations, time, work (placements or generations), and a note (solved, time limit, stopped, no solution…). Click a row to show that algorithm's grid on the board.
- **Settings… button:** opens a window to tune the algorithms: population size, generations, mutation rate, crossover rate, tournament size, elitism, restart after N stuck generations, MA local-search steps, backtracking step delay and time limit. Values are kept after closing it, and *Reset defaults* restores them.
- **Performance metrics:** *Compare / Benchmark* runs the algorithms several times and shows success rate, average and minimum time, steps, constraint accuracy and mistakes, with bar charts and CSV export.

## Files

| File | Purpose |
|---|---|
| `main.py` | Entry point (starts the GUI) |
| `gui.py` | Main window: board, input, solving, live progress, results table, settings window |
| `compare_window.py` | Side-by-side comparison of the algorithms, with charts |
| `backtracking.py` | Backtracking search |
| `genetic.py` | Genetic Algorithm |
| `memetic.py` | Memetic Algorithm (GA plus local search) |
| `common.py` | Puzzle model, constraint checks, fitness, generator, text format |
| `puzzles.py` | Sample puzzles |
| `benchmark.py` | Command-line benchmark |
| `docs/` | Project report and figures (see below) |

## Report and documentation

The full project report is in the `docs` folder:

- [`docs/KenKen_Solver_Report.pdf`](docs/KenKen_Solver_Report.pdf): the report, ready to read or print.
- [`docs/KenKen_Solver_Report.docx`](docs/KenKen_Solver_Report.docx): the same report in Word, for editing.
- [`docs/figures/`](docs/figures/): all diagrams, charts and screenshots as PNG files (useful for slides).

The report covers the project idea, main functionalities, similar applications, a literature review, the dataset, the three algorithms, the design diagrams (architecture, use case, class, sequence and flowcharts), five experiments with their results, the development platform and each team member's role.

## The algorithms

### 1. Backtracking search
- Fills one empty cell at a time and tries the digits 1..N.
- **Cell choice (MRV):** always picks the empty cell with the fewest legal digits, so dead ends show up early.
- **Constraint checks before placing a digit:** no repeat in the row or column, and the cage can still reach its target (bounds on sums and products, divisibility, and the possible partner for `-` and `÷`).
- On a violation it undoes the digit and tries the next one (backtracks).
- It is complete: it always finds a solution if one exists, and it can prove that a puzzle has **no solution**.

### 2. Genetic Algorithm
- **Representation:** an individual is a full N×N grid in which every row is a permutation of 1..N, so the row rule always holds. The starting population is random Latin squares.
- **Fitness (minimised, 0 = solved):** repeated digits in columns and rows, plus a penalty for each unsatisfied cage. `+` cages get a small extra penalty based on how far they are from the target.
- **Selection:** tournament (default size 3).
- **Crossover:** row-wise uniform, applied with the *crossover rate* (otherwise the child is a copy of one parent). Each row of the child comes from one parent, so rows stay permutations.
- **Mutation:** each row has a *mutation rate* chance of swapping two of its cells. Sometimes two whole rows are swapped.
- **Elitism:** the best individuals are copied unchanged into the next generation.
- **Restart on stagnation:** if the best fitness doesn't improve for N generations, all individuals except the elite are replaced with random ones (N = 0 turns this off).
- **Stops when** the puzzle is solved, the generation limit is reached, or the time limit runs out.

### 3. Memetic Algorithm
- Uses the same GA operators, plus **individual learning**: each new child is improved by **simulated-annealing local search** (swap two cells in a row, keep the swap if it is better, or sometimes even if it is worse).
- This combines global exploration (the population) with local refinement (the "meme"). Each generation is slower than a GA generation, but it needs far fewer generations.

## Challenges and how they were handled

| Challenge | Solution |
|---|---|
| **Representation:** a random grid breaks almost every rule | Rows are permutations and the population starts as Latin squares, so the row rule is always true and most columns start correct. |
| **Genetic operators must not create invalid rows** | Crossover swaps whole rows. Mutation only swaps cells inside a row. |
| **Constraint handling** | Hard constraints are built into the representation (rows). Soft constraints (columns, cages) become fitness penalties. Backtracking checks constraints directly and prunes. |
| **Flat fitness landscape** (many grids score the same) | A graded penalty for `+` cages gives the search a direction. |
| **Premature convergence / getting stuck in local optima** | Tournament selection, mutation, restart on stagnation, and in the MA, simulated annealing that sometimes accepts worse moves. |
| **Slow backtracking on big grids** | MRV cell ordering and early cage pruning. |

## Benchmark results

Same numbers as Experiment 1 in the report: 5 runs per puzzle, 30 s time limit, with the default values from the *Settings* window (population 150, 1000 generations, mutation 0.15, crossover 0.9, tournament 3, elitism 2, restart after 150, MA local search 40). Each cell shows solved runs out of 5, average time per run, and average accuracy.

| Puzzle | Backtracking | Genetic | Memetic |
|---|---|---|---|
| 4x4 | 5/5, 0.001 s | 5/5, 0.02 s | 5/5, 0.07 s |
| 5x5 | 5/5, 0.003 s | 2/5, 2.56 s (91%) | 5/5, 0.66 s |
| 6x6 | 5/5, 0.008 s | 1/5, 3.97 s (86%) | 5/5, 1.50 s |
| 7x7 | 5/5, 0.024 s | 0/5, 5.03 s (78%) | 4/5, 11.7 s (99%) |
| 8x8 | 5/5, 0.061 s | 0/5, 6.09 s (68%) | 2/5, 23.7 s (88%) |
| 9x9 | 5/5, 0.27 s | 0/5, 8.36 s (61%) | 1/5, 29.8 s (83%) |

Accuracy is the share of rows, columns and cages that are correct in the grid returned (100% when every run solved it). The GA's failed runs stopped at the 1000-generation limit; with 10,000 generations it solved the 5x5 in 4 of 5 runs (report, Experiment 4). The MA's failed runs hit the time limit.

## Strengths and weaknesses

| | Backtracking | Genetic | Memetic |
|---|---|---|---|
| Finds a solution if one exists | Always | Not guaranteed | Not guaranteed |
| Can prove "no solution" | Yes | No | No |
| Speed (in this project) | Fastest: under 0.3 s up to 9x9 | Reliable only on 4x4; gets close on bigger grids | Reliable up to 6x6, mostly 7x7, sometimes 8x8 and 9x9 |
| Result if stopped early | Partly filled grid | Best grid so far (complete, with a few mistakes) | Best grid so far |
| Main weakness | Worst case is exponential | Gets stuck in local optima | Each generation is expensive (local search) |

**Conclusion:** for a well-defined logic puzzle like KenKen, a constraint-aware backtracking search is the best method. The GA shows how an evolutionary search can approach the problem. The MA shows that adding local search to a GA makes it much stronger: with the same settings it solved every run up to 6x6 and most 7x7 runs, while the plain GA solved nothing above 6x6.
