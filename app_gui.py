"""
Interfaz Gráfica de Escritorio para el Solucionador de Sudoku con Bases de Gröbner.
Características:
- Soporte de cualquier tamaño n×n donde n tiene factorización rectangular entera (4, 6, 9, 12, 16...).
- Generación aleatoria de puzzles válidos.
- Estimación de tiempo de cómputo antes de resolver.
- Reporte algebraico completo tras la resolución.
"""

import threading
import tkinter as tk
from tkinter import ttk, messagebox
from solver_grobner import SudokuGrobnerSolver, valid_box_shapes
from sudoku_generator import SudokuGenerator


# Tamaños disponibles con su factorización de bloque más cuadrada
SUPPORTED_SIZES = {}
for n in range(3, 17):
    shapes = valid_box_shapes(n)
    if shapes:
        br, bc = shapes[-1]
        if br >= 2 and bc >= 2:  # Solo incluir si tiene bloque real (no 1xN)
            SUPPORTED_SIZES[n] = (br, bc)

SIZE_OPTIONS = sorted(SUPPORTED_SIZES.keys())


class SudokuApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Sudoku Gröbner Solver | Álgebra Computacional")
        self.resizable(True, True)
        self.configure(bg="#0f172a")

        self.current_size = tk.IntVar(value=9)
        self.cells = {}
        self.solver = None
        self._initial_clue_positions = set()

        self._create_styles()
        self._build_ui()
        self._switch_grid_size()

    def _create_styles(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TFrame", background="#0f172a")
        style.configure("Header.TLabel",
                        background="#0f172a", foreground="#38bdf8",
                        font=("Segoe UI", 17, "bold"))
        style.configure("Sub.TLabel",
                        background="#0f172a", foreground="#94a3b8",
                        font=("Segoe UI", 9))
        style.configure("TCombobox", fieldbackground="#1e293b", foreground="#f8fafc")

    def _build_ui(self):
        # ── Header ─────────────────────────────────────────────────────────────
        hf = ttk.Frame(self)
        hf.pack(fill="x", padx=20, pady=(14, 4))
        ttk.Label(hf, text="Sudoku Gröbner Solver", style="Header.TLabel").pack()
        ttk.Label(hf,
                  text="Solución exacta mediante ideales polinomiales y Bases de Gröbner",
                  style="Sub.TLabel").pack(pady=(2, 8))

        # ── Controles superiores ────────────────────────────────────────────────
        cf = tk.Frame(self, bg="#0f172a")
        cf.pack(fill="x", padx=20, pady=4)

        tk.Label(cf, text="Tamaño:", bg="#0f172a", fg="#e2e8f0",
                 font=("Segoe UI", 10, "bold")).pack(side="left", padx=(0, 6))

        self.size_var = tk.StringVar(value="9")
        size_menu = ttk.Combobox(cf, textvariable=self.size_var,
                                 values=[str(s) for s in SIZE_OPTIONS],
                                 width=4, state="readonly", font=("Segoe UI", 10))
        size_menu.pack(side="left", padx=(0, 6))
        size_menu.bind("<<ComboboxSelected>>", lambda e: self._switch_grid_size())

        for text, cmd, bg in [
            ("Generar Aleatorio", self._load_random, "#334155"),
            ("Limpiar",          self._clear_board,  "#475569"),
        ]:
            tk.Button(cf, text=text, command=cmd, bg=bg, fg="#f8fafc",
                      activebackground="#64748b", activeforeground="#ffffff",
                      font=("Segoe UI", 9, "bold" if "Generar" in text else "normal"),
                      relief="flat", padx=10, pady=4, cursor="hand2").pack(side="right", padx=4)

        # ── Contenedor de la cuadrícula ─────────────────────────────────────────
        self.board_container = tk.Frame(self, bg="#1e293b", bd=2, relief="solid")
        self.board_container.pack(pady=12, padx=20)

        # ── Estimación de tiempo ────────────────────────────────────────────────
        self.lbl_estimate = tk.Label(
            self, text="", bg="#0f172a", fg="#fbbf24",
            font=("Segoe UI", 9), anchor="center"
        )
        self.lbl_estimate.pack(fill="x", padx=20)

        # ── Botón principal ─────────────────────────────────────────────────────
        self.btn_solve = tk.Button(
            self, text="Calcular Base de Gröbner y Resolver",
            command=self._solve_sudoku, bg="#0284c7", fg="#ffffff",
            activebackground="#0369a1", font=("Segoe UI", 12, "bold"),
            relief="flat", pady=8, cursor="hand2"
        )
        self.btn_solve.pack(fill="x", padx=20, pady=8)

        # ── Panel de reporte algebraico ─────────────────────────────────────────
        stats_card = tk.LabelFrame(
            self, text="  Reporte Algebraico  ", bg="#1e293b", fg="#38bdf8",
            font=("Segoe UI", 10, "bold"), padx=12, pady=8
        )
        stats_card.pack(fill="both", expand=True, padx=20, pady=(0, 14))

        self.lbl_status = tk.Label(
            stats_card, text="Estado: Esperando datos...",
            bg="#1e293b", fg="#94a3b8", font=("Segoe UI", 10), anchor="w"
        )
        self.lbl_status.pack(fill="x")

        self.txt_stats = tk.Text(
            stats_card, height=8, bg="#0f172a", fg="#a5f3fc",
            font=("Consolas", 10), bd=0, padx=8, pady=8, state="disabled"
        )
        self.txt_stats.pack(fill="both", expand=True, pady=(5, 0))

    # ── Tamaño / cuadrícula ─────────────────────────────────────────────────────
    def _switch_grid_size(self):
        try:
            size = int(self.size_var.get())
        except ValueError:
            return
        self.current_size.set(size)
        br, bc = SUPPORTED_SIZES[size]
        self.solver = SudokuGrobnerSolver(size=size, box_rows=br, box_cols=bc)
        self._render_grid(size, br, bc)
        self.lbl_estimate.config(text="")
        self._update_stats("Tablero nuevo. Ingresa números o genera uno aleatorio.")

    def _render_grid(self, size, box_r, box_c):
        for w in self.board_container.winfo_children():
            w.destroy()
        self.cells = {}
        self._initial_clue_positions = set()

        # Tamaño de celda adaptativo
        if size <= 4:
            cell_w, font_size, ipad = 4, 20, 8
        elif size <= 6:
            cell_w, font_size, ipad = 3, 16, 6
        elif size <= 9:
            cell_w, font_size, ipad = 2, 14, 4
        else:
            cell_w, font_size, ipad = 2, 11, 2

        cell_font = ("Consolas", font_size, "bold")

        for i in range(size):
            for j in range(size):
                pad_top    = 3 if (i % box_r == 0 and i != 0) else 1
                pad_left   = 3 if (j % box_c == 0 and j != 0) else 1
                pad_bottom = 1
                pad_right  = 1

                entry = tk.Entry(
                    self.board_container, width=cell_w, font=cell_font,
                    justify="center", bg="#0f172a", fg="#f8fafc",
                    insertbackground="#38bdf8", bd=1, relief="solid",
                    highlightthickness=0
                )
                entry.grid(row=i, column=j,
                           padx=(pad_left, pad_right),
                           pady=(pad_top, pad_bottom),
                           ipady=ipad)

                # Actualizar estimación cada vez que cambia una celda
                entry.bind("<KeyRelease>", lambda e: self.after(200, self._refresh_estimate))
                self.cells[(i, j)] = entry

    # ── Limpiar / Generar ───────────────────────────────────────────────────────
    def _clear_board(self):
        for entry in self.cells.values():
            entry.delete(0, tk.END)
            entry.config(fg="#f8fafc", bg="#0f172a")
        self._initial_clue_positions = set()
        self.lbl_estimate.config(text="")
        self._update_stats("Tablero limpio.")

    def _load_random(self):
        self._clear_board()
        size = self.current_size.get()
        ratio = 0.55 if size <= 4 else (0.45 if size <= 9 else 0.35)
        puzzle = SudokuGenerator.generate_puzzle(size=size, clues_ratio=ratio)

        clues_count = 0
        for i in range(size):
            for j in range(size):
                if puzzle[i][j] != 0:
                    self.cells[(i, j)].insert(0, str(puzzle[i][j]))
                    self.cells[(i, j)].config(fg="#38bdf8")
                    self._initial_clue_positions.add((i, j))
                    clues_count += 1

        self._refresh_estimate()
        self._update_stats(f"Puzzle aleatorio {size}x{size} generado — {clues_count} pistas iniciales.")

    # ── Estimación de tiempo ────────────────────────────────────────────────────
    def _refresh_estimate(self):
        grid = self._get_grid_data(silent=True)
        if grid is None:
            return
        unknowns_gb, est = self.solver.estimate_time(grid)
        total_unknowns = sum(1 for row in grid for v in row if v == 0)
        self.lbl_estimate.config(
            text=f"Incógnitas totales: {total_unknowns}  |  "
                 f"Para Base de Gröbner: {unknowns_gb}  |  "
                 f"Tiempo estimado: {est}"
        )

    # ── Resolver ────────────────────────────────────────────────────────────────
    def _solve_sudoku(self):
        grid = self._get_grid_data()
        if grid is None:
            return

        self.btn_solve.config(state="disabled", text="Calculando Base de Gröbner...")
        self.lbl_status.config(text="Aplicando reducción lineal iterativa...", fg="#fbbf24")

        initial_grid = [row[:] for row in grid]

        def worker():
            solved, stats = self.solver.solve(grid)
            self.after(0, lambda: self._on_solved(initial_grid, solved, stats))

        threading.Thread(target=worker, daemon=True).start()

    def _on_solved(self, initial_grid, solved_grid, stats):
        self.btn_solve.config(state="normal", text="Calcular Base de Gröbner y Resolver")
        size = self.current_size.get()

        if solved_grid:
            self.lbl_status.config(text="✓ Solución encontrada", fg="#4ade80")
            for i in range(size):
                for j in range(size):
                    self.cells[(i, j)].delete(0, tk.END)
                    self.cells[(i, j)].insert(0, str(solved_grid[i][j]))
                    if initial_grid[i][j] != 0:
                        self.cells[(i, j)].config(fg="#38bdf8", bg="#0f172a")  # Pista original
                    else:
                        self.cells[(i, j)].config(fg="#4ade80", bg="#0f172a")  # Calculado

            method = stats.get("method", "Gröbner")
            lin_iters = stats.get("linear_iterations", 0)
            lin_cells = stats.get("cells_solved_linear", 0)
            gb_vars   = stats.get("unknown_vars_grobner", 0)
            gb_polys  = stats.get("total_polynomials", 0)
            gb_basis  = stats.get("basis_size", 0)
            t_lin     = stats.get("linear_time", 0)
            t_gb      = stats.get("grobner_time", 0)
            t_tot     = stats.get("total_time", 0)

            report = (
                f"Metodo: {method}\n"
                f"\n[Etapa 1 - Reduccion Lineal Iterativa (Ideal Cociente)]\n"
                f"  Iteraciones hasta punto fijo: {lin_iters}\n"
                f"  Celdas despejadas linealmente: {lin_cells}\n"
                f"  Tiempo: {t_lin:.4f} s\n"
                f"\n[Etapa 2 - Base de Grobner (orden lex)]\n"
                f"  Incognitas activas en el ideal: {gb_vars}\n"
                f"  Polinomios del ideal inicial:   {gb_polys}\n"
                f"  Tamano base de Grobner reducida:{gb_basis}\n"
                f"  Tiempo: {t_gb:.4f} s\n"
                f"\nTiempo total algebraico: {t_tot:.4f} s"
            )
            self._update_stats(report)
        else:
            reason = stats.get("reason", "Sin solución")
            self.lbl_status.config(text="✗ Sin solución / Inconsistente", fg="#f87171")
            report = (
                f"[INCONSISTENTE]\n"
                f"Razon: {reason}\n"
                f"Polinomios generados: {stats.get('total_polynomials', 0)}\n"
                f"Incognitas: {stats.get('unknown_vars_grobner', 0)}\n"
                f"Tiempo total: {stats.get('total_time', 0):.4f} s"
            )
            self._update_stats(report)

    # ── Utilidades ──────────────────────────────────────────────────────────────
    def _get_grid_data(self, silent=False):
        size = self.current_size.get()
        grid = []
        for i in range(size):
            row = []
            for j in range(size):
                val_str = self.cells[(i, j)].get().strip()
                if not val_str:
                    row.append(0)
                else:
                    try:
                        val = int(val_str)
                        if 1 <= val <= size:
                            row.append(val)
                        else:
                            if not silent:
                                messagebox.showerror("Rango inválido",
                                    f"Celda ({i+1},{j+1}): valor debe ser 1-{size}")
                            return None
                    except ValueError:
                        if not silent:
                            messagebox.showerror("Formato inválido",
                                f"Celda ({i+1},{j+1}): '{val_str}' no es un número")
                        return None
            grid.append(row)
        return grid

    def _update_stats(self, text):
        self.txt_stats.config(state="normal")
        self.txt_stats.delete("1.0", tk.END)
        self.txt_stats.insert("1.0", text)
        self.txt_stats.config(state="disabled")


if __name__ == "__main__":
    app = SudokuApp()
    app.mainloop()
