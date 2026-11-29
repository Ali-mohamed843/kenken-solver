import argparse
import csv
import statistics

import backtracking
import genetic
import memetic
from common import (run_with_metrics, fitness, normalize_puzzle, get_column_values,
                    get_cage_values, cage_is_satisfied)
from puzzles import PUZZLES

SOLVERS = {"backtracking": backtracking.solve, "genetic": genetic.solve, "memetic": memetic.solve}


def constraint_accuracy(grid, puzzle):
    normalized_puzzle = normalize_puzzle(puzzle)
    grid_size = normalized_puzzle["n"]
    all_digits = set(range(1, grid_size + 1))
    satisfied_count = 0

    try:
        for row_values in grid:
            if set(row_values) == all_digits:
                satisfied_count += 1

        for column in range(grid_size):
            if set(get_column_values(grid, column)) == all_digits:
                satisfied_count += 1

        for cage in normalized_puzzle["cages"]:
            cage_values = get_cage_values(grid, cage)
            cage_is_full = 0 not in cage_values
            if cage_is_full and cage_is_satisfied(cage_values, cage["op"], cage["target"]):
                satisfied_count += 1
    except (IndexError, TypeError):
        return 0.0

    constraint_count = 2 * grid_size + len(normalized_puzzle["cages"])
    return satisfied_count / constraint_count


def final_fitness(grid, puzzle):
    try:
        return fitness(grid, puzzle)
    except (IndexError, TypeError, ValueError):
        return float("nan")


def benchmark_one(algorithm, puzzle_name, runs, time_limit):
    puzzle = PUZZLES[puzzle_name]
    times = []
    steps = []
    accuracies = []
    fitness_scores = []
    solved_count = 0
    error_messages = []

    for _ in range(runs):
        metrics = run_with_metrics(SOLVERS[algorithm], puzzle, time_limit=time_limit)
        times.append(metrics["time"])
        steps.append(metrics["steps"])
        accuracies.append(constraint_accuracy(metrics["grid"], puzzle))
        fitness_scores.append(final_fitness(metrics["grid"], puzzle))
        if metrics["solved"]:
            solved_count += 1
        error_messages.extend(metrics["errors"])

    return {
        "puzzle": puzzle_name,
        "algorithm": algorithm,
        "runs": runs,
        "solved": solved_count,
        "success_rate": solved_count / runs,
        "avg_time": statistics.mean(times),
        "min_time": min(times),
        "avg_steps": statistics.mean(steps),
        "avg_accuracy": statistics.mean(accuracies),
        "best_accuracy": max(accuracies),
        "avg_fitness": statistics.mean(fitness_scores),
        "errors": "; ".join(error_messages),
    }


def benchmark(algorithms, sizes, runs, time_limit):
    results = []
    for size in sizes:
        puzzle_name = f"{size}x{size}"
        for algorithm in algorithms:
            result = benchmark_one(algorithm, puzzle_name, runs, time_limit)
            results.append(result)
            print_result(result)
    return results


def print_header():
    print(f"{'puzzle':<7}{'algorithm':<14}{'solved':>8}{'avg time(s)':>13}{'min time(s)':>13}"
          f"{'avg steps':>11}{'accuracy':>10}{'best acc':>10}{'fitness':>9}  errors")
    print("-" * 97)


def print_result(result):
    solved_text = f"{result['solved']:>4}/{result['runs']:<3}"
    print(f"{result['puzzle']:<7}{result['algorithm']:<14}{solved_text}"
          f"{result['avg_time']:>13.3f}{result['min_time']:>13.3f}{result['avg_steps']:>11.0f}"
          f"{result['avg_accuracy']:>10.1%}{result['best_accuracy']:>10.1%}"
          f"{result['avg_fitness']:>9.2f}  {result['errors']}")


def save_csv(results, path):
    with open(path, "w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)
    print(f"\nSaved {len(results)} rows to {path}")


def main():
    parser = argparse.ArgumentParser(description="Benchmark KenKen solvers")
    parser.add_argument("--algorithms", nargs="+", choices=SOLVERS, default=list(SOLVERS))
    parser.add_argument("--sizes", nargs="+", type=int, default=[4, 5, 6, 7, 8, 9],
                        choices=range(4, 10))
    parser.add_argument("--runs", type=int, default=1, help="runs per solver and puzzle")
    parser.add_argument("--time-limit", type=float, default=30, help="seconds per run")
    parser.add_argument("--csv", help="also write the results to this CSV file")
    arguments = parser.parse_args()

    print_header()
    results = benchmark(arguments.algorithms, arguments.sizes, arguments.runs, arguments.time_limit)
    if arguments.csv:
        save_csv(results, arguments.csv)


if __name__ == "__main__":
    main()
