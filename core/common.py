import json
import random
import time
from pathlib import Path

OPERATIONS = ("+", "-", "*", "/", "=")
OPERATION_SYMBOLS = {"+": "+", "-": "-", "*": "×", "/": "÷", "=": ""}
SMALLEST_GRID_SIZE = 3
LARGEST_GRID_SIZE = 9
CAGE_LABELS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
TEXT_FORMAT_HEADER = "# KenKen puzzle: size, then the cage map (one label per cell), then 'label target op'"


class SolverStopped(Exception):
    pass


def normalize_puzzle(puzzle):
    normalized_puzzle = dict(puzzle)
    normalized_puzzle["n"] = int(puzzle["n"])

    normalized_cages = []
    for cage in puzzle["cages"]:
        normalized_cells = []
        for cell in cage["cells"]:
            row, column = cell
            normalized_cells.append((int(row), int(column)))

        normalized_cage = dict(cage)
        normalized_cage["target"] = int(cage["target"])
        normalized_cage["cells"] = normalized_cells
        normalized_cages.append(normalized_cage)

    normalized_puzzle["cages"] = normalized_cages
    validate_puzzle(normalized_puzzle)
    return normalized_puzzle


def validate_puzzle(puzzle):
    grid_size = int(puzzle["n"])
    if grid_size < SMALLEST_GRID_SIZE or grid_size > LARGEST_GRID_SIZE:
        raise ValueError(f"Grid size N must be from {SMALLEST_GRID_SIZE} through {LARGEST_GRID_SIZE}.")

    used_cells = set()
    for cage in puzzle["cages"]:
        operation = cage.get("op")
        cells = cage.get("cells")
        target = cage.get("target")

        if operation not in OPERATIONS:
            raise ValueError(f"Unsupported cage operation: {operation!r}.")
        if not cells:
            raise ValueError("Every cage must contain at least one cell.")
        if operation == "=" and len(cells) != 1:
            raise ValueError(f"The cage with target {target} has no operation, so it must have one cell.")
        if operation in ("-", "/") and len(cells) != 2:
            raise ValueError(f"The '{operation}' cage with target {target} must have exactly two cells.")

        for row, column in cells:
            cell_is_inside_grid = 0 <= row < grid_size and 0 <= column < grid_size
            if not cell_is_inside_grid:
                raise ValueError(f"Cell {(row, column)} is outside the grid.")
            if (row, column) in used_cells:
                raise ValueError(f"Cell {(row, column)} appears in more than one cage.")
            used_cells.add((row, column))

    cell_count = grid_size * grid_size
    if len(used_cells) != cell_count:
        raise ValueError(f"Cages must cover all {cell_count} cells (currently {len(used_cells)}).")


def load_puzzle(path):
    with open(path, encoding="utf-8") as puzzle_file:
        return normalize_puzzle(json.load(puzzle_file))


def save_puzzle(puzzle, path):
    normalized_puzzle = normalize_puzzle(puzzle)

    cages_for_json = []
    for cage in normalized_puzzle["cages"]:
        cells_as_lists = []
        for row, column in cage["cells"]:
            cells_as_lists.append([row, column])

        cage_for_json = dict(cage)
        cage_for_json["cells"] = cells_as_lists
        cages_for_json.append(cage_for_json)
    normalized_puzzle["cages"] = cages_for_json

    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    json_text = json.dumps(normalized_puzzle, indent=2, ensure_ascii=False)
    file_path.write_text(json_text + "\n", encoding="utf-8")


def empty_grid(grid_size):
    grid = []
    for _ in range(grid_size):
        grid.append([0] * grid_size)
    return grid


def copy_grid(grid):
    copied_grid = []
    for row_values in grid:
        copied_grid.append(list(row_values))
    return copied_grid


def get_column_values(grid, column):
    column_values = []
    for row_values in grid:
        column_values.append(row_values[column])
    return column_values


def get_cage_values(grid, cage):
    cage_values = []
    for row, column in cage["cells"]:
        cage_values.append(grid[row][column])
    return cage_values


def count_distinct_filled_values(values):
    distinct_values = set()
    for value in values:
        if value != 0:
            distinct_values.add(value)
    return len(distinct_values)


def product_of(values):
    product = 1
    for value in values:
        product *= value
    return product


def cage_is_satisfied(values, operation, target):
    if not values or 0 in values:
        return True

    if operation == "+":
        return sum(values) == target

    if operation == "*":
        return product_of(values) == target

    if operation == "-":
        if len(values) != 2:
            return False
        return abs(values[0] - values[1]) == target

    if operation == "/":
        if len(values) != 2:
            return False
        larger_value = max(values)
        smaller_value = min(values)
        return larger_value % smaller_value == 0 and larger_value // smaller_value == target

    return len(values) == 1 and values[0] == target


def cage_can_still_be_satisfied(values, cage, grid_size):
    filled_values = []
    for value in values:
        if value != 0:
            filled_values.append(value)
    empty_cell_count = len(values) - len(filled_values)

    operation = cage["op"]
    target = cage["target"]

    if empty_cell_count == 0:
        return cage_is_satisfied(filled_values, operation, target)

    if operation == "=":
        return 1 <= target <= grid_size

    if operation == "+":
        smallest_possible_sum = sum(filled_values) + empty_cell_count * 1
        largest_possible_sum = sum(filled_values) + empty_cell_count * grid_size
        return smallest_possible_sum <= target <= largest_possible_sum

    if operation == "*":
        current_product = product_of(filled_values)
        if target % current_product != 0:
            return False
        largest_possible_product = current_product * grid_size ** empty_cell_count
        return current_product <= target <= largest_possible_product

    if operation in ("-", "/"):
        if len(values) != 2:
            return False
        if not filled_values:
            return True
        known_value = filled_values[0]
        if operation == "-":
            return known_value + target <= grid_size or known_value - target >= 1
        return known_value * target <= grid_size or known_value % target == 0

    return False


def fitness(grid, puzzle, normalized=False):
    if normalized:
        normalized_puzzle = puzzle
    else:
        normalized_puzzle = normalize_puzzle(puzzle)

    grid_size = normalized_puzzle["n"]
    valid_values = set(range(1, grid_size + 1))
    score = 0

    for row_values in grid:
        score += grid_size - count_distinct_filled_values(row_values)
        for value in row_values:
            if value not in valid_values:
                score += 1

    for column in range(grid_size):
        column_values = get_column_values(grid, column)
        score += grid_size - count_distinct_filled_values(column_values)

    for cage in normalized_puzzle["cages"]:
        cage_values = get_cage_values(grid, cage)
        empty_cell_count = cage_values.count(0)

        if empty_cell_count > 0:
            score += empty_cell_count + 1

        elif not cage_is_satisfied(cage_values, cage["op"], cage["target"]):
            score += 1

            operation, target = cage["op"], cage["target"]
            if operation == "+":
                off = abs(sum(cage_values) - target) / (2 * grid_size)
            elif operation == "-":
                off = abs(abs(cage_values[0] - cage_values[1]) - target) / grid_size
            elif operation in ("*", "/"):
                if operation == "*":
                    value = product_of(cage_values)
                else:
                    value = max(cage_values) / min(cage_values)
                off = (max(value, target) / min(value, target) - 1) / grid_size
            else:
                off = 1
            score += min(off, 1) * 0.5

    return score


def is_solved(grid, puzzle):
    normalized_puzzle = normalize_puzzle(puzzle)
    grid_size = normalized_puzzle["n"]
    all_digits = set(range(1, grid_size + 1))

    if len(grid) != grid_size:
        return False

    for row_values in grid:
        if len(row_values) != grid_size:
            return False
        if set(row_values) != all_digits:
            return False

    for column in range(grid_size):
        if set(get_column_values(grid, column)) != all_digits:
            return False

    for cage in normalized_puzzle["cages"]:
        cage_values = get_cage_values(grid, cage)
        if not cage_is_satisfied(cage_values, cage["op"], cage["target"]):
            return False

    return True


def run_with_metrics(solve_function, puzzle, **solver_options):
    start_time = time.perf_counter()
    try:
        solver_result = solve_function(puzzle, **solver_options)
        grid = solver_result.get("grid", empty_grid(int(puzzle["n"])))
        solved = is_solved(grid, puzzle)
    except Exception as error:
        return {
            "time": time.perf_counter() - start_time,
            "steps": 0,
            "errors": [f"{type(error).__name__}: {error}"],
            "solved": False,
            "grid": empty_grid(int(puzzle["n"])),
        }

    return {
        "time": time.perf_counter() - start_time,
        "steps": solver_result.get("steps", 0),
        "errors": [],
        "solved": solved,
        "grid": grid,
    }


class Cage:
    def __init__(self, cells, operation, target):
        self.cells = list(cells)
        self.operation = operation
        self.target = target

    def is_satisfied(self, values):
        return cage_is_satisfied(values, self.operation, self.target)

    def label(self):
        return f"{self.target}{OPERATION_SYMBOLS[self.operation]}"


class Puzzle:
    def __init__(self, size, cages):
        self.size = size
        self.cages = cages

        self.cage_index_at = []
        for _ in range(size):
            self.cage_index_at.append([-1] * size)
        for cage_index, cage in enumerate(cages):
            for row, column in cage.cells:
                self.cage_index_at[row][column] = cage_index

    @classmethod
    def from_dict(cls, puzzle):
        normalized_puzzle = normalize_puzzle(puzzle)
        cages = []
        for cage in normalized_puzzle["cages"]:
            cages.append(Cage(cage["cells"], cage["op"], cage["target"]))
        return cls(normalized_puzzle["n"], cages)

    def to_dict(self):
        cages = []
        for cage in self.cages:
            cells_as_lists = []
            for row, column in cage.cells:
                cells_as_lists.append([row, column])
            cages.append({"op": cage.operation, "target": cage.target, "cells": cells_as_lists})
        return {"n": self.size, "cages": cages}

    def validate(self):
        normalize_puzzle(self.to_dict())

    def find_mistakes(self, grid):
        mistake_count = 0
        wrong_cells = set()

        for line_index in range(self.size):
            row_cells = []
            column_cells = []
            for position in range(self.size):
                row_cells.append((line_index, position))
                column_cells.append((position, line_index))

            for line_cells in (row_cells, column_cells):
                cells_by_value = {}
                for row, column in line_cells:
                    value = grid[row][column]
                    if value != 0:
                        cells_by_value.setdefault(value, []).append((row, column))

                for cells_with_same_value in cells_by_value.values():
                    if len(cells_with_same_value) > 1:
                        mistake_count += len(cells_with_same_value) - 1
                        wrong_cells.update(cells_with_same_value)

        for cage in self.cages:
            cage_values = []
            for row, column in cage.cells:
                cage_values.append(grid[row][column])
            if 0 not in cage_values and not cage.is_satisfied(cage_values):
                mistake_count += 1
                wrong_cells.update(cage.cells)

        return mistake_count, wrong_cells

    def is_solved(self, grid):
        if len(grid) != self.size:
            return False
        for row_values in grid:
            if len(row_values) != self.size:
                return False
            for value in row_values:
                if value < 1 or value > self.size:
                    return False
        mistake_count, _ = self.find_mistakes(grid)
        return mistake_count == 0


def random_latin_square(grid_size, random_generator):
    base_square = []
    for row in range(grid_size):
        row_values = []
        for column in range(grid_size):
            row_values.append((row + column) % grid_size + 1)
        base_square.append(row_values)
    random_generator.shuffle(base_square)

    column_order = list(range(grid_size))
    random_generator.shuffle(column_order)

    new_digit_for = list(range(1, grid_size + 1))
    random_generator.shuffle(new_digit_for)

    latin_square = []
    for row in range(grid_size):
        row_values = []
        for column in column_order:
            old_digit = base_square[row][column]
            row_values.append(new_digit_for[old_digit - 1])
        latin_square.append(row_values)
    return latin_square


def grow_random_cage(start_cell, free_cells, random_generator):
    wanted_size = random_generator.choices([1, 2, 3, 4], weights=[8, 50, 30, 12])[0]
    cage_cells = [start_cell]
    free_cells.discard(start_cell)

    while len(cage_cells) < wanted_size:
        neighbour_options = []
        for row, column in cage_cells:
            for row_step, column_step in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                neighbour = (row + row_step, column + column_step)
                if neighbour in free_cells:
                    neighbour_options.append(neighbour)

        if not neighbour_options:
            break

        next_cell = random_generator.choice(neighbour_options)
        cage_cells.append(next_cell)
        free_cells.discard(next_cell)

    return cage_cells


def choose_cage_rule(values, random_generator):
    if len(values) == 1:
        return "=", values[0]

    if len(values) == 2:
        larger_value = max(values)
        smaller_value = min(values)
        operation_options = ["+", "-", "*"]
        if larger_value % smaller_value == 0:
            operation_options += ["/", "/"]
        operation = random_generator.choice(operation_options)

        if operation == "+":
            return operation, larger_value + smaller_value
        if operation == "-":
            return operation, larger_value - smaller_value
        if operation == "*":
            return operation, larger_value * smaller_value
        return operation, larger_value // smaller_value

    operation = random_generator.choice(["+", "*"])
    if operation == "+":
        return operation, sum(values)
    return operation, product_of(values)


def generate(grid_size, seed=None):
    random_generator = random.Random(seed)
    solution = random_latin_square(grid_size, random_generator)

    free_cells = set()
    for row in range(grid_size):
        for column in range(grid_size):
            free_cells.add((row, column))

    start_cells = sorted(free_cells)
    random_generator.shuffle(start_cells)

    cages = []
    for start_cell in start_cells:
        if start_cell not in free_cells:
            continue
        cage_cells = grow_random_cage(start_cell, free_cells, random_generator)

        solution_values = []
        for row, column in cage_cells:
            solution_values.append(solution[row][column])
        operation, target = choose_cage_rule(solution_values, random_generator)

        cages.append(Cage(cage_cells, operation, target))

    return Puzzle(grid_size, cages)


def cage_label(cage_index):
    if cage_index < len(CAGE_LABELS):
        return CAGE_LABELS[cage_index]
    return f"c{cage_index}"


def to_text(puzzle):
    lines = [TEXT_FORMAT_HEADER, str(puzzle.size)]

    for row in range(puzzle.size):
        row_labels = []
        for column in range(puzzle.size):
            row_labels.append(cage_label(puzzle.cage_index_at[row][column]))
        lines.append(" ".join(row_labels))

    for cage_index, cage in enumerate(puzzle.cages):
        if cage.operation == "=":
            operation_text = ""
        else:
            operation_text = cage.operation
        lines.append(f"{cage_label(cage_index)} {cage.target}{operation_text}")

    return "\n".join(lines)


def from_text(text):
    lines = []
    for raw_line in text.splitlines():
        line = raw_line.split("#")[0].strip()
        if line:
            lines.append(line)

    if not lines:
        raise ValueError("The puzzle text is empty.")
    try:
        grid_size = int(lines[0])
    except ValueError:
        raise ValueError(f"The first line must be the grid size, not '{lines[0]}'.")
    if grid_size < SMALLEST_GRID_SIZE or grid_size > LARGEST_GRID_SIZE:
        raise ValueError(f"Size must be {SMALLEST_GRID_SIZE}..{LARGEST_GRID_SIZE}")
    if len(lines) < grid_size + 1:
        raise ValueError(f"Expected {grid_size} rows of cage labels after the size.")

    label_grid = []
    for line in lines[1:grid_size + 1]:
        row_labels = line.split()
        if len(row_labels) == 1 and len(row_labels[0]) == grid_size:
            row_labels = list(row_labels[0])
        if len(row_labels) != grid_size:
            raise ValueError(f"Row '{line}' must have {grid_size} labels")
        label_grid.append(row_labels)

    rule_by_label = {}
    for line in lines[grid_size + 1:]:
        parts = line.split()
        label = parts[0]
        rule_text = "".join(parts[1:])
        rule_text = rule_text.replace("x", "*").replace("×", "*").replace("÷", "/")

        if rule_text and rule_text[-1] in "+-*/=":
            operation = rule_text[-1]
            number_text = rule_text[:-1]
        else:
            operation = "="
            number_text = rule_text

        try:
            target = int(number_text)
        except ValueError:
            raise ValueError(f"Cage '{label}' has an invalid rule: '{rule_text}'.")
        rule_by_label[label] = (operation, target)

    cells_by_label = {}
    for row in range(grid_size):
        for column in range(grid_size):
            label = label_grid[row][column]
            cells_by_label.setdefault(label, []).append((row, column))

    cages = []
    for label, cells in cells_by_label.items():
        if label not in rule_by_label:
            raise ValueError(f"No rule given for cage '{label}'")
        operation, target = rule_by_label[label]
        cages.append(Cage(cells, operation, target))

    return Puzzle(grid_size, cages)
