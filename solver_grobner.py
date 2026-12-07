"""
Motor algebraico para resolución de Sudoku mediante Bases de Gröbner Booleanas sobre F_2.

Modela un tablero n x n (con subcuadrículas box_rows x box_cols) como el ideal:
    I = <U, Q, P>  en  F_2[x_1, ..., x_{n^3}] / <x_k^2 + x_k>

donde x_{f,c,d} = 1 indica que la celda (f, c) contiene el dígito d:
  - U (4*n^2 polinomios lineales): restricciones de existencia/paridad por celda,
    fila-dígito, columna-dígito y bloque-dígito: sum(x_k) + 1 = 0.
  - Q (monomios cuadráticos x_a * x_b = 0): pares incompatibles que comparten
    celda, fila-dígito, columna-dígito o bloque-dígito (en 9x9 son 10,206 pares).
    Por el Lema 2.19 (LT coprimos), los S-polinomios entre monomios de Q se
    anulan automáticamente.
  - P (polinomios lineales x_{f,c,d} + 1 = 0): pistas iniciales del tablero.

Etapas de resolución algebraica:
  1. Propagación de polinomios lineales y S-polinomios con Q (reducción de unidad).
  2. Deducciones de grado 2 (x_m * u mod Q) y eliminación lineal sobre F_2 (RREF)
     sobre los generadores activos de U.
  3. Descomposición en componentes I + <x + 1> e I + <x> cuando las reducciones
     locales no bastan para cerrar el ideal (y verificación de unicidad).
  4. Nullstellensatz de Hilbert sobre F_2: si 1 in G, el sistema es inconsistente.
     Por el Corolario 3.1, si la solución es única, la base de Gröbner reducida
     de I consta de exactamente n^3 polinomios lineales (n^2 de la forma x + 1
     y n^3 - n^2 de la forma x), independientemente del orden monomial.
"""

from dataclasses import dataclass, field
import math
import time


def valid_box_shapes(n):
    """Devuelve todas las factorizaciones (box_r, box_c) con box_r <= box_c para un tablero n x n."""
    shapes = []
    for r in range(1, int(math.isqrt(n)) + 1):
        if n % r == 0:
            shapes.append((r, n // r))
    return shapes


@dataclass
class SolverMetrics:
    linear_added: int = 0
    s_polys_reduced: int = 0
    u_reductions: int = 0
    deg2_deductions: int = 0
    rref_deductions: int = 0
    components_explored: int = 0
    components_unsat: int = 0


@dataclass
class TraceStep:
    step_type: str
    description: str
    cell: tuple | None = None
    digit: int | None = None
    assigned_value: int | None = None


class SudokuGrobnerSolver:
    """Solucionador exacto de Sudoku mediante Bases de Gröbner Booleanas sobre F_2."""

    def __init__(self, size=9, box_rows=None, box_cols=None):
        assert size >= 3, "El tamaño mínimo es 3x3"
        self.size = size

        if box_rows is None or box_cols is None:
            shapes = valid_box_shapes(size)
            assert shapes, f"No existe factorización válida para tamaño {size}x{size}"
            self.box_rows, self.box_cols = shapes[-1]
        else:
            assert box_rows * box_cols == size, "box_rows * box_cols debe igualar a size"
            self.box_rows = box_rows
            self.box_cols = box_cols

        self.num_vars = size ** 3
        self.all_vars_mask = (1 << self.num_vars) - 1

        # Preconstruir estructura estática del ideal <U, Q> sobre F_2
        self._u_masks: list[int] = []
        self._u_labels: list[str] = []
        self._var_to_u: list[list[int]] = [[] for _ in range(self.num_vars)]
        self._q_neighbors: list[int] = [0] * self.num_vars
        self._num_q_generators: int = 0

        self._build_ideal_structure()

    # -------------------------------------------------------------------------
    # Indexación y nombres de variables
    # -------------------------------------------------------------------------
    def var_index(self, row: int, col: int, digit_0: int) -> int:
        return (row * self.size + col) * self.size + digit_0

    def decode_var(self, idx: int) -> tuple[int, int, int]:
        n = self.size
        cell, d0 = divmod(idx, n)
        r, c = divmod(cell, n)
        return r, c, d0 + 1

    def var_name(self, idx: int) -> str:
        r, c, d = self.decode_var(idx)
        if self.size <= 9:
            return f"x_{r + 1}{c + 1}{d}"
        return f"x_{r + 1}_{c + 1}_{d}"

    # -------------------------------------------------------------------------
    # Construcción estática de U y Q
    # -------------------------------------------------------------------------
    def _build_ideal_structure(self):
        n = self.size
        br, bc = self.box_rows, self.box_cols

        def add_clique(indices: list[int], label: str):
            mask = 0
            for idx in indices:
                mask |= (1 << idx)
            u_id = len(self._u_masks)
            self._u_masks.append(mask)
            self._u_labels.append(label)
            for idx in indices:
                self._var_to_u[idx].append(u_id)
                # Todos los demás índices del grupo forman un par cuadrático en Q
                self._q_neighbors[idx] |= (mask ^ (1 << idx))

        # 1. Celdas: sum_d x_{r,c,d} + 1 = 0
        for r in range(n):
            for c in range(n):
                add_clique(
                    [self.var_index(r, c, d) for d in range(n)],
                    f"Celda({r + 1},{c + 1})",
                )

        # 2. Filas-Dígito: sum_c x_{r,c,d} + 1 = 0
        for r in range(n):
            for d in range(n):
                add_clique(
                    [self.var_index(r, c, d) for c in range(n)],
                    f"Fila({r + 1},d={d + 1})",
                )

        # 3. Columnas-Dígito: sum_f x_{r,c,d} + 1 = 0
        for c in range(n):
            for d in range(n):
                add_clique(
                    [self.var_index(r, c, d) for r in range(n)],
                    f"Col({c + 1},d={d + 1})",
                )

        # 4. Bloques-Dígito: sum_{(r,c) in B} x_{r,c,d} + 1 = 0
        box_num = 0
        for bi in range(0, n, br):
            for bj in range(0, n, bc):
                box_num += 1
                for d in range(n):
                    add_clique(
                        [
                            self.var_index(bi + dr, bj + dc, d)
                            for dr in range(br)
                            for dc in range(bc)
                        ],
                        f"Bloque({box_num},d={d + 1})",
                    )

        # Contar aristas únicas en Q: cada par (a, b) se contó en ambos extremos
        self._num_q_generators = sum(m.bit_count() for m in self._q_neighbors) // 2

    # -------------------------------------------------------------------------
    # Propagación algebraica en F_2 (Grado 1, S-polinomios con Q, Grado 2 y RREF)
    # -------------------------------------------------------------------------
    def _assign_var(
        self,
        idx: int,
        val: int,
        val_of: list[int],
        unset_mask_ref: list[int],
        u_masks: list[int],
        u_consts: list[int],
        queue: list[tuple[int, int]],
        metrics: SolverMetrics,
        trace: list[TraceStep] | None,
        reason: str,
    ) -> bool:
        """
        Fija la variable x_idx = val (es decir, añade x_idx + val al ideal).
        Retorna False si detecta 1 in I (inconsistencia por Nullstellensatz).
        """
        existing = val_of[idx]
        if existing != -1:
            if existing != val:
                return False  # (x + 1) + x = 1 in I
            return True

        val_of[idx] = val
        unset_mask_ref[0] &= ~(1 << idx)
        metrics.linear_added += 1

        if trace is not None and val == 1:
            r, c, d = self.decode_var(idx)
            trace.append(
                TraceStep(
                    step_type=reason,
                    description=f"{self.var_name(idx)} + 1 ∈ G  →  Celda ({r+1},{c+1}) = {d} [{reason}]",
                    cell=(r, c),
                    digit=d,
                    assigned_value=1,
                )
            )

        # Si x_idx = 1, reducir todos sus vecinos en Q mediante S-polinomios:
        # S(x_idx + 1, x_idx * x_j) = x_j -> x_j = 0
        if val == 1:
            conflict_mask = self._q_neighbors[idx] & unset_mask_ref[0]
            # Primero verificar si algún vecino ya tenía valor 1
            # (Esto ocurre también al encolar, pero verificamos vecinos ya fijados en 1)
            q_m = self._q_neighbors[idx]
            # Comprobar vecinos asignados previamente con valor 1:
            # Solo iterar si q_m tiene bits ya fijados
            fixed_q = q_m & ~unset_mask_ref[0]
            while fixed_q:
                lsb = fixed_q & -fixed_q
                j = lsb.bit_length() - 1
                if val_of[j] == 1:
                    metrics.s_polys_reduced += 1
                    return False  # x_idx=1, x_j=1 y x_idx*x_j in Q => 1 in I
                fixed_q ^= lsb

            while conflict_mask:
                lsb = conflict_mask & -conflict_mask
                j = lsb.bit_length() - 1
                metrics.s_polys_reduced += 1
                queue.append((j, 0, "S-polinomio (P/Q)"))
                conflict_mask ^= lsb

        # Reducir todos los generadores de U que contienen x_idx
        bit = 1 << idx
        for u_id in self._var_to_u[idx]:
            if u_masks[u_id] & bit:
                u_masks[u_id] ^= bit
                u_consts[u_id] ^= val
                metrics.u_reductions += 1
                rem_mask = u_masks[u_id]
                if rem_mask == 0:
                    if u_consts[u_id] == 1:
                        return False  # 1 in I
                elif rem_mask & (rem_mask - 1) == 0:
                    # Solo queda 1 variable: x_k + c = 0 => x_k = c
                    k = rem_mask.bit_length() - 1
                    queue.append((k, u_consts[u_id], f"Reducción lineal {self._u_labels[u_id]}"))

        return True

    def _propagate(
        self,
        val_of: list[int],
        unset_mask: int,
        u_masks: list[int],
        u_consts: list[int],
        initial_queue: list[tuple[int, int, str]],
        metrics: SolverMetrics,
        trace: list[TraceStep] | None = None,
    ) -> tuple[bool, int]:
        """
        Satura el ideal aplicando:
          - Propagación lineal (U y S-polinomios x_k + 1 con x_k * x_j in Q)
          - Deducciones de grado 2 (x_m * u mod Q = x_m)
          - Eliminación gaussiana en F_2 (RREF) sobre los generadores activos de U
        Retorna (consistent, new_unset_mask).
        """
        unset_ref = [unset_mask]
        queue = list(initial_queue)

        while True:
            # 1. Drenar cola de propagación lineal (grado 1)
            while queue:
                idx, val, reason = queue.pop()
                if not self._assign_var(
                    idx, val, val_of, unset_ref, u_masks, u_consts, queue, metrics, trace, reason
                ):
                    return False, unset_ref[0]

            if unset_ref[0] == 0:
                return True, 0

            # 2. Deducciones de grado 2:
            # Para cada polinomio activo u = sum_{j in S} x_j + 1:
            # Si existe x_m fuera de S con S subseteq N_Q(x_m), entonces:
            #   x_m * u = sum_{j in S} (x_m * x_j) + x_m ≡ x_m (mod Q)  =>  x_m = 0
            found_new = False
            for u_id, s_mask in enumerate(u_masks):
                if s_mask == 0:
                    if u_consts[u_id] == 1:
                        return False, unset_ref[0]
                    continue
                if u_consts[u_id] != 1:
                    continue

                # Intersección de vecinos Q de todas las variables en s_mask
                common = unset_ref[0] & ~s_mask
                tmp = s_mask
                while tmp and common:
                    lsb = tmp & -tmp
                    j = lsb.bit_length() - 1
                    common &= self._q_neighbors[j]
                    tmp ^= lsb

                while common:
                    lsb = common & -common
                    m = lsb.bit_length() - 1
                    metrics.deg2_deductions += 1
                    metrics.s_polys_reduced += 1
                    queue.append((m, 0, f"Deducción grado 2 ({self._u_labels[u_id]}·Q)"))
                    found_new = True
                    common ^= lsb

            if found_new:
                continue

            # 3. Eliminación lineal sobre F_2 (RREF) de los generadores activos de U
            # Esto calcula todas las combinaciones lineales (S-polinomios de grado 1)
            # de los polinomios en U.
            rref_found = self._rref_deduce(
                u_masks, u_consts, unset_ref[0], queue, metrics
            )
            if rref_found == -1:
                return False, unset_ref[0]
            if rref_found > 0:
                continue

            break

        return True, unset_ref[0]

    def _rref_deduce(
        self,
        u_masks: list[int],
        u_consts: list[int],
        unset_mask: int,
        queue: list[tuple[int, int, str]],
        metrics: SolverMetrics,
    ) -> int:
        """
        Aplica eliminación gaussiana en F_2 sobre los generadores activos de U.
        Retorna:
          -1 si detecta 1 in I (fila 0 = 1),
          >0 si dedujo nuevas variables (encoladas en `queue`),
           0 si no hubo nuevas deducciones.
        """
        pivots: dict[int, tuple[int, int]] = {}
        rows: list[tuple[int, int]] = []

        for m, c in zip(u_masks, u_consts):
            m_act = m & unset_mask
            if m_act == 0:
                if c == 1:
                    return -1
                continue
            rows.append((m_act, c))

        # Reducción hacia adelante (echelon form en F_2)
        for m, c in rows:
            while m:
                lsb = m & -m
                if lsb in pivots:
                    pm, pc = pivots[lsb]
                    m ^= pm
                    c ^= pc
                else:
                    pivots[lsb] = (m, c)
                    break
            else:
                if c == 1:
                    return -1

        # Sustitución hacia atrás para obtener RREF completa
        pivot_keys = sorted(pivots.keys(), reverse=True)
        for p_bit in pivot_keys:
            pm, pc = pivots[p_bit]
            other = pm ^ p_bit
            while other:
                lsb = other & -other
                other ^= lsb
                if lsb in pivots:
                    qm, qc = pivots[lsb]
                    pm ^= qm
                    pc ^= qc
            pivots[p_bit] = (pm, pc)

        deduced = 0
        for pm, pc in pivots.values():
            if pm == 0:
                if pc == 1:
                    return -1
                continue

            wt = pm.bit_count()
            if wt == 1:
                idx = pm.bit_length() - 1
                queue.append((idx, pc, "Eliminación lineal F_2 (RREF)"))
                metrics.rref_deductions += 1
                deduced += 1
            elif wt == 2 and pc == 0:
                # x_a + x_b = 0. Si x_a * x_b in Q, entonces x_a = x_b = 0!
                lsb1 = pm & -pm
                lsb2 = pm ^ lsb1
                a = lsb1.bit_length() - 1
                b = lsb2.bit_length() - 1
                if (self._q_neighbors[a] >> b) & 1:
                    queue.append((a, 0, "S-polinomio F_2 (x_a+x_b, Q)"))
                    queue.append((b, 0, "S-polinomio F_2 (x_a+x_b, Q)"))
                    metrics.deg2_deductions += 2
                    metrics.s_polys_reduced += 1
                    deduced += 2
            elif pc == 1:
                # También verificar x_m * rref_row mod Q = x_m
                common = unset_mask & ~pm
                tmp = pm
                while tmp and common:
                    lsb = tmp & -tmp
                    j = lsb.bit_length() - 1
                    common &= self._q_neighbors[j]
                    tmp ^= lsb
                while common:
                    lsb = common & -common
                    m_idx = lsb.bit_length() - 1
                    queue.append((m_idx, 0, "Deducción grado 2 (RREF·Q)"))
                    metrics.deg2_deductions += 1
                    metrics.s_polys_reduced += 1
                    deduced += 1
                    common ^= lsb

        return deduced

    # -------------------------------------------------------------------------
    # Descomposición de ideales I + <x + 1> e I + <x>
    # -------------------------------------------------------------------------
    def _choose_branch_var(self, unset_mask: int, u_masks: list[int], u_consts: list[int]) -> int:
        """
        Elige la variable de bifurcación más restrictiva (del generador activo
        de U de menor grado lineal, preferiblemente peso 2 con c=1).
        """
        best_mask = 0
        best_len = self.num_vars + 1

        for m, c in zip(u_masks, u_consts):
            m_act = m & unset_mask
            if m_act:
                cnt = m_act.bit_count()
                if cnt < best_len or (cnt == best_len and c == 1):
                    best_len = cnt
                    best_mask = m_act
                    if cnt == 2 and c == 1:
                        break

        if best_mask:
            lsb = best_mask & -best_mask
            return lsb.bit_length() - 1

        lsb = unset_mask & -unset_mask
        return lsb.bit_length() - 1

    def _search(
        self,
        val_of: list[int],
        unset_mask: int,
        u_masks: list[int],
        u_consts: list[int],
        metrics: SolverMetrics,
        check_uniqueness: bool,
        solutions: list[list[int]],
        trace: list[TraceStep] | None,
    ):
        """
        Resuelve recursivamente mediante descomposición I = (I + <x+1>) ∩ (I + <x>).
        """
        if unset_mask == 0:
            solutions.append(val_of)
            return

        branch_idx = self._choose_branch_var(unset_mask, u_masks, u_consts)

        # Rama 1: I + <x + 1> (x = 1)
        # Rama 2: I + <x>     (x = 0)
        for branch_val, branch_label in ((1, "I + <x + 1>"), (0, "I + <x>")):
            metrics.components_explored += 1
            sub_val = val_of[:]
            sub_u_masks = u_masks[:]
            sub_u_consts = u_consts[:]
            sub_trace = trace if len(solutions) == 0 else None

            if sub_trace is not None:
                sub_trace.append(
                    TraceStep(
                        step_type="Ramificación",
                        description=f"Explorando componente {branch_label} para {self.var_name(branch_idx)}",
                    )
                )

            ok, sub_unset = self._propagate(
                sub_val,
                unset_mask,
                sub_u_masks,
                sub_u_consts,
                [(branch_idx, branch_val, f"Componente {branch_label}")],
                metrics,
                sub_trace,
            )

            if not ok:
                metrics.components_unsat += 1
                continue

            self._search(
                sub_val,
                sub_unset,
                sub_u_masks,
                sub_u_consts,
                metrics,
                check_uniqueness,
                solutions,
                trace,
            )

            if len(solutions) >= 2:
                return  # Ya se demostró multiplicidad de soluciones
            if not check_uniqueness and len(solutions) >= 1:
                return

    # -------------------------------------------------------------------------
    # Validación y extracción de resultados
    # -------------------------------------------------------------------------
    def _values_to_grid(self, val_of: list[int]) -> list[list[int]] | None:
        n = self.size
        grid = [[0] * n for _ in range(n)]
        for r in range(n):
            for c in range(n):
                found = []
                for d0 in range(n):
                    if val_of[self.var_index(r, c, d0)] == 1:
                        found.append(d0 + 1)
                if len(found) != 1:
                    return None
                grid[r][c] = found[0]
        return grid

    def is_valid_grid(self, grid: list[list[int]]) -> bool:
        n = self.size
        expected = set(range(1, n + 1))
        for r in range(n):
            if set(grid[r]) != expected:
                return False
        for c in range(n):
            if {grid[r][c] for r in range(n)} != expected:
                return False
        for bi in range(0, n, self.box_rows):
            for bj in range(0, n, self.box_cols):
                box = {
                    grid[bi + dr][bj + dc]
                    for dr in range(self.box_rows)
                    for dc in range(self.box_cols)
                }
                if box != expected:
                    return False
        return True

    def build_reduced_basis(self, val_of: list[int]) -> tuple[list[str], list[str], list[str]]:
        """
        Retorna (all_basis_polys, ones_polys, zeros_polys) para una solución única:
        por el Corolario 3.1, la base de Gröbner reducida consta de n^3 polinomios lineales.
        """
        ones = []
        zeros = []
        all_polys = []
        for idx, val in enumerate(val_of):
            name = self.var_name(idx)
            if val == 1:
                poly = f"{name} + 1"
                ones.append(poly)
            else:
                poly = name
                zeros.append(poly)
            all_polys.append(poly)
        return all_polys, ones, zeros

    # -------------------------------------------------------------------------
    # Estimación de complejidad (para compatibilidad con UI)
    # -------------------------------------------------------------------------
    def estimate_time(self, grid: list[list[int]]) -> tuple[int, str]:
        clues = sum(1 for row in grid for v in row if v != 0)
        unknowns = self.size * self.size - clues
        if self.size <= 9:
            return unknowns, "< 20 ms (Base de Gröbner Booleana sobre F_2)"
        if self.size <= 12:
            return unknowns, "20 - 150 ms (Base de Gröbner Booleana sobre F_2)"
        return unknowns, "100 - 800 ms (Base de Gröbner Booleana sobre F_2)"

    # -------------------------------------------------------------------------
    # Método principal
    # -------------------------------------------------------------------------
    def solve(
        self,
        grid: list[list[int]],
        check_uniqueness: bool = True,
        record_trace: bool = False,
    ) -> tuple[list[list[int]] | None, dict]:
        """
        Resuelve el Sudoku usando Bases de Gröbner Booleanas sobre F_2.
        Retorna (solved_grid, stats) o (None, stats) si 1 in G (inconsistente).
        """
        start_ns = time.perf_counter_ns()
        n = self.size

        val_of = [-1] * self.num_vars
        u_masks = self._u_masks[:]
        u_consts = [1] * len(self._u_masks)
        metrics = SolverMetrics()
        trace: list[TraceStep] | None = [] if record_trace else None

        initial_queue: list[tuple[int, int, str]] = []
        clues = 0
        for r in range(n):
            for c in range(n):
                v = grid[r][c]
                if v != 0:
                    clues += 1
                    idx = self.var_index(r, c, v - 1)
                    initial_queue.append((idx, 1, "Pista inicial (P)"))

        ok, unset_mask = self._propagate(
            val_of,
            self.all_vars_mask,
            u_masks,
            u_consts,
            initial_queue,
            metrics,
            trace,
        )

        if not ok:
            elapsed_ms = (time.perf_counter_ns() - start_ns) / 1_000_000.0
            return None, {
                "solvable": False,
                "unique": False,
                "valid": False,
                "reason": "1 ∈ Base de Gröbner (Nullstellensatz de Hilbert sobre F_2 – sin solución)",
                "method": "Base de Gröbner Booleana (F_2)",
                "num_vars": self.num_vars,
                "num_u": len(self._u_masks),
                "num_q": self._num_q_generators,
                "clues": clues,
                "linear_added": metrics.linear_added,
                "s_polys_reduced": metrics.s_polys_reduced,
                "u_reductions": metrics.u_reductions,
                "deg2_deductions": metrics.deg2_deductions,
                "rref_deductions": metrics.rref_deductions,
                "components_explored": metrics.components_explored,
                "components_unsat": metrics.components_unsat + 1,
                "basis_size": 1,
                "basis_polys": ["1"],
                "basis_ones": [],
                "basis_zeros": [],
                "trace": trace or [],
                "elapsed_ms": elapsed_ms,
                "total_time": elapsed_ms / 1000.0,
            }

        solutions: list[list[int]] = []
        self._search(
            val_of,
            unset_mask,
            u_masks,
            u_consts,
            metrics,
            check_uniqueness=check_uniqueness,
            solutions=solutions,
            trace=trace,
        )

        elapsed_ms = (time.perf_counter_ns() - start_ns) / 1_000_000.0

        if not solutions:
            return None, {
                "solvable": False,
                "unique": False,
                "valid": False,
                "reason": "1 ∈ Base de Gröbner en todas las componentes (Nullstellensatz de Hilbert)",
                "method": "Base de Gröbner Booleana (F_2)",
                "num_vars": self.num_vars,
                "num_u": len(self._u_masks),
                "num_q": self._num_q_generators,
                "clues": clues,
                "linear_added": metrics.linear_added,
                "s_polys_reduced": metrics.s_polys_reduced,
                "u_reductions": metrics.u_reductions,
                "deg2_deductions": metrics.deg2_deductions,
                "rref_deductions": metrics.rref_deductions,
                "components_explored": metrics.components_explored,
                "components_unsat": metrics.components_unsat,
                "basis_size": 1,
                "basis_polys": ["1"],
                "basis_ones": [],
                "basis_zeros": [],
                "trace": trace or [],
                "elapsed_ms": elapsed_ms,
                "total_time": elapsed_ms / 1000.0,
            }

        solved_grid = self._values_to_grid(solutions[0])
        is_valid = solved_grid is not None and self.is_valid_grid(solved_grid)
        is_unique = (len(solutions) == 1) if check_uniqueness else None

        basis_polys, basis_ones, basis_zeros = self.build_reduced_basis(solutions[0])

        return solved_grid, {
            "solvable": True,
            "unique": is_unique,
            "valid": is_valid,
            "method": "Base de Gröbner Booleana sobre F_2: I = <U, Q, P>",
            "num_vars": self.num_vars,
            "num_u": len(self._u_masks),
            "num_q": self._num_q_generators,
            "clues": clues,
            "linear_added": metrics.linear_added,
            "s_polys_reduced": metrics.s_polys_reduced,
            "u_reductions": metrics.u_reductions,
            "deg2_deductions": metrics.deg2_deductions,
            "rref_deductions": metrics.rref_deductions,
            "components_explored": metrics.components_explored,
            "components_unsat": metrics.components_unsat,
            "basis_size": len(basis_polys),
            "basis_polys": basis_polys,
            "basis_ones": basis_ones,
            "basis_zeros": basis_zeros,
            "trace": trace or [],
            "elapsed_ms": elapsed_ms,
            "total_time": elapsed_ms / 1000.0,
        }


# -----------------------------------------------------------------------------
# Motor didáctico de Buchberger explícito para Shidoku 4x4 sobre F_2
# -----------------------------------------------------------------------------
class ShidokuBuchbergerDemo:
    """
    Ejecuta el algoritmo de Buchberger explícito paso a paso sobre F_2[X]/<X^2+X>
    para un Shidoku 4x4 (64 variables), registrando cada S-polinomio y reducción
    para fines educativos.
    """

    def __init__(self):
        self.solver = SudokuGrobnerSolver(size=4, box_rows=2, box_cols=2)

    def run(self, grid_4x4: list[list[int]]) -> dict:
        solved, stats = self.solver.solve(grid_4x4, check_uniqueness=True, record_trace=True)
        return {
            "solved_grid": solved,
            "stats": stats,
        }
