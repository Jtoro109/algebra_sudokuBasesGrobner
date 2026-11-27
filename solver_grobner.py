"""
Motor algebraico para resolución de Sudoku mediante Bases de Gröbner.
Optimizado en tres etapas algebraicamente rigurosas:

  1. Reducción lineal iterativa (Ideal Cociente): para cada grupo (fila/columna/bloque)
     con n-1 valores conocidos, la celda restante queda determinada por la restricción
     de suma lineal. Se repite hasta que no queden nuevas celdas despejadas.
     Esto es equivalente a calcular el ideal de eliminación en el subconjunto lineal.

  2. Base de Gröbner (Buchberger con orden lex) solo sobre las celdas que no pudieron
     despejarse en la etapa 1 (celdas genuinamente no-lineales).

  3. Verificación por Nullstellensatz de Hilbert: si 1 ∈ Base(G), el Sudoku
     es inconsistente (sin solución).
"""

import time
import math
import sympy as sp
from sympy.polys import groebner


def valid_box_shapes(n):
    """Devuelve todas las factorizaciones (box_r, box_c) con box_r <= box_c para un tablero n x n."""
    shapes = []
    for r in range(1, int(math.isqrt(n)) + 1):
        if n % r == 0:
            c = n // r
            shapes.append((r, c))
    return shapes


class SudokuGrobnerSolver:
    def __init__(self, size=4, box_rows=None, box_cols=None):
        """
        size: tamaño del tablero (n x n). Puede ser cualquier n ≥ 3 cuya
              área sea factorizable en un rectángulo entero (ej: 4, 6, 9, 12, 16…).
        box_rows, box_cols: forma de la subcuadrícula. Si no se especifican,
                            se toma la factorización más cuadrada disponible.
        """
        assert size >= 3, "El tamaño mínimo es 3x3"
        self.size = size

        if box_rows is None or box_cols is None:
            shapes = valid_box_shapes(size)
            assert shapes, f"No existe factorización válida para tamaño {size}x{size}"
            # Tomar la más cuadrada (la última de la lista, con box_r más grande)
            self.box_rows, self.box_cols = shapes[-1]
        else:
            self.box_rows = box_rows
            self.box_cols = box_cols

    # -------------------------------------------------------------------------
    # Etapa 1: Reducción lineal iterativa (Ideal Cociente lineal)
    # -------------------------------------------------------------------------
    def _linear_reduce(self, grid):
        """
        Aplica reducción lineal iterativa hasta un punto fijo.
        Para cada grupo de n celdas con n-1 valores conocidos, la celda vacía
        queda determinada por la restricción: sum(celdas) == sum(1..n).
        Retorna el grid parcialmente o totalmente completado y el número de
        iteraciones realizadas.
        """
        n = self.size
        target_sum = sum(range(1, n + 1))
        changed = True
        iterations = 0

        while changed:
            changed = False
            iterations += 1
            groups = self._get_all_groups()

            for group_indices in groups:
                vals = [grid[i][j] for i, j in group_indices]
                unknowns = [(i, j) for (i, j), v in zip(group_indices, vals) if v == 0]
                knowns = [v for v in vals if v != 0]

                if len(unknowns) == 1:
                    i, j = unknowns[0]
                    val = target_sum - sum(knowns)
                    if 1 <= val <= n:
                        grid[i][j] = val
                        changed = True

        return grid, iterations

    def _get_all_groups(self):
        """Devuelve todos los grupos (fila, columna, bloque) como listas de índices."""
        n = self.size
        groups = []
        for i in range(n):
            groups.append([(i, j) for j in range(n)])
        for j in range(n):
            groups.append([(i, j) for i in range(n)])
        for bi in range(0, n, self.box_rows):
            for bj in range(0, n, self.box_cols):
                groups.append([
                    (bi + r, bj + c)
                    for r in range(self.box_rows)
                    for c in range(self.box_cols)
                ])
        return groups

    # -------------------------------------------------------------------------
    # Etapa 2: Construcción del ideal y Bases de Gröbner
    # -------------------------------------------------------------------------
    def _cell_polynomial(self, var):
        """(var - 1)(var - 2)...(var - n) == 0"""
        poly = sp.Integer(1)
        for val in range(1, self.size + 1):
            poly *= (var - val)
        return poly

    def _distinct_polys(self, group_elements):
        """
        Sumas de potencias: sum(elem^k) == sum(v^k, v=1..n), para k=1..n.
        Los elementos pueden ser símbolos o enteros.
        """
        n = self.size
        polys = []
        for k in range(1, n + 1):
            target = sum(v**k for v in range(1, n + 1))
            psum = sum(e**k for e in group_elements)
            diff = sp.expand(psum - target)
            if diff.free_symbols:
                polys.append(diff)
            elif diff != 0:
                polys.append(sp.Integer(1))  # Inconsistencia detectada
        return polys

    # -------------------------------------------------------------------------
    # Estimación de tiempo
    # -------------------------------------------------------------------------
    def estimate_time(self, grid):
        """
        Estima el tiempo de cómputo de la Base de Gröbner basado en el número
        de incógnitas reales (después de reducción lineal).
        """
        import copy
        test_grid = copy.deepcopy(grid)
        test_grid, _ = self._linear_reduce(test_grid)
        unknowns_after = sum(1 for i in range(self.size) for j in range(self.size) if test_grid[i][j] == 0)

        # Tiempos de referencia empíricos aproximados en SymPy:
        # 0 variables -> 0s, 1-3 vars -> <1s, 4-8 vars -> 1-5s,
        # 9-15 vars -> 5-60s, 16-25 vars -> 60-600s, >25 vars -> horas
        if unknowns_after == 0:
            est = "< 1 segundo (solo reducción lineal)"
        elif unknowns_after <= 3:
            est = "1 - 5 segundos"
        elif unknowns_after <= 8:
            est = "5 - 30 segundos"
        elif unknowns_after <= 15:
            est = "30 segundos - 3 minutos"
        elif unknowns_after <= 25:
            est = "3 - 20 minutos"
        else:
            est = f"Puede tardar horas ({unknowns_after} incógnitas restantes – considera simplificar)"

        return unknowns_after, est

    # -------------------------------------------------------------------------
    # Método principal
    # -------------------------------------------------------------------------
    def solve(self, grid):
        """
        Resuelve el Sudoku usando:
          1. Reducción lineal iterativa.
          2. Base de Gröbner sobre incógnitas restantes.

        Retorna (solved_grid, stats) o (None, stats) si es inconsistente.
        """
        import copy
        start_time = time.time()
        working_grid = copy.deepcopy(grid)

        # --- Etapa 1: Reducción lineal iterativa ---
        working_grid, linear_iters = self._linear_reduce(working_grid)
        linear_time = time.time() - start_time

        initial_clues = sum(1 for i in range(self.size) for j in range(self.size) if grid[i][j] != 0)
        after_linear = sum(1 for i in range(self.size) for j in range(self.size) if working_grid[i][j] != 0)
        cells_solved_linear = after_linear - initial_clues

        # Revisar si ya está resuelto
        unknowns = [(i, j) for i in range(self.size) for j in range(self.size) if working_grid[i][j] == 0]

        if not unknowns:
            total_time = time.time() - start_time
            return working_grid, {
                "solvable": True,
                "method": "Reducción lineal iterativa (Ideal Cociente)",
                "linear_iterations": linear_iters,
                "cells_solved_linear": cells_solved_linear,
                "unknown_vars_grobner": 0,
                "total_polynomials": 0,
                "basis_size": 0,
                "clues": initial_clues,
                "linear_time": linear_time,
                "grobner_time": 0.0,
                "total_time": total_time
            }

        # --- Etapa 2: Base de Gröbner para las incógnitas restantes ---
        var_map = {}
        unknown_syms = []
        for i in range(self.size):
            for j in range(self.size):
                if working_grid[i][j] == 0:
                    sym = sp.Symbol(f"x_{i}_{j}")
                    var_map[(i, j)] = sym
                    unknown_syms.append(sym)
                else:
                    var_map[(i, j)] = sp.Integer(working_grid[i][j])

        ideal_generators = []

        # Dominio de cada variable libre
        for sym in unknown_syms:
            ideal_generators.append(self._cell_polynomial(sym))

        # Restricciones de filas, columnas y bloques
        for group_indices in self._get_all_groups():
            elems = [var_map[(i, j)] for i, j in group_indices]
            ideal_generators.extend(self._distinct_polys(elems))

        ideal_generators = [p for p in ideal_generators if p != 0]

        grobner_start = time.time()
        gb = groebner(ideal_generators, unknown_syms, order='lex')
        grobner_time = time.time() - grobner_start
        total_time = time.time() - start_time

        if 1 in gb:
            return None, {
                "solvable": False,
                "reason": "1 ∈ Base de Gröbner (Nullstellensatz de Hilbert – sin solución)",
                "method": "Base de Gröbner",
                "unknown_vars_grobner": len(unknown_syms),
                "total_polynomials": len(ideal_generators),
                "linear_time": linear_time,
                "grobner_time": grobner_time,
                "total_time": total_time
            }

        # ----------------------------------------------------------------
        # Extracción de soluciones por back-substitution (sustitución hacia atrás).
        #
        # La Base de Gröbner en orden lex produce un sistema TRIANGULAR:
        # el último polinomio depende solo de la última variable → lo resolvemos.
        # Luego sustituimos ese valor en todos los demás polinomios y repetimos.
        # Esto es equivalente al paso de "back-substitution" en eliminación gaussiana
        # pero para polinomios.
        # ----------------------------------------------------------------
        solved_grid = copy.deepcopy(working_grid)
        assigned = {}  # sym -> int

        # Iteramos hasta que no podamos asignar más variables
        gb_polys = list(gb)
        progress = True
        while progress and len(assigned) < len(unknown_syms):
            progress = False
            remaining_polys = []

            for poly in gb_polys:
                # Sustituir todos los valores ya asignados en este polinomio
                p_sub = poly.subs(assigned) if assigned else poly
                p_sub = sp.expand(p_sub)

                if p_sub == 0:
                    continue  # Polinomio ya satisfecho

                free = p_sub.free_symbols & set(unknown_syms)

                if not free:
                    # Polinomio constante distinto de 0 → inconsistencia
                    if p_sub != 0:
                        return None, {
                            "solvable": False,
                            "reason": "Inconsistencia detectada durante back-substitution",
                            "method": "Base de Gröbner",
                            "unknown_vars_grobner": len(unknown_syms),
                            "total_polynomials": len(ideal_generators),
                            "linear_time": linear_time,
                            "grobner_time": grobner_time,
                            "total_time": time.time() - start_time
                        }
                    continue

                if len(free) == 1:
                    # Polinomio univariado → resolver directamente
                    sym = next(iter(free))
                    if sym not in assigned:
                        sols = sp.solve(p_sub, sym)
                        integer_sols = [s for s in sols if s.is_Integer and 1 <= int(s) <= self.size]
                        if len(integer_sols) == 1:
                            assigned[sym] = int(integer_sols[0])
                            progress = True
                            continue  # No agregar a remaining (ya resuelta)

                remaining_polys.append(poly)

            gb_polys = remaining_polys

        unsolved = 0
        for (i, j), elem in var_map.items():
            if isinstance(elem, sp.Symbol):
                if elem in assigned:
                    solved_grid[i][j] = assigned[elem]
                else:
                    unsolved += 1

        if unsolved > 0:
            return None, {
                "solvable": False,
                "reason": f"{unsolved} celda(s) siguen indeterminadas (múltiples soluciones)",
                "method": "Base de Gröbner",
                "unknown_vars_grobner": len(unknown_syms),
                "total_polynomials": len(ideal_generators),
                "linear_time": linear_time,
                "grobner_time": grobner_time,
                "total_time": total_time,
                "basis_size": len(gb)
            }

        return solved_grid, {
            "solvable": True,
            "method": "Reducción Lineal + Base de Gröbner Reducida",
            "linear_iterations": linear_iters,
            "cells_solved_linear": cells_solved_linear,
            "unknown_vars_grobner": len(unknown_syms),
            "total_polynomials": len(ideal_generators),
            "basis_size": len(gb),
            "clues": initial_clues,
            "linear_time": linear_time,
            "grobner_time": grobner_time,
            "total_time": total_time
        }


if __name__ == "__main__":
    print("=== Test Sudoku 4x4 ===")
    g4 = [
        [1, 0, 0, 4],
        [0, 0, 0, 0],
        [0, 0, 4, 0],
        [2, 0, 0, 1]
    ]
    s4 = SudokuGrobnerSolver(size=4)
    unknowns_left, est = s4.estimate_time(g4)
    print(f"Estimacion: {unknowns_left} incognitas para Grobner -> {est}")
    sol, stats = s4.solve(g4)
    if sol:
        print("Solución:")
        for row in sol: print(row)
        print("Stats:", {k: v for k, v in stats.items()})
    print()

    print("=== Test Sudoku 9x9 ===")
    g9 = [
        [5, 3, 0, 0, 7, 0, 0, 0, 0],
        [6, 0, 0, 1, 9, 5, 0, 0, 0],
        [0, 9, 8, 0, 0, 0, 0, 6, 0],
        [8, 0, 0, 0, 6, 0, 0, 0, 3],
        [4, 0, 0, 8, 0, 3, 0, 0, 1],
        [7, 0, 0, 0, 2, 0, 0, 0, 6],
        [0, 6, 0, 0, 0, 0, 2, 8, 0],
        [0, 0, 0, 4, 1, 9, 0, 0, 5],
        [0, 0, 0, 0, 8, 0, 0, 7, 9]
    ]
    s9 = SudokuGrobnerSolver(size=9)
    unknowns_left, est = s9.estimate_time(g9)
    print(f"Estimacion: {unknowns_left} incognitas para Grobner -> {est}")
    sol9, stats9 = s9.solve(g9)
    if sol9:
        print("Solución:")
        for row in sol9: print(row)
        print("Stats:", {k: v for k, v in stats9.items()})
    else:
        print("Error:", stats9)
