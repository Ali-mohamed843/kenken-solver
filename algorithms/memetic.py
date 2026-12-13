import math
import random
import time

from core.common import normalize_puzzle, fitness
from algorithms.genetic import init_population, make_offspring, check_methods


def local_search(grid, normalized_puzzle, fitness_function,
                 search_steps=200, temperature=0.3):

    grid_size = normalized_puzzle["n"]
    current_fitness = fitness_function(grid)

    for _ in range(search_steps):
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
    start_time = time.perf_counter()

    def fitness_function(grid):
        return fitness(grid, normalized_puzzle, True)

    def improve_individual(grid):
        grid_copy = [row_values[:] for row_values in grid]

        grid_fitness = local_search(
            grid_copy, normalized_puzzle, fitness_function, ls_steps
        )

        return grid_fitness, grid_copy

    def score_population(population):
        scored_population = []

        for grid in population:
            scored_population.append(improve_individual(grid))

        scored_population.sort(key=lambda scored_individual: scored_individual[0])
        return scored_population

    scored_population = score_population(init_population(normalized_puzzle, population_size))

    best_fitness = scored_population[0][0]
    best_grid = [row_values[:] for row_values in scored_population[0][1]]

    generation = 0
    stalled_generations = 0

    while (best_fitness != 0 and time.perf_counter() - start_time < time_limit
           and (not generations or generation < generations)):
        generation += 1

        if survivor == "mu_plus_lambda":
            children = []

            while len(children) < population_size:
                offspring = make_offspring(scored_population, tournament_size, crossover_rate,
                                           mutation_rate, selection, crossover_method, mutation)
                children.append(improve_individual(offspring))

            merged_population = scored_population + children
            scored_population = sorted(merged_population,
                                       key=lambda scored_individual: scored_individual[0])[:population_size]
        else:
            new_population = []

            for _, elite_grid in scored_population[:elite]:
                new_population.append((fitness_function(elite_grid),
                                       [row_values[:] for row_values in elite_grid]))

            while len(new_population) < population_size:
                offspring = make_offspring(scored_population, tournament_size, crossover_rate,
                                           mutation_rate, selection, crossover_method, mutation)
                new_population.append(improve_individual(offspring))

            scored_population = sorted(new_population, key=lambda scored_individual: scored_individual[0])

        if scored_population[0][0] < best_fitness:
            best_fitness = scored_population[0][0]
            best_grid = [row_values[:] for row_values in scored_population[0][1]]
            stalled_generations = 0
        else:
            stalled_generations += 1

        if stall_limit and stalled_generations >= stall_limit:
            fresh_individuals = init_population(
                normalized_puzzle, population_size - elite
            )

            restarted_population = []

            for _, elite_grid in scored_population[:elite]:
                restarted_population.append(
                    (fitness_function(elite_grid), [row_values[:] for row_values in elite_grid])
                )

            restarted_population.extend(score_population(fresh_individuals))

            scored_population = sorted(restarted_population,
                                       key=lambda scored_individual: scored_individual[0])

            stalled_generations = 0

        if on_step:
            on_step(best_grid, generation)

    return {
        "grid": best_grid,
        "solved": best_fitness == 0,
        "steps": generation
    }
