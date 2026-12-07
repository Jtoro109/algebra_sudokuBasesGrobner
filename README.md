# GröbnerStudio · Solucionador Algebraico de Sudoku sobre $\mathbb{F}_2$

Aplicación web local con diseño moderno para resolver y analizar Sudokus de cualquier tamaño $n \times n$ ($4\times 4, 6\times 6, 8\times 8, 9\times 9, 10\times 10, 12\times 12, 14\times 14, 15\times 15, 16\times 16$) mediante **Bases de Gröbner Booleanas sobre $\mathbb{F}_2$**.

## Modelo Algebraico

Para un tablero $n \times n$ con subcuadrículas $r_b \times c_b$, se define el anillo booleano:

$$\mathbb{F}_2[x_1, \dots, x_{n^3}] / \langle x_k^2 + x_k \rangle$$

y el ideal $I = \langle U, Q, P \rangle$:

- **$U$ ($4n^2$ polinomios lineales)**: restricciones de existencia/paridad por celda, fila-dígito, columna-dígito y bloque-dígito ($\sum x_k + 1 = 0$). En $9\times 9$: $324$ generadores.
- **$Q$ (monomios cuadráticos $x_a x_b = 0$)**: pares incompatibles que comparten celda, fila-dígito, columna-dígito o bloque-dígito. En $9\times 9$: $10{,}206$ generadores.
- **$P$ (pistas iniciales)**: polinomios lineales $x_{f,c,d} + 1 = 0$ correspondientes a las pistas dadas.

### Propiedades empleadas
- **Lema 2.19 (LT coprimos)**: los monomios de $Q$ tienen S-polinomios triviales cuando sus términos líderes son coprimos.
- **Deducciones de grado 1 y 2 + RREF en $\mathbb{F}_2$**: propagación de $S(x_k + 1, x_k x_j) = x_j$, deducciones $x_m \cdot u \equiv x_m \pmod Q$ y eliminación lineal sobre $\mathbb{F}_2$.
- **Corolario 3.1**: si el Sudoku tiene solución única, la base de Gröbner reducida de $I$ consiste en $n^3$ polinomios lineales ($n^2$ de la forma $x_{fcd} + 1$ y $n^3 - n^2$ de la forma $x_{fcd}$) en cualquier orden monomial.
- **Nullstellensatz de Hilbert**: si $1 \in G$, el sistema es inconsistente.

## Ejecución

No requiere dependencias externas (usa únicamente la librería estándar de Python 3):

```powershell
python app_gui.py
```

Esto inicia un servidor local en `http://127.0.0.1:8765` y abre automáticamente la interfaz en el navegador.

## Estructura

- `solver_grobner.py`: Motor de Bases de Gröbner Booleanas sobre $\mathbb{F}_2$ (`SudokuGrobnerSolver`).
- `sudoku_generator.py`: Generador aleatorio rápido para cualquier tamaño $n\times n$ y forma $r_b \times c_b$ + colección de puzzles de prueba.
- `app_gui.py`: Servidor HTTP local y API JSON (`/api/meta`, `/api/generate`, `/api/solve`).
- `web/`: Interfaz web moderna (`index.html`, `styles.css`, `app.js`) con tema claro/oscuro, soporte multi-tamaño, paso a paso y visor de la base reducida.
