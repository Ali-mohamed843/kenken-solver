import argparse
import os

from algorithms.backtracking import count_solutions
from core.common import Puzzle, from_text, load_puzzle
from core.puzzles import PUZZLES


def main():
    parser = argparse.ArgumentParser(description="Count how many solutions each sample puzzle (or a puzzle file) has.")
    parser.add_argument("--sizes", nargs="+", type=int, default=[4, 5, 6, 7, 8, 9], help="sample puzzle sizes to check")
    parser.add_argument("--file", help="a puzzle in the text or JSON format of the GUI, instead of the samples")
    parser.add_argument("--limit", type=int, default=None, help="stop after this many solutions")
    parser.add_argument("--time-limit", type=float, default=600, help="seconds allowed for each puzzle")
    parser.add_argument("--show", action="store_true", help="print every solution found")
    arguments = parser.parse_args()

    if arguments.file:
        if arguments.file.lower().endswith(".json"):
            puzzle = Puzzle.from_dict(load_puzzle(arguments.file))
        else:
            with open(arguments.file, encoding="utf-8") as puzzle_file:
                puzzle = from_text(puzzle_file.read())
            puzzle.validate()
        puzzles = {os.path.basename(arguments.file): puzzle}
    else:
        puzzles = {}
        for size in arguments.sizes:
            name = f"{size}x{size}"
            if name not in PUZZLES:
                parser.error(f"there is no {name} sample puzzle")
            puzzles[name] = Puzzle.from_dict(PUZZLES[name])

    print(f"{'puzzle':<10}{'solutions':>10}{'time (s)':>11}  search")
    print("-" * 46)
    for name, puzzle in puzzles.items():
        result = count_solutions(puzzle, limit=arguments.limit, time_limit=arguments.time_limit)
        if result["complete"]:
            search = "complete"
        elif arguments.limit is not None and result["count"] >= arguments.limit:
            search = f"stopped at --limit {arguments.limit}"
        else:
            search = "stopped at the time limit (at least this many)"
        print(f"{name:<10}{result['count']:>10}{result['time']:>11.2f}  {search}")
        if arguments.show:
            for number, grid in enumerate(result["solutions"], start=1):
                print(f"  solution {number}:")
                for row in grid:
                    print("    " + " ".join(str(value) for value in row))


if __name__ == "__main__":
    main()
