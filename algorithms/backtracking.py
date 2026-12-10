import time

from core.common import (
    Puzzle,
    normalize_puzzle,
    empty_grid,
    copy_grid,
    cage_can_still_be_satisfied,
    is_solved,
)


class TimeLimitReached(Exception):
    pass


def is_valid(grid, puzzle, row, column, value):
    grid_size = puzzle["n"]

    if value < 1 or value > grid_size:
        return False

    for other_column in range(grid_size):
        if other_column != column and grid[row][other_column] == value:
            return False

    for other_row in range(grid_size):
        if other_row != row and grid[other_row][column] == value:
            return False

    for cage in puzzle["cages"]:
        if (row, column) in cage["cells"]:

            cage_values = [
                grid[cage_row][cage_column]
                for cage_row, cage_column in cage["cells"]
            ]

            position_in_cage = cage["cells"].index((row, column))
            cage_values[position_in_cage] = value

            if not cage_can_still_be_satisfied(cage_values, cage, grid_size):
                return False

            break

    return True


def pick_next_cell(grid, puzzle):
    grid_size = puzzle["n"]

    best_cell = None
    fewest_options = grid_size + 1

    for row in range(grid_size):
        for column in range(grid_size):

            if grid[row][column] == 0:

                possible_values = []

                for value in range(1, grid_size + 1):
                    if is_valid(grid, puzzle, row, column, value):
                        possible_values.append(value)

                if len(possible_values) < fewest_options:
                    fewest_options = len(possible_values)
                    best_cell = (row, column)

                if fewest_options == 0:
                    return best_cell

    return best_cell


def solve(puzzle, on_step=None, time_limit=60, step_delay=0):

    if isinstance(puzzle, Puzzle):
        puzzle = puzzle.to_dict()
    normalized_puzzle = normalize_puzzle(puzzle)

    grid_size = normalized_puzzle["n"]
    grid = empty_grid(grid_size)

    steps = 0
    deadline = time.perf_counter() + time_limit

    best_grid = copy_grid(grid)
    best_filled_count = 0

    def check_time():
        if time.perf_counter() > deadline:
            raise TimeLimitReached

    def backtrack():
        nonlocal steps, best_grid, best_filled_count

        check_time()

        if is_solved(grid, normalized_puzzle):
            return True

        cell = pick_next_cell(grid, normalized_puzzle)

        if cell is None:
            return False

        row, column = cell

        for value in range(1, grid_size + 1):

            check_time()

            if is_valid(grid, normalized_puzzle, row, column, value):

                grid[row][column] = value
                steps += 1

                filled_cell_count = sum(
                    1
                    for row_values in grid
                    for cell_value in row_values
                    if cell_value != 0
                )

                if filled_cell_count > best_filled_count:
                    best_filled_count = filled_cell_count
                    best_grid = [row_values[:] for row_values in grid]

                if on_step:
                    on_step([row_values[:] for row_values in grid], steps)

                if step_delay > 0:
                    time.sleep(step_delay / 1000)

                if backtrack():
                    return True

                grid[row][column] = 0

        return False

    no_solution = False
    try:
        solved = backtrack()
        no_solution = not solved
    except TimeLimitReached:
        solved = False

    final_grid = copy_grid(grid) if solved else best_grid

    return {
        "grid": final_grid,
        "solved": solved,
        "steps": steps,
        "no_solution": no_solution,
    }


def count_solutions(puzzle, limit=None, time_limit=600):

    if isinstance(puzzle, Puzzle):
        puzzle = puzzle.to_dict()
    normalized_puzzle = normalize_puzzle(puzzle)

    grid_size = normalized_puzzle["n"]
    grid = empty_grid(grid_size)
    deadline = time.perf_counter() + time_limit
    solutions = []

    def search():
        if time.perf_counter() > deadline:
            raise TimeLimitReached

        if is_solved(grid, normalized_puzzle):
            solutions.append(copy_grid(grid))
            return limit is not None and len(solutions) >= limit

        cell = pick_next_cell(grid, normalized_puzzle)

        if cell is None:
            return False

        row, column = cell

        for value in range(1, grid_size + 1):
            if is_valid(grid, normalized_puzzle, row, column, value):
                grid[row][column] = value
                if search():
                    return True
                grid[row][column] = 0

        return False

    start_time = time.perf_counter()
    try:
        stopped_at_limit = search()
        complete = not stopped_at_limit
    except TimeLimitReached:
        complete = False

    return {
        "count": len(solutions),
        "complete": complete,
        "solutions": solutions,
        "time": time.perf_counter() - start_time,
    }
