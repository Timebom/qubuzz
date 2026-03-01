# seri-tools

Tools layer for the **SERI** project — providing dictionary lookups and advanced math solving capabilities.

This package builds on `seri-utils` to offer specialized tools for handling word definitions (via free Dictionary API with caching) and mathematical computations (expressions, equations, calculus, and word problems using SymPy). It's designed for integration into SERI's search, CLI, and API components.

## Features

- Structured dictionary results with phonetics, meanings, synonyms/antonyms
- SQLite caching for dictionary entries (via `seri_db`)
- Math solver for arithmetic, algebra, calculus (differentiation/integration), and equations
- Word problem solver with auto-detection and strategy patterns (arithmetic, algebra, age, geometry)
- Error handling with custom exceptions from `seri-utils`
- Auto-mode detection for math queries (evaluate, solve, differentiate, integrate, word_problem)

## Directory Structure

```text
seri-tools/
├── __init__.py
├── dictionary.py      # Dictionary API client with caching
└── math_solver.py     # SymPy-based math and word problem solver
```

## Main Modules & Purpose

| File               | Main Responsibility                                                                 | Key Exports / Classes                                 |
|--------------------|--------------------------------------------------------------------------------------|-------------------------------------------------------|
| `dictionary.py`    | Fetches word definitions from Dictionary API; structures results; caches in SQLite  | `DictionarySearch`                                    |
| `math_solver.py`   | Parses and solves math expressions, equations, calculus ops, and word problems      | `MathSolver`, `ExpressionSolver`, `EquationSolver`, `WordProblemSolver` (and strategy subclasses) |

## Quick Examples

### Dictionary Search

```python
from seri_tools import DictionarySearch

ds = DictionarySearch()
result = ds.get_definition("love")

print(result.word)  # → love
print(result.nouns[0].definitions[0].definition)  # → Example: "deep affection..."
```

### Math Solver (Expression Evaluation)

```python
from seri_tools import MathSolver

solver = MathSolver()
result = solver.calculate("2 + 3 * 4")

print(result.result)  # → 14
print(result.steps)   # → List of MathStep objects
```

### Math Solver (Equation)

```python
result = solver.calculate("2x + 3 = 7", mode="solve")
print(result.solutions)  # → ['2']
```

### Math Solver (Word Problem)

```python
result = solver.calculate("Twice a number increased by 4 is 20.")
print(result.final_answer)  # → 8
print(result.extracted_equations)  # → ['2*x + 4 = 20']
```

## Math Modes & Detection

- **Auto**: Detects based on query (e.g., words like "what is" → word_problem; "=" with variables → solve)
- **Evaluate**: Simple arithmetic (default for numbers/operators)
- **Solve**: Equations with variables
- **Differentiate**: d/dx or "derivative of"
- **Integrate**: ∫ or "integral of"
- **Word_problem**: Natural language problems (uses strategy patterns)

## License

Apache License 2.0  
© 2025 Timebom (Shvet Saravade)
