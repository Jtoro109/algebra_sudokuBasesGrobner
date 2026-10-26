"""
Generador de Sudokus válidos y aleatorios (4x4 y 9x9).
Genera tableros consistentes con solución garantizada y remueve celdas según dificultad.
"""

import random


class SudokuGenerator:
    @staticmethod
    def _is_valid(grid, r, c, val, size, box_r, box_c):
        # Fila
        if val in grid[r]:
            return False
        # Columna
        for i in range(size):
            if grid[i][c] == val:
                return False
        # Bloque
        br = (r // box_r) * box_r
        bc = (c // box_c) * box_c
        for i in range(box_r):
            for j in range(box_c):
                if grid[br + i][bc + j] == val:
                    return False
        return True

    @classmethod
    def _generate_full_board(cls, size):
        box_r = 2 if size == 4 else 3
        box_c = 2 if size == 4 else 3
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
    def generate_puzzle(cls, size=4, clues_ratio=0.5):
        """
        Genera un puzzle aleatorio garantizado que proviene de un tablero completo válido.
        clues_ratio: proporción aproximada de pistas iniciales (0.4 - 0.6)
        """
        full_board = cls._generate_full_board(size)
        puzzle = [row[:] for row in full_board]

        total_cells = size * size
        target_clues = max(4 if size == 4 else 22, int(total_cells * clues_ratio))
        cells_to_remove = total_cells - target_clues

        positions = [(i, j) for i in range(size) for j in range(size)]
        random.shuffle(positions)

        for i, j in positions[:cells_to_remove]:
            puzzle[i][j] = 0

        return puzzle


if __name__ == "__main__":
    p4 = SudokuGenerator.generate_puzzle(size=4)
    print("Puzzle 4x4 generado aleatoriamente:")
    for row in p4:
        print(row)
