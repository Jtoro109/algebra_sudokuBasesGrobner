"""
Motor algebraico para resolución de Sudoku mediante Bases de Gröbner.
Soporta tanto Sudoku 4x4 (didáctico / instantáneo) como Sudoku 9x9.
"""

import time
import sympy as sp
from sympy.polys import groebner


class SudokuGrobnerSolver:
    def __init__(self, size=4):
        """
        size: tamaño del tablero (4 o 9)
        """
        assert size in (4, 9), "Por ahora soportamos tamaño 4 o 9"
        self.size = size
        self.box_rows = 2 if size == 4 else 3
        self.box_cols = 2 if size == 4 else 3
        
        # 1. Definir variables algebraicas x_{i,j}
        # Usamos orden lexicográfico estándar
        self.var_names = [f"x_{i}_{j}" for i in range(size) for j in range(size)]
        self.vars = sp.symbols(self.var_names)
        self.var_map = {(i, j): self.vars[i * size + j] for i in range(size) for j in range(size)}

    def _cell_polynomial(self, var):
        """
        Polinomio de dominio: var in {1, ..., size}
        f(var) = (var - 1) * (var - 2) * ... * (var - size) == 0
        """
        poly = 1
        for val in range(1, self.size + 1):
            poly *= (var - val)
        return poly

    def _distinct_polynomials_symmetric(self, group_vars):
        """
        En un grupo (fila, columna o bloque), los valores deben ser {1, ..., size}.
        Usando polinomios simétricos elementales o sumas de potencias:
        sum(x^k) = sum(v^k para v in 1..size), para k = 1..size.
        Esto reduce drásticamente el número de polinomios y el grado de complejidad.
        """
        n = self.size
        polys = []
        # Sumas de potencias k = 1 .. n
        for k in range(1, n + 1):
            target_sum = sum(val**k for val in range(1, n + 1))
            power_sum = sum(v**k for v in group_vars)
            polys.append(power_sum - target_sum)
        return polys

    def solve(self, grid):
        """
        grid: lista de listas de enteros de tamaño size x size (0 representa celda vacía).
        Retorna:
          - solved_grid: lista de listas con el sudoku resuelto
          - stats: diccionario con estadísticas algebraicas (tiempo, total de polinomios, etc.)
        """
        start_time = time.time()
        ideal_generators = []

        # 1. Restricciones de celda (dominio)
        for i in range(self.size):
            for j in range(self.size):
                v = self.var_map[(i, j)]
                ideal_generators.append(self._cell_polynomial(v))

        # 2. Pistas iniciales (clues)
        initial_clues_count = 0
        for i in range(self.size):
            for j in range(self.size):
                val = grid[i][j]
                if val != 0:
                    v = self.var_map[(i, j)]
                    ideal_generators.append(v - val)
                    initial_clues_count += 1

        # 3. Filas
        for i in range(self.size):
            row_vars = [self.var_map[(i, j)] for j in range(self.size)]
            ideal_generators.extend(self._distinct_polynomials_symmetric(row_vars))

        # 4. Columnas
        for j in range(self.size):
            col_vars = [self.var_map[(i, j)] for i in range(self.size)]
            ideal_generators.extend(self._distinct_polynomials_symmetric(col_vars))

        # 5. Bloques (subcuadrículas)
        for bi in range(0, self.size, self.box_rows):
            for bj in range(0, self.size, self.box_cols):
                box_vars = [
                    self.var_map[(bi + r, bj + c)]
                    for r in range(self.box_rows)
                    for c in range(self.box_cols)
                ]
                ideal_generators.extend(self._distinct_polynomials_symmetric(box_vars))

        build_time = time.time() - start_time
        grobner_start = time.time()

        # 6. Cálculo de la Base de Gröbner
        # El orden lexicográfico (lex) o eliminación diagonal permite despejar cada variable directamente
        gb = groebner(ideal_generators, self.vars, order='lex')

        grobner_time = time.time() - grobner_start
        total_time = time.time() - start_time

        # 7. Interpretar resultados
        # Si la base reducida contiene 1, el ideal no tiene solución (Inconsistente)
        if 1 in gb:
            return None, {
                "solvable": False,
                "reason": "El Sudoku es inconsistente (Base de Gröbner = {1})",
                "total_polynomials": len(ideal_generators),
                "build_time": build_time,
                "grobner_time": grobner_time,
                "total_time": total_time
            }

        solved_grid = [[0] * self.size for _ in range(self.size)]
        solved_vars = {}

        # De la base de Gröbner reducida en orden lex se extraen las soluciones directas: x_{i,j} - c == 0
        for poly in gb:
            # Si el polinomio es de la forma x_{i,j} - constante
            p = sp.Poly(poly, self.vars)
            for i in range(self.size):
                for j in range(self.size):
                    v = self.var_map[(i, j)]
                    if p.degree(v) == 1 and p.total_degree() == 1:
                        sol = sp.solve(poly, v)
                        if sol and sol[0].is_Integer:
                            solved_grid[i][j] = int(sol[0])

        return solved_grid, {
            "solvable": True,
            "total_polynomials": len(ideal_generators),
            "clues": initial_clues_count,
            "build_time": build_time,
            "grobner_time": grobner_time,
            "total_time": total_time,
            "basis_size": len(gb)
        }


if __name__ == "__main__":
    print("--- Probando Sudoku 4x4 con Bases de Gröbner ---")
    grid_4x4 = [
        [1, 0, 0, 4],
        [0, 0, 0, 0],
        [0, 0, 4, 0],
        [2, 0, 0, 1]
    ]

    solver = SudokuGrobnerSolver(size=4)
    print("Tablero inicial 4x4:")
    for row in grid_4x4:
        print(row)

    print("\nCalculando Base de Gröbner...")
    sol, stats = solver.solve(grid_4x4)

    if sol:
        print("\n¡Sudoku Resuelto Exitosamente!")
        for row in sol:
            print(row)
        print("\nEstadísticas algebraicas:")
        for k, v in stats.items():
            print(f"  - {k}: {v}")
    else:
        print("No se encontró solución:", stats)
