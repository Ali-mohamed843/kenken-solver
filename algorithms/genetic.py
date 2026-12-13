import random
import time

from core.common import normalize_puzzle, fitness, random_latin_square


def init_population(puzzle, population_size):
    grid_size = int(puzzle["n"])
    population = []

    for _ in range(population_size):
        individual = random_latin_square(grid_size, random)
        population.append(individual)

    return population


def crossover(first_parent, second_parent):
    """Row-wise uniform crossover (children rows stay permutations)."""
    child_grid = []
    for row_index in range(len(first_parent)):
        if random.random() < 0.5:
            child_grid.append(first_parent[row_index])
        else:
            child_grid.append(second_parent[row_index])
    return child_grid


def mutate(grid, mutation_rate=0.3):
    """Swap two cells inside a row; sometimes swap two columns/rows."""
    grid_size = len(grid)
    child_grid = [row_values[:] for row_values in grid]
    for row_index in range(grid_size):
        if random.random() < mutation_rate:
            first_column, second_column = random.sample(range(grid_size), 2)
            child_grid[row_index][first_column], child_grid[row_index][second_column] = (
                child_grid[row_index][second_column],
                child_grid[row_index][first_column],
            )
    if random.random() < mutation_rate / 2:
        first_row, second_row = random.sample(range(grid_size), 2)
        child_grid[first_row], child_grid[second_row] = child_grid[second_row], child_grid[first_row]
    return child_grid


def select_parent(scored_population, tournament_size):
    """Tournament selection: best of `tournament_size` random individuals."""
    tournament = random.sample(scored_population, tournament_size)
    winner_fitness, winner_grid = min(tournament, key=lambda scored_individual: scored_individual[0])
    return winner_grid


SELECTION_METHODS = ("tournament", "roulette", "rank")
CROSSOVER_METHODS = ("row_uniform", "one_point")
MUTATION_METHODS = ("swap", "inversion", "scramble")
SURVIVOR_METHODS = ("generational", "mu_plus_lambda")


def select_roulette(scored_population):
    selection_weights = [1.0 / (1.0 + individual_fitness) for individual_fitness, _ in scored_population]
    chosen_fitness, chosen_grid = random.choices(scored_population, weights=selection_weights, k=1)[0]
    return chosen_grid


def select_rank(scored_population):
    population_size = len(scored_population)
    selection_weights = [population_size - rank_position for rank_position in range(population_size)]
    chosen_fitness, chosen_grid = random.choices(scored_population, weights=selection_weights, k=1)[0]
    return chosen_grid


def crossover_one_point(first_parent, second_parent):
    cut_row = random.randint(1, len(first_parent) - 1)
    return first_parent[:cut_row] + second_parent[cut_row:]


def _swap_two_rows(child_grid, mutation_rate):
    if random.random() < mutation_rate / 2:
        first_row, second_row = random.sample(range(len(child_grid)), 2)
        child_grid[first_row], child_grid[second_row] = child_grid[second_row], child_grid[first_row]
    return child_grid


def mutate_inversion(grid, mutation_rate=0.3):
    grid_size = len(grid)
    child_grid = [row_values[:] for row_values in grid]
    for row_index in range(grid_size):
        if random.random() < mutation_rate:
            segment_start, segment_end = sorted(random.sample(range(grid_size), 2))
            reversed_segment = child_grid[row_index][segment_start:segment_end + 1][::-1]
            child_grid[row_index][segment_start:segment_end + 1] = reversed_segment
    return _swap_two_rows(child_grid, mutation_rate)


def mutate_scramble(grid, mutation_rate=0.3):
    grid_size = len(grid)
    child_grid = [row_values[:] for row_values in grid]
    for row_index in range(grid_size):
        if random.random() < mutation_rate:
            segment_start, segment_end = sorted(random.sample(range(grid_size), 2))
            segment = child_grid[row_index][segment_start:segment_end + 1]
            random.shuffle(segment)
            child_grid[row_index][segment_start:segment_end + 1] = segment
    return _swap_two_rows(child_grid, mutation_rate)


def check_methods(selection, crossover_method, mutation, survivor):
    method_checks = (("selection", selection, SELECTION_METHODS),
                     ("crossover", crossover_method, CROSSOVER_METHODS),
                     ("mutation", mutation, MUTATION_METHODS),
                     ("survivor", survivor, SURVIVOR_METHODS))
    for setting_name, chosen_method, allowed_methods in method_checks:
        if chosen_method not in allowed_methods:
            raise ValueError(f"Unknown {setting_name} method {chosen_method!r}; "
                             f"choose one of {', '.join(allowed_methods)}.")


def make_offspring(scored_population, tournament_size, crossover_rate, mutation_rate,
                   selection="tournament", crossover_method="row_uniform", mutation="swap"):

    def pick_parent():
        if selection == "roulette":
            return select_roulette(scored_population)
        if selection == "rank":
            return select_rank(scored_population)
        return select_parent(scored_population, tournament_size)

    first_parent = pick_parent()
    second_parent = pick_parent()
    if random.random() < crossover_rate:
        if crossover_method == "one_point":
            child_grid = crossover_one_point(first_parent, second_parent)
        else:
            child_grid = crossover(first_parent, second_parent)
    else:
        child_grid = first_parent
    if mutation == "inversion":
        return mutate_inversion(child_grid, mutation_rate)
    if mutation == "scramble":
        return mutate_scramble(child_grid, mutation_rate)
    return mutate(child_grid, mutation_rate)


def solve(puzzle, on_step=None, time_limit=60, population_size=200,
          mutation_rate=0.3, elite=4, stall_limit=300, generations=0,
          crossover_rate=1.0, tournament_size=3, selection="tournament",
          crossover_method="row_uniform", mutation="swap", survivor="generational"):

    check_methods(selection, crossover_method, mutation, survivor)
    normalized_puzzle = normalize_puzzle(puzzle)
    population_size = max(2, population_size)
    tournament_size = max(1, min(tournament_size, population_size))
    elite = max(0, min(elite, population_size - 1))
    start_time = time.perf_counter()

    def score_population(population):
        scored_population = []

        for grid in population:
            grid_fitness = fitness(grid, normalized_puzzle, True)
            scored_population.append((grid_fitness, grid))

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
                children.append(make_offspring(scored_population, tournament_size, crossover_rate,
                                               mutation_rate, selection, crossover_method, mutation))

            merged_population = scored_population + score_population(children)
            merged_population.sort(key=lambda scored_individual: scored_individual[0])
            scored_population = merged_population[:population_size]
        else:
            new_population = []

            for _, elite_grid in scored_population[:elite]:
                new_population.append(elite_grid[:])

            while len(new_population) < population_size:
                new_population.append(make_offspring(scored_population, tournament_size, crossover_rate,
                                                     mutation_rate, selection, crossover_method, mutation))

            scored_population = score_population(new_population)

        if scored_population[0][0] < best_fitness:
            best_fitness = scored_population[0][0]
            best_grid = []

            for row_values in scored_population[0][1]:
                best_grid.append(row_values[:])
            stalled_generations = 0
        else:
            stalled_generations += 1

        if stall_limit and stalled_generations >= stall_limit:
            fresh_individuals = init_population(normalized_puzzle, population_size - elite)

            restarted_population = []

            for _, elite_grid in scored_population[:elite]:
                restarted_population.append(elite_grid)

            restarted_population.extend(fresh_individuals)

            scored_population = score_population(restarted_population)

            stalled_generations = 0

        if on_step:
            on_step(best_grid, generation)

    return {
        "grid": best_grid,
        "solved": best_fitness == 0,
        "steps": generation
    }
