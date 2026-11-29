import random
import time

from common import normalize_puzzle, fitness


def _latin_square(n):
    """Random Latin square: rows AND columns are permutations."""
    base = []
    for row in range(n):
        base.append([])
        for col in range(n):
            value = (row + col) % n + 1
            base[row].append(value)
    random.shuffle(base) 
    
    cols = list(range(n)) 
    random.shuffle(cols) 
    
    sym = list(range(1, n + 1)) 
    random.shuffle(sym) 
    
    result = []

    for row in range(n):
        new_row = []

        for col in cols:
            value = base[row][col]
            new_value = sym[value - 1]
            
            new_row.append(new_value)

        result.append(new_row)

    return result
    


def init_population(puzzle, size):
    n = int(puzzle["n"])
    population = []

    for _ in range(size):
        individual = _latin_square(n)
        population.append(individual)

    return population


def crossover(parent1, parent2):
    """Row-wise uniform crossover (children rows stay permutations)."""
    child = []
    for row in range(len(parent1)):
        if random.random() < 0.5:
            child.append(parent1[row])
        else:
            child.append(parent2[row])
    return child


def mutate(grid, rate=0.3):
    """Swap two cells inside a row; sometimes swap two columns/rows."""
    n = len(grid)
    child = [row[:] for row in grid]
    for row in range(n):
        if random.random() < rate:
            cell1, cell2 = random.sample(range(n), 2)
            child[row][cell1], child[row][cell2] = child[row][cell2], child[row][cell1]
    if random.random() < rate / 2:
        row1, row2 = random.sample(range(n), 2)
        child[row1], child[row2] = child[row2], child[row1]
    return child


def select_parent(scored, tournament_size):
    """Tournament selection: best of `tournament_size` random individuals."""
    return min(random.sample(scored, tournament_size), key=lambda item: item[0])[1]


def make_offspring(scored, tournament_size, crossover_rate, mutation_rate):
    parent1 = select_parent(scored, tournament_size)
    parent2 = select_parent(scored, tournament_size)
    if random.random() < crossover_rate:
        child = crossover(parent1, parent2)
    else:
        child = parent1
    return mutate(child, mutation_rate)


def solve(puzzle, on_step=None, time_limit=60, population_size=200,
          mutation_rate=0.3, elite=4, stall_limit=300, generations=0,
          crossover_rate=1.0, tournament_size=3):

    normalized_puzzle = normalize_puzzle(puzzle)
    population_size = max(2, population_size)
    tournament_size = max(1, min(tournament_size, population_size))
    elite = max(0, min(elite, population_size - 1))
    start = time.perf_counter()

    def score(population):
        scored = []

        for grid in population:
            grid_fitness = fitness(grid, normalized_puzzle, True)
            scored.append((grid_fitness, grid))

        scored.sort(key=lambda item: item[0])
        return scored

    scored = score(init_population(normalized_puzzle, population_size))

    best_fit = scored[0][0]
    best = [row[:] for row in scored[0][1]]

    generation = 0
    stall = 0

    while (best_fit != 0 and time.perf_counter() - start < time_limit
           and (not generations or generation < generations)):
        generation += 1

        new_pop = []

        for _, grid in scored[:elite]:
            new_pop.append(grid[:])

        while len(new_pop) < population_size:
            new_pop.append(make_offspring(scored, tournament_size, crossover_rate, mutation_rate))

        scored = score(new_pop)

        if scored[0][0] < best_fit:
            best_fit = scored[0][0]
            best = []

            for row in scored[0][1]:
                best.append(row[:])
            stall = 0
        else:
            stall += 1

        if stall_limit and stall >= stall_limit:
            fresh = init_population(normalized_puzzle, population_size - elite)

            elite_grids = []

            for _, grid in scored[:elite]:
                elite_grids.append(grid)

            elite_grids.extend(fresh)
            
            scored = score(elite_grids)

            stall = 0
            
        if on_step:
            on_step(best, generation)
            
    return {
        "grid": best,
        "solved": best_fit == 0,
        "steps": generation
    }
