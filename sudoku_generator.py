"""
Generador de Sudokus válidos y aleatorios para cualquier tamaño n×n.
"""

import random
import math


def valid_box_shapes(n):
    shapes = []
    for r in range(1, int(math.isqrt(n)) + 1):
        if n % r == 0:
            shapes.append((r, n // r))
    return shapes


class SudokuGenerator:
    @staticmethod
    def _is_valid(grid, r, c, val, size, box_r, box_c):
        if val in grid[r]:
            return False
        for i in range(size):
            if grid[i][c] == val:
                return False
        br = (r // box_r) * box_r
        bc = (c // box_c) * box_c
        for i in range(box_r):
            for j in range(box_c):
                if grid[br + i][bc + j] == val:
                    return False
        return True

    @classmethod
    def _generate_full_board(cls, size, box_r, box_c):
        grid = [[0] * size for _ in range(size)]

        def fill():
            for i in range(size):
                for j in range(size):
                    if grid[i][j] == 0:
                        numbers = list(range(1, size + 1))
                        random.shuffle(numbers)
                        for num in numbers:
                            if cls._is_valid(grid, i, j, num, size, box_r, box_c):
                                grid[i][j] = num
                                if fill():
                                    return True
                                grid[i][j] = 0
                        return False
            return True

        fill()
        return grid

    @classmethod
    def generate_puzzle(cls, size=9, box_r=None, box_c=None, clues_ratio=0.45):
        shapes = valid_box_shapes(size)
        if box_r is None or box_c is None:
            box_r, box_c = shapes[-1]

        full_board = cls._generate_full_board(size, box_r, box_c)
        puzzle = [row[:] for row in full_board]

        total_cells = size * size
        min_clues = max(size, int(total_cells * 0.28))
        target_clues = max(min_clues, int(total_cells * clues_ratio))
        cells_to_remove = total_cells - target_clues

        positions = [(i, j) for i in range(size) for j in range(size)]
        random.shuffle(positions)
        for i, j in positions[:cells_to_remove]:
            puzzle[i][j] = 0

        return puzzle


if __name__ == "__main__":
    for size in [4, 6, 9]:
        shapes = valid_box_shapes(size)
        br, bc = shapes[-1]
        puzzle = SudokuGenerator.generate_puzzle(size=size, box_r=br, box_c=bc)
        clues = sum(1 for row in puzzle for v in row if v != 0)
        print(f"\nPuzzle {size}x{size} (bloques {br}x{bc}) - {clues} pistas:")
        for row in puzzle:
            print(row)
