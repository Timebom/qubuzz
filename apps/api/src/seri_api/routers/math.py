"""
Math solver endpoints: evaluate expressions, solve equations, word problems.
"""
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from seri_tools import MathSolver

# from seri_utils.models import MathSolution, WordProblemSolution
from seri_utils.rate_limit import RateLimiter

router = APIRouter(prefix="/math", tags=["Math"])
rate_limiter = RateLimiter()


@router.post("/solve")
@rate_limiter.limit()
async def solve_math(
    expression: str = Query(..., description="Enter Mathematical Expression (e.g: 2x + 3 or product of 5 and 10)"),
    mode: str | None = Query('auto', description="Mode of Execution (auto, evaluate, solve, differentiate, integrate, word_problem)")
):
    """
    Solve mathematical expressions, equations, calculus, or word problems.

    - Simple calculation: "2 + 3 * 4"
    - Equation: "2x + 5 = 13"
    - Word problem: "John is twice as old as Mary. In 5 years..."
    - Derivative: "derivative of x^2 + 3x"
    - Integral: "integral of 2x dx"
    """
    if not expression.strip():
        raise HTTPException(status_code=400, detail="Expression cannot be empty")

    try:
        solver = MathSolver()
        solution = solver.calculate(expression, mode=mode or "auto")

        if hasattr(solution, "to_dict"):  # assuming you can add this method
            return solution.to_dict()

        # if isinstance(solution, WordProblemSolution):
        #     return MathResponse(
        #         input=solution.problem,
        #         result=solution.final_answer,
        #         latex=None,
        #         steps=solution.steps,
        #         final_answer=solution.final_answer,
        #         extracted_equations=solution.extracted_equations,
        #     )
        # Fallback manual mapping
        # if isinstance(solution, dict):
        #     return MathResponse(**solution)

        # Basic response construction
        response = {
            "input": expression,
            "result": str(solution) if hasattr(solution, "result") else None,
            "latex": getattr(solution, "result_latex", None),
            "steps": (
                [{"description": s.description, "expression": s.expression} for s in solution.steps]
                if hasattr(solution, "steps")
                else None
            ),
            "final_answer": getattr(solution, "final_answer", None),
            "extracted_equations": getattr(solution, "extracted_equations", None),
        }

        return response

    except Exception as e:
        raise HTTPException(
            status_code=422,
            detail=f"Math solver error: {str(e)}"
        ) from e


@router.get("/evaluate")
@rate_limiter.limit()
async def quick_evaluate(
    expr: str = Query(..., min_length=1, max_length=300),
    mode: str = Query('auto', description="Mode for solving: auto, evaluate, solve, differentiate, integrate, word_problem")
):
    """Quick endpoint for simple numeric or symbolic evaluation."""
    return await solve_math(expression=expr, mode=mode)
