
from common import Puzzle, Cage
from backtracking import solve


# 1. Create a complete 4x4 KenKen puzzle
cages = [
    Cage([(0, 0), (0, 1)], "+", 3),
    Cage([(0, 2), (0, 3)], "-", 1),
    Cage([(1, 0), (1, 1)], "+", 7),
    Cage([(1, 2), (1, 3)], "-", 1),
    Cage([(2, 0), (2, 1)], "+", 3),
    Cage([(2, 2), (2, 3)], "-", 1),
    Cage([(3, 0), (3, 1)], "+", 7),
    Cage([(3, 2), (3, 3)], "-", 1)
]

puzzle = Puzzle(4, cages)


# 2. Run Backtracking
answer = solve(puzzle)


# 3. Display the result
print("\n========== BACKTRACKING RESULT ==========")

print("\nSolved:", answer["solved"])

print("\nFinal Grid:")
for row in answer["grid"]:
    print(row)

print("\nCost:", answer["cost"])
print("Steps:", answer["steps"])
print("Work:", answer["work"])
print("Time:", answer["time"])
print("Note:", answer["note"])

print("\n=========================================")
