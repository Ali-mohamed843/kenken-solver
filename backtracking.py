
from threading import Event

from common import (
    normalize_puzzle,
    empty_grid,
    _cage_possible,
    is_solved,
    Context,
    Stopped,
    result as build_result
)


def is_valid(grid, puzzle, r, c, v):
    n = puzzle["n"]

    # Check 1: value must be between 1 and n
    if v < 1 or v > n:
        return False

    # Check 2: check the row
    for col in range(n):
        if col != c and grid[r][col] == v:
            return False

    # Check 3: check the column
    for row in range(n):
        if row != r and grid[row][c] == v:
            return False

    # Check 4: check the cage
    for cage in puzzle["cages"]:
        if (r, c) in cage["cells"]:

            values = [
                grid[row][col]
                for row, col in cage["cells"]
            ]

            index = cage["cells"].index((r, c))
            values[index] = v

            if not _cage_possible(values, cage, n):
                return False

            break

    return True


def pick_next_cell(grid, puzzle):
    n = puzzle["n"]

    best_cell = None
    min_options = n + 1

    for r in range(n):
        for c in range(n):

            if grid[r][c] == 0:

                options = []

                for v in range(1, n + 1):
                    if is_valid(grid, puzzle, r, c, v):
                        options.append(v)

                if len(options) < min_options:
                    min_options = len(options)
                    best_cell = (r, c)

                if min_options == 0:
                    return best_cell

    return best_cell


def solve(puzzle, on_step=None, time_limit=60):

    normalized_puzzle = normalize_puzzle(puzzle.to_dict())

    n = normalized_puzzle["n"]
    grid = empty_grid(n)

    steps = 0

    ctx = Context(
        emit=None,
        stop_event=Event(),
        time_limit=time_limit
    )

    best_grid = [row[:] for row in grid]
    best_count = 0

    def backtrack():
        nonlocal steps, best_grid, best_count

        ctx.check()

        if is_solved(grid, normalized_puzzle):
            return True

        cell = pick_next_cell(grid, normalized_puzzle)

        if cell is None:
            return False

        r, c = cell

        for v in range(1, n + 1):

            ctx.check()

            if is_valid(grid, normalized_puzzle, r, c, v):

                grid[r][c] = v
                steps += 1

                filled_cells = sum(
                    1
                    for row in grid
                    for value in row
                    if value != 0
                )

                if filled_cells > best_count:
                    best_count = filled_cells
                    best_grid = [row[:] for row in grid]

                if on_step:
                    on_step([row[:] for row in grid], steps)

                if backtrack():
                    return True

                grid[r][c] = 0

        return False

    try:
        solved = backtrack()

    except Stopped:
        solved = False

    final_grid = grid if solved else best_grid

    final_result = build_result(
        "Backtracking",
        puzzle,
        final_grid,
        ctx,
        steps,
        ctx.reason or ("Solution found" if solved else "No solution found")
    )

    final_result["steps"] = steps

    return final_result
