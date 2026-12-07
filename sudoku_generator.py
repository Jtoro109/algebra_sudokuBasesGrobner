"""
Generador de Sudokus válidos y aleatorios para cualquier tamaño n×n
(con soporte para formas de subcuadrícula box_r × box_c arbitrarias)
y colección de puzzles clásicos y famosos para demostración algebraica.
"""

import random
from solver_grobner import SudokuGrobnerSolver, valid_box_shapes


# Colección de ejemplos 9x9 (famosos, difíciles, mínimo, múltiples e inconsistentes)
FAMOUS_PUZZLES_9X9 = {
    "Arto Inkala (2012) · El más difícil": [
        [8, 0, 0, 0, 0, 0, 0, 0, 0],
        [0, 0, 3, 6, 0, 0, 0, 0, 0],
        [0, 7, 0, 0, 9, 0, 2, 0, 0],
        [0, 5, 0, 0, 0, 7, 0, 0, 0],
        [0, 0, 0, 0, 4, 5, 7, 0, 0],
        [0, 0, 0, 1, 0, 0, 0, 3, 0],
        [0, 0, 1, 0, 0, 0, 0, 6, 8],
        [0, 0, 8, 5, 0, 0, 0, 1, 0],
        [0, 9, 0, 0, 0, 0, 4, 0, 0],
    ],
    "AI Escargot (2006)": [
        [1, 0, 0, 0, 0, 7, 0, 9, 0],
        [0, 3, 0, 0, 2, 0, 0, 0, 8],
        [0, 0, 9, 6, 0, 0, 5, 0, 0],
        [0, 0, 5, 3, 0, 0, 9, 0, 0],
        [0, 1, 0, 0, 8, 0, 0, 0, 2],
        [6, 0, 0, 0, 0, 4, 0, 0, 0],
        [3, 0, 0, 0, 0, 0, 0, 1, 0],
        [0, 4, 0, 0, 0, 0, 0, 0, 7],
        [0, 0, 7, 0, 0, 0, 3, 0, 0],
    ],
    "Mínimo (17 pistas)": [
        [0, 0, 0, 0, 0, 0, 0, 1, 0],
        [4, 0, 0, 0, 0, 0, 0, 0, 0],
        [0, 2, 0, 0, 0, 0, 0, 0, 0],
        [0, 0, 0, 0, 5, 0, 4, 0, 7],
        [0, 0, 8, 0, 0, 0, 3, 0, 0],
        [0, 0, 1, 0, 9, 0, 0, 0, 0],
        [3, 0, 0, 4, 0, 0, 2, 0, 0],
        [0, 5, 0, 1, 0, 0, 0, 0, 0],
        [0, 0, 0, 8, 0, 6, 0, 0, 0],
    ],
    "Clásico (24 pistas · 0 ramas)": [
        [0, 0, 0, 0, 0, 0, 6, 8, 0],
        [0, 0, 0, 0, 7, 3, 0, 0, 9],
        [3, 0, 9, 0, 0, 0, 0, 4, 5],
        [4, 9, 0, 0, 0, 0, 0, 0, 0],
        [8, 0, 3, 0, 5, 0, 9, 0, 2],
        [0, 0, 0, 0, 0, 0, 0, 3, 6],
        [9, 6, 0, 0, 0, 0, 3, 0, 8],
        [7, 0, 0, 6, 8, 0, 0, 0, 0],
        [0, 2, 8, 0, 0, 0, 0, 0, 0],
    ],
    "Fácil (36 pistas)": [
        [5, 3, 0, 0, 7, 0, 0, 0, 0],
        [6, 0, 0, 1, 9, 5, 0, 0, 0],
        [0, 9, 8, 0, 0, 0, 0, 6, 0],
        [8, 0, 0, 0, 6, 0, 0, 0, 3],
        [4, 0, 0, 8, 0, 3, 0, 0, 1],
        [7, 0, 0, 0, 2, 0, 0, 0, 6],
        [0, 6, 0, 0, 0, 0, 2, 8, 0],
        [0, 0, 0, 4, 1, 9, 0, 0, 5],
        [0, 0, 0, 0, 8, 0, 0, 7, 9],
    ],
    "Inconsistente (1 ∈ G · sin solución)": [
        [5, 3, 0, 0, 7, 0, 0, 0, 0],
        [6, 0, 0, 1, 9, 5, 0, 0, 0],
        [0, 9, 8, 0, 0, 0, 0, 6, 0],
        [8, 0, 0, 0, 6, 0, 0, 0, 3],
        [4, 0, 0, 8, 0, 3, 0, 0, 1],
        [7, 0, 0, 0, 2, 0, 0, 0, 6],
        [0, 6, 0, 0, 0, 0, 2, 8, 0],
        [0, 0, 0, 4, 1, 9, 0, 0, 5],
        [0, 0, 0, 0, 8, 0, 0, 7, 8],
    ],
    "Múltiples soluciones (subdeterminado)": [
        [5, 3, 0, 0, 7, 0, 0, 0, 0],
        [6, 0, 0, 1, 9, 5, 0, 0, 0],
        [0, 9, 8, 0, 0, 0, 0, 6, 0],
        [8, 0, 0, 0, 6, 0, 0, 0, 3],
        [4, 0, 0, 8, 0, 3, 0, 0, 1],
        [7, 0, 0, 0, 2, 0, 0, 0, 6],
        [0, 6, 0, 0, 0, 0, 0, 0, 0],
        [0, 0, 0, 4, 1, 9, 0, 0, 0],
        [0, 0, 0, 0, 8, 0, 0, 0, 0],
    ],
}

SHIDOKU_4X4_EXAMPLES = {
    "Shidoku 4×4 · Estándar (4 pistas)": [
        [0, 0, 4, 0],
        [2, 0, 0, 0],
        [0, 0, 0, 3],
        [0, 1, 0, 0],
    ],
    "Shidoku 4×4 · Fácil (6 pistas)": [
        [1, 0, 0, 4],
        [0, 4, 1, 0],
        [0, 1, 0, 0],
        [4, 0, 2, 0],
    ],
    "Shidoku 4×4 · Inconsistente (1 ∈ G)": [
        [1, 2, 0, 0],
        [0, 0, 3, 4],
        [0, 0, 4, 0],
        [0, 0, 0, 0],
    ],
}


class SudokuGenerator:
    @classmethod
    def _generate_full_board(cls, size: int, box_r: int, box_c: int) -> list[list[int]]:
        """
        Genera un tablero válido n×n al instante para cualquier tamaño factorizable:
        parte de la construcción modular canónica y aplica permutaciones aleatorias
        de dígitos, filas dentro de bandas, columnas dentro de bloques, bandas y pilas.
        """
        digits = list(range(1, size + 1))
        random.shuffle(digits)

        # Orden aleatorio de bandas de filas (cada banda tiene box_r filas)
        num_row_bands = size // box_r
        row_bands = list(range(num_row_bands))
        random.shuffle(row_bands)
        row_perm = []
        for b in row_bands:
            inner = list(range(b * box_r, (b + 1) * box_r))
            random.shuffle(inner)
            row_perm.extend(inner)

        # Orden aleatorio de pilas de columnas (cada pila tiene box_c columnas)
        num_col_stacks = size // box_c
        col_stacks = list(range(num_col_stacks))
        random.shuffle(col_stacks)
        col_perm = []
        for s in col_stacks:
            inner = list(range(s * box_c, (s + 1) * box_c))
            random.shuffle(inner)
            col_perm.extend(inner)

        grid = []
        for r in row_perm:
            row = []
            for c in col_perm:
                base_val = ((r % box_r) * box_c + (r // box_r) + c) % size
                row.append(digits[base_val])
            grid.append(row)

        if box_r == box_c and random.random() < 0.5:
            grid = [[grid[c][r] for c in range(size)] for r in range(size)]

        return grid

    @classmethod
    def generate_puzzle(
        cls,
        size: int = 9,
        box_r: int | None = None,
        box_c: int | None = None,
        clues_ratio: float = 0.40,
        ensure_unique: bool = True,
    ) -> list[list[int]]:
        shapes = valid_box_shapes(size)
        if box_r is None or box_c is None:
            box_r, box_c = shapes[-1]

        full_board = cls._generate_full_board(size, box_r, box_c)
        puzzle = [row[:] for row in full_board]

        total_cells = size * size
        min_clues = max(size, int(total_cells * 0.22))
        target_clues = max(min_clues, min(total_cells - 1, int(total_cells * clues_ratio)))

        positions = [(i, j) for i in range(size) for j in range(size)]
        random.shuffle(positions)

        if ensure_unique and size <= 12:
            solver = SudokuGrobnerSolver(size=size, box_rows=box_r, box_cols=box_c)
            current_clues = total_cells
            for i, j in positions:
                if current_clues <= target_clues:
                    break
                backup = puzzle[i][j]
                puzzle[i][j] = 0
                _, stats = solver.solve(puzzle, check_uniqueness=True)
                if stats.get("unique"):
                    current_clues -= 1
                else:
                    puzzle[i][j] = backup
        else:
            cells_to_remove = total_cells - target_clues
            for i, j in positions[:cells_to_remove]:
                puzzle[i][j] = 0

        return puzzle
