import math
import random
import time

from core.common import normalize_puzzle, fitness
from algorithms.genetic import init_population, make_offspring, check_methods


def local_search(grid, normalized_puzzle, fitness_function,
                 steps=200, temperature=0.3):

    grid_size = normalized_puzzle["n"]
    current_fitness = fitness_function(grid)

    for _ in range(steps):
        if current_fitness == 0:
            break

        row_index = random.randrange(grid_size)
        first_column, second_column = random.sample(range(grid_size), 2)

        grid[row_index][first_column], grid[row_index][second_column] = (
            grid[row_index][second_column],
            grid[row_index][first_column]
        )

        new_fitness = fitness_function(grid)

        if new_fitness <= current_fitness or random.random() < math.exp(
            (current_fitness - new_fitness) / temperature
        ):
            current_fitness = new_fitness
        else:
            grid[row_index][first_column], grid[row_index][second_column] = (
                grid[row_index][second_column],
                grid[row_index][first_column]
            )

    return current_fitness


def solve(puzzle, on_step=None, time_limit=60, population_size=20,
          mutation_rate=0.3, elite=2, ls_steps=600, stall_limit=40,
          generations=0, crossover_rate=1.0, tournament_size=3, selection="tournament",
          crossover_method="row_uniform", mutation="swap", survivor="generational"):

    check_methods(selection, crossover_method, mutation, survivor)
    normalized_puzzle = normalize_puzzle(puzzle)
    population_size = max(2, population_size)
    tournament_size = max(1, min(tournament_size, population_size))
    elite = max(0, min(elite, population_size - 1))
    start = time.perf_counter()

    def fitness_function(grid):
        return fitness(grid, normalized_puzzle, True)

    def improve_individual(grid):
        grid_copy = [row[:] for row in grid]

        grid_fitness = local_search(
            grid_copy, normalized_puzzle, fitness_function, ls_steps
        )

        return grid_fitness, grid_copy

    def score(population):
        scored = []

        for grid in population:
            scored.append(improve_individual(grid))

        scored.sort(key=lambda individual: individual[0])
        return scored

    scored = score(init_population(normalized_puzzle, population_size))

    best_fit = scored[0][0]
    best = [row[:] for row in scored[0][1]]

    generation = 0
    stall = 0

    while (best_fit != 0 and time.perf_counter() - start < time_limit
           and (not generations or generation < generations)):
        generation += 1

        if survivor == "mu_plus_lambda":
            children = []

            while len(children) < population_size:
                offspring = make_offspring(scored, tournament_size, crossover_rate, mutation_rate,
                                           selection, crossover_method, mutation)
                children.append(improve_individual(offspring))

            merged = scored + children
            scored = sorted(merged, key=lambda individual: individual[0])[:population_size]
        else:
            new_pop = []

            for _, grid in scored[:elite]:
                new_pop.append((fitness_function(grid), [row[:] for row in grid]))

            while len(new_pop) < population_size:
                offspring = make_offspring(scored, tournament_size, crossover_rate, mutation_rate,
                                           selection, crossover_method, mutation)
                new_pop.append(improve_individual(offspring))

            scored = sorted(new_pop, key=lambda individual: individual[0])

        if scored[0][0] < best_fit:
            best_fit = scored[0][0]
            best = [row[:] for row in scored[0][1]]
            stall = 0
        else:
            stall += 1

        if stall_limit and stall >= stall_limit:
            fresh = init_population(
                normalized_puzzle, population_size - elite
            )

            elite_grids = []

            for _, grid in scored[:elite]:
                elite_grids.append(
                    (fitness_function(grid), [row[:] for row in grid])
                )

            elite_grids.extend(score(fresh))

            scored = sorted(elite_grids, key=lambda individual: individual[0])

            stall = 0

        if on_step:
            on_step(best, generation)

    return {
        "grid": best,
        "solved": best_fit == 0,
        "steps": generation
    }
