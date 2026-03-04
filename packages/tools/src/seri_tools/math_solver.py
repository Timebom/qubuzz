# Copyright 2025 Timebom (Shvet Saravade)
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""
Advanced Math Solver similar to Google's calculator.
Handles expressions, equations, calculus, and word problems using SymPy.
"""

import logging
import re
from abc import ABC, abstractmethod

from seri_utils.error import ParsingError
from seri_utils.models import MathSolution, MathStep, WordProblemSolution
from sympy import (
    Eq,
    N,
    SympifyError,
    diff,
    integrate,
    latex,
    simplify,
    solve,
    symbols,
)
from sympy.parsing.sympy_parser import (
    convert_xor,
    implicit_multiplication_application,
    parse_expr,
    standard_transformations,
)

logger = logging.getLogger(__name__)

MINIMUM_NUMBERS_EVALUATION = 2
# Stopwords to filter out from mathematical expressions
MATH_STOPWORDS = {
    'a', 'an', 'the', 'and', 'or', 'but', 'nor',
    'of', 'in', 'on', 'at', 'to', 'for', 'with', 'from', 'by',
    'he', 'she', 'it', 'they', 'we', 'you', 'i',
    'his', 'her', 'its', 'their', 'our', 'your', 'my',
    'him', 'them', 'us',
    'what', 'which', 'who', 'when', 'where', 'why', 'how',
    'is', 'are', 'was', 'were', 'be', 'been', 'being',
    'have', 'has', 'had', 'having', 'do', 'does', 'did', 'doing',
    'will', 'would', 'should', 'could', 'can', 'may', 'might',
    'if', 'then', 'than', 'as', 'so', 'such',
    'this', 'that', 'these', 'those', 'there', 'here',
    'each', 'every', 'all', 'some', 'any', 'many', 'much',
    'more', 'most', 'other', 'another',
    'number', 'numbers', 'value', 'values', 'solve'
}

MATH_PRESERVE = {
    'sum', 'product', 'difference', 'quotient',
    'plus', 'minus', 'times', 'divided',
    'total', 'equals', 'equal',
    'multiplied', 'multiplication', 'division',
    'added', 'subtracted', 'add', 'subtract',
}

WORD_OPERATORS = {
    'add': '+', 'plus': '+', 'added': '+', 'sum': '+', 'total': '+',
    'subtract': '-', 'minus': '-', 'difference': '-', 'subtracted': '-',
    'multiply': '*', 'times': '*', 'product': '*', 'multiplied': '*',
    'divide': '/', 'divided': '/', 'per': '/', 'quotient': '/',
    'equals': '=', 'equal': '=', 'is': '='
}

# Ordered replacements (longer/more specific patterns first)
REPLACEMENTS = [
    (r'\bthe\s+(sum|product|difference|quotient)\s+of\b\s*', r'\1 '),
    (r'\b(add|plus|added to|more than|increased by)\b\s*', '+ '),
    (r'\b(to|and)\b\s*(?=\d)', '+ '),
    (r'\b(minus|subtract|subtracted from|less than|decreased by|take away|gives away)\b\s*', '- '),
    (r'\b(times|multiplied by|product of|timesed by)\b\s*', '* '),
    (r'\b(divided by|per|ratio of|quotient when|out of)\b\s*', '/ '),
    (r'\b(is|equals|equal to)\b\s*', '= '),
    (r'\bwhat is\b\s*', ''),
    (r'\bcalculate\b\s*', ''),
    (r'\bthe product of\b\s*', '* '),
    (r'\bthe sum of\b\s*', '+ '),
    (r'\bthe difference of\b\s*', '- '),
    (r'\b(?:what is|calculate|find|compute)\b\s*', ''),
    (r'\bthe (?:product|total cost) of\b\s*', '* '),
    (r'\$(?:\d+(?:\.\d+)?)\s*(?:each)\b', ''),
]

MATH_SYMBOLS = {
    ":",
    ";",
    "!",
    "@",
    "$",
}


class TextProcessor:
    """Handles text normalization and number extraction."""

    WORD_MAP = {
        'zero': '0', 'one': '1', 'two': '2', 'three': '3', 'four': '4',
        'five': '5', 'six': '6', 'seven': '7', 'eight': '8', 'nine': '9',
        'ten': '10', 'eleven': '11', 'twelve': '12', 'thirteen': '13',
        'twenty': '20', 'thirty': '30', 'forty': '40', 'fifty': '50',
        'sixty': '60', 'seventy': '70', 'eighty': '80', 'ninety': '90',
        'hundred': '100', 'thousand': '1000'
    }

    @staticmethod
    def normalize_numbers(text: str) -> str:
        """Converts number words to digits."""
        text = text.lower()
        for word, digit in TextProcessor.WORD_MAP.items():
            # Use word boundaries to avoid replacing parts of other words
            text = re.sub(rf'\b{word}\b', digit, text)
        return text

    @staticmethod
    def extract_numbers(text: str) -> list[float]:
        """Extracts all numbers from text."""
        nums = re.findall(r'\$?\d+(?:\.\d+)?', text)
        return [float(n.replace('$', '')) for n in nums]

# --- 2. Strategy Interface ---

class ProblemStrategy(ABC):
    """Abstract base class for word problem solving strategies."""

    def __init__(self):
        self.transformations = (
            standard_transformations + (implicit_multiplication_application, convert_xor)
        )

    @abstractmethod
    def can_handle(self, text: str) -> bool:
        """Determine if this strategy can solve the given problem."""
        pass

    @abstractmethod
    def solve(self, text: str, original_text: str) -> WordProblemSolution | None:
        """Execute the solution logic."""
        pass

    def _create_solution(self, problem: str, result: str, steps: list[MathStep],
                         equations: list[str], variables: list[str]) -> WordProblemSolution:
        """Helper to construct the final WordProblemSolution object."""

        # Create a MathSolution object for the 'solutions' list
        math_sol = MathSolution(
            input=problem,
            result=result,
            steps=steps,
            expression_type="word_problem",
            solutions=[result]
        )

        return WordProblemSolution(
            problem=problem,
            extracted_variables=variables,
            extracted_equations=equations,
            solutions=[math_sol],
            steps=steps,
            final_answer=result
        )

# --- 3. Concrete Strategies ---

class GeometryStrategy(ProblemStrategy):
    """Handles perimeter, area, and shape dimension problems."""

    def can_handle(self, text: str) -> bool:
        keywords = ["perimeter", "area", "rectangle", "width", "length"]
        return any(k in text for k in keywords) and len(TextProcessor.extract_numbers(text)) >= 1

    def solve(self, text: str, original_text: str) -> WordProblemSolution | None:
        steps = []
        equations = []

        # Clean specific patterns like "length is 5 more than width"
        # We assume standard pattern: l = w + diff
        diff_match = re.search(r'(?:length|width).*?(\d+).*?(?:more|less)', text)
        diff_val = float(diff_match.group(1)) if diff_match else 0

        # Find perimeter value
        perimeter_match = re.search(r'perimeter.*?(\d+(?:\.\d+)?)', text)

        if perimeter_match:
            p_val = float(perimeter_match.group(1))
            w, l = symbols('w l')

            # Equation 1: l = w + diff (or w = l + diff, simplified here to one case)
            # We construct: 2(w + (w + diff)) = P
            eq_str = f"2*(w + (w + {diff_val})) = {p_val}"
            equations.append(eq_str)

            steps.append(MathStep("Identify Variables", "Let w = width, l = length"))
            steps.append(MathStep("Formulate Relationship", f"Length is {diff_val} more than width: l = w + {diff_val}"))
            steps.append(MathStep("Perimeter Formula", f"2(l + w) = {p_val}"))
            steps.append(MathStep("Substitute", f"2(w + w + {diff_val}) = {p_val}"))

            # Solve
            eq = Eq(2 * (2 * w + diff_val), p_val)
            width_sol = solve(eq, w)

            if width_sol:
                width = float(width_sol[0])
                length = width + diff_val
                result = f"Width: {width}, Length: {length}"
                steps.append(MathStep("Solve for w", f"w = {width}"))
                steps.append(MathStep("Calculate l", f"l = {width} + {diff_val} = {length}"))

                return self._create_solution(original_text, result, steps, equations, ["w", "l"])

        return None


class AgeStrategy(ProblemStrategy):
    """Handles age comparison problems (Systems of Equations)."""

    def can_handle(self, text: str) -> bool:
        return ("old" in text or "age" in text) and "times" in text

    def solve(self, text: str, original_text: str) -> WordProblemSolution | None:
        steps = []
        equations = []

        # Variables
        j, m = symbols('j m') # Generic person 1, person 2

        # Regex to find "Twice as old" or "3 times as old"
        mult_match = re.search(r'(\d+|twice|double|triple)\s*(?:times)?\s*as\s*old', text)
        multiplier = 2 if mult_match and mult_match.group(1) in ['twice', 'double'] else \
                     3 if mult_match and mult_match.group(1) == 'triple' else \
                     float(mult_match.group(1)) if mult_match else 2

        # Regex to find future/past years "In 5 years" or "5 years ago"
        time_match = re.search(r'(in|ago)\s*(\d+)\s*years', text)
        years = float(time_match.group(2)) if time_match else 0
        is_future = time_match and time_match.group(1) == 'in'

        # Construct Equations
        # Eq 1: Current relation (simplified assumption: j = mult * m)
        eq1 = Eq(j, multiplier * m)
        equations.append(f"j = {multiplier}*m")
        steps.append(MathStep("Current Age", f"j = {multiplier}m"))

        # Eq 2: Future/Past relation
        # This is tricky to parse generally without complex NLP,
        # so we look for the second number in the text which often represents the new ratio or sum
        # For now, implementing the "In X years..." specific logic found in your original code
        future_ratio_match = re.search(r'(?:will be|be)\s+(\d+(?:\.\d+)?)\s*times', text)

        if future_ratio_match:
            future_ratio = float(future_ratio_match.group(1))
            # (j + years) = future_ratio * (m + years)
            eq2 = Eq(j + years, future_ratio * (m + years))
            equations.append(f"j + {years} = {future_ratio}*(m + {years})")
            steps.append(MathStep("Future Relationship", f"j + {years} = {future_ratio}(m + {years})"))

            sol = solve((eq1, eq2), (j, m))
            if sol:
                j_age = sol[j]
                result = str(j_age)
                return self._create_solution(original_text, result, steps, equations, ["j", "m"])


        # Hardcoded fallback for the specific "In 5 years he will be 1.5 times as old" case
        # ratio_match = re.findall(r'(\d+(?:\.\d+)?)\s*times', text)
        # if len(ratio_match) >= 2:
        #     future_ratio = float(ratio_match[1])
        #     # (j + years) = future_ratio * (m + years)
        #     eq2 = Eq(j + years, future_ratio * (m + years))
        #     equations.append(f"j + {years} = {future_ratio}*(m + {years})")
        #     steps.append(MathStep("Future Relationship", f"j + {years} = {future_ratio}(m + {years})"))

        #     sol = solve((eq1, eq2), (j, m))
        #     if sol:
        #         result = f"Person 1: {sol[j]}, Person 2: {sol[m]}"
        #         return self._create_solution(original_text, result, steps, equations, ["j", "m"])

        return None


class AlgebraStrategy(ProblemStrategy):
    """Handles 'number', 'sum', 'product', 'consecutive' problems."""

    def can_handle(self, text: str) -> bool:
        return "number" in text or "sum of" in text or "find" in text

    def solve(self, text: str, original_text: str) -> WordProblemSolution | None:
        steps = []
        equations = []
        x = symbols('x')

        # Case 1: Consecutive numbers
        if "consecutive" in text:
            target_match = re.search(r'(?:is|equals)\s*(\d+)', text)
            if target_match:
                target = float(target_match.group(1))
                # x + (x+1) = target
                eq = Eq(x + (x + 1), target)
                equations.append(f"x + (x+1) = {target}")
                steps.append(MathStep("Setup", "Let x and x+1 be the numbers"))
                steps.append(MathStep("Equation", f"x + x + 1 = {target}"))

                sol = solve(eq, x)
                if sol:
                    val = int(sol[0])
                    return self._create_solution(original_text, f"{val} and {val+1}", steps, equations, ["x"])

        # Case 2: "A number increased/decreased by Y is Z"
        # Pattern: "number [operation] by [value] is [result]"
        increased_match = re.search(r'(?:number|x)\s+increased\s+by\s+(\d+(?:\.\d+)?)\s+(?:is|equals)\s+(\d+(?:\.\d+)?)', text)
        decreased_match = re.search(r'(?:number|x)\s+decreased\s+by\s+(\d+(?:\.\d+)?)\s+(?:is|equals)\s+(\d+(?:\.\d+)?)', text)

        if increased_match:
            add_val = float(increased_match.group(1))
            result_val = float(increased_match.group(2))
            # x + add_val = result_val
            eq = Eq(x + add_val, result_val)
            equations.append(f"x + {add_val} = {result_val}")
            steps.append(MathStep("Setup", f"x + {add_val} = {result_val}"))
            sol = solve(eq, x)
            if sol:
                return self._create_solution(original_text, str(sol[0]), steps, equations, ["x"])

        elif decreased_match:
            sub_val = float(decreased_match.group(1))
            result_val = float(decreased_match.group(2))
            # x - sub_val = result_val
            eq = Eq(x - sub_val, result_val)
            equations.append(f"x - {sub_val} = {result_val}")
            steps.append(MathStep("Setup", f"x - {sub_val} = {result_val}"))
            sol = solve(eq, x)
            if sol:
                return self._create_solution(original_text, str(sol[0]), steps, equations, ["x"])

        # Case 3: "Twice a number is X" / "Number increased by Y is Z"
        # We try to split by 'is' to get LHS and RHS
        if "is" in text or "equals" in text:
            parts = re.split(r'\bis\b|\bequals\b', text)
            if len(parts) >= 2:
                rhs_val = float(match.group(0)) if (match := re.search(r'\d+', parts[1])) else 0

                lhs_expr = x
                lhs_text = parts[0]

                # Multiplier
                mult_match = re.search(r'(\d+|twice|double|triple)\s*(?:times)?', lhs_text)
                if mult_match:
                    w = mult_match.group(1)
                    mult = 2 if w in ['twice', 'double'] else 3 if w == 'triple' else float(w) if w.isdigit() else 1
                    lhs_expr = lhs_expr * mult
                    steps.append(MathStep("Variable", f"{mult}x"))

                # Adder/Subtractor
                if "increased" in lhs_text or "more" in lhs_text or "plus" in lhs_text:
                    add_match = re.search(r'(?:by|than|plus)\s*(\d+)', lhs_text)
                    if add_match:
                        val = float(add_match.group(1))
                        lhs_expr = lhs_expr + val
                        steps.append(MathStep("Operation", f"Add {val}"))
                elif "decreased" in lhs_text or "minus" in lhs_text or "less" in lhs_text:
                    sub_match = re.search(r'(?:by|than|minus)\s*(\d+)', lhs_text)
                    if sub_match:
                        val = float(sub_match.group(1))
                        lhs_expr = lhs_expr - val
                        steps.append(MathStep("Operation", f"Subtract {val}"))

                eq = Eq(lhs_expr, rhs_val)
                equations.append(str(eq).replace("Eq", ""))
                steps.append(MathStep("Solve", str(eq)))

                sol = solve(eq, x)
                if sol:
                    return self._create_solution(original_text, str(sol[0]), steps, equations, ["x"])

        elif "doubled" in text or "tripled" in text:
            mult_match = re.search(r'(doubled|tripled)', text)
            result_match = re.search(r'(?:is|equals)\s+(\d+(?:\.\d+)?)', text)

            if mult_match and result_match:
                multiplier = 2 if mult_match.group(1) == 'doubled' else 3
                result_val = float(result_match.group(1))

                eq = Eq(multiplier * x, result_val)
                equations.append(f"{multiplier}*x = {result_val}")
                steps.append(MathStep("Setup", f"{multiplier}x = {result_val}"))

                sol = solve(eq, x)
                if sol:
                    return self._create_solution(original_text, str(sol[0]), steps, equations, ["x"])

        return None


class ArithmeticStrategy(ProblemStrategy):
    """Fallback for simple 'buy', 'cost', 'total' arithmetic."""

    def can_handle(self, text: str) -> bool:
        return True  # Catch-all

    def solve(self, text: str, original_text: str) -> WordProblemSolution | None:
        steps = []
        nums = TextProcessor.extract_numbers(text)

        if len(nums) < 2:
            return None

        result = 0
        op = ""

        if "each" in text or "times" in text or "product" in text:
            result = nums[0] * nums[1]
            op = "*"
            steps.append(MathStep("Multiplication", f"{nums[0]} * {nums[1]}"))
        elif "divide" in text or "per" in text:
            result = nums[0] / nums[1]
            op = "/"
            steps.append(MathStep("Division", f"{nums[0]} / {nums[1]}"))
        elif "minus" in text or "left" in text or "change" in text:
            # Try to determine order: usually larger - smaller
            result = max(nums) - min(nums)
            op = "-"
            steps.append(MathStep("Subtraction", f"{max(nums)} - {min(nums)}"))
        else:
            # Default to Sum
            result = sum(nums)
            op = "+"
            steps.append(MathStep("Addition", " + ".join(map(str, nums))))

        return self._create_solution(original_text, str(result), steps, [f"Operation: {op}"], [])


class PercentageStrategy(ProblemStrategy):
    """Handles percentage, discount, tax, and tip problems."""

    def can_handle(self, text: str) -> bool:
        keywords = ["percent", "%", "discount", "tax", "tip", "off"]
        return any(k in text for k in keywords)

    def solve(self, text: str, original_text: str) -> WordProblemSolution | None:
        steps = []
        equations = []
        nums = TextProcessor.extract_numbers(text)

        # Example: "20% off $50"
        if "off" in text and len(nums) >= 2:
            percent = nums[0] / 100
            original_price = nums[1]
            discount = original_price * percent
            final_price = original_price - discount

            steps.append(MathStep("Discount", f"{nums[0]}% of ${original_price} = ${discount}"))
            steps.append(MathStep("Final Price", f"${original_price} - ${discount} = ${final_price}"))

            return self._create_solution(
                original_text,
                f"${final_price}",
                steps,
                [f"{nums[0]}% off {nums[1]}"],
                []
            )

        return None

# --- 4. The Word Problem Engine ---

class WordProblemSolver:
    """Dispatches word problems to the appropriate strategy."""

    def __init__(self):
        # Strategies ordered by specificity (most specific first)
        self.strategies: list[ProblemStrategy] = [
            GeometryStrategy(),
            AgeStrategy(),
            AlgebraStrategy(),
            PercentageStrategy(),
            ArithmeticStrategy()
        ]

    def solve(self, problem: str) -> WordProblemSolution:
        """Finds a matching strategy and solves the problem."""

        # 1. Normalize text (convert "five" -> "5")
        normalized_text = TextProcessor.normalize_numbers(problem)

        # 2. Iterate strategies
        for strategy in self.strategies:
            if strategy.can_handle(normalized_text):
                try:
                    solution = strategy.solve(normalized_text, problem)
                    if solution:
                        return solution
                except Exception as e:
                    logger.warning(f"Strategy {strategy.__class__.__name__} failed: {e}")
                    continue

        # 3. Fail gracefully
        return WordProblemSolution(
            problem=problem,
            final_answer="Could not solve problem. Please check phrasing."
        )


class MathSolver:
    """
    Mathematical expression evaluator, equation solver, and word problem solver.
    Uses SymPy for symbolic mathematics.
    """

    def __init__(self) -> None:
        """Initialize the MathSolver with SymPy transformations."""
        self.transformations = (
            standard_transformations
            + (implicit_multiplication_application, convert_xor)
        )
        self.word_solver = WordProblemSolver()

    @staticmethod
    def _rearrange_for_infix(expr_str: str) -> str:
        if not expr_str.strip():
            return expr_str

        tokens = [t for t in expr_str.split() if t]
        if not tokens:
            return expr_str

        operators = [t for t in tokens if t in '+-*/=']

        if not operators or len(set(operators)) > 1:
            return ' '.join(tokens)

        op = operators[0]

        # Count how many times the operator appears
        op_count = sum(1 for t in tokens if t == op)

        operands = [t for t in tokens if t != op]

        if len(operands) < 2:
            return ' '.join(tokens)

        # Only rearrange if operator is prefix or suffix (appears only once at start or end)
        if op_count == 1 and (tokens[0] == op or tokens[-1] == op):
            # prefix: + 5 7 → 5 + 7
            if tokens[0] == op:
                return f"{operands[0]} {op} {operands[1]}"
            # suffix: 5 7 + → 5 + 7
            else:
                return f"{operands[0]} {op} {operands[1]}"

        # Do NOT chain multiple operands if operator already appears in the middle
        return ' '.join(tokens)

    @staticmethod
    def _word_to_digit(word: str) -> str:
        """Convert word numbers to digits (e.g., 'three' -> '3')."""
        word_map = {
            'zero': '0', 'one': '1', 'two': '2', 'three': '3', 'four': '4',
            'five': '5', 'six': '6', 'seven': '7', 'eight': '8', 'nine': '9',
            'ten': '10', 'eleven': '11', 'twelve': '12', 'thirteen': '13',
            'fourteen': '14', 'fifteen': '15', 'sixteen': '16', 'seventeen': '17',
            'eighteen': '18', 'nineteen': '19', 'twenty': '20', 'thirty': '30',
            'forty': '40', 'fifty': '50', 'sixty': '60', 'seventy': '70',
            'eighty': '80', 'ninety': '90', 'hundred': '100', 'thousand': '1000'
        }
        return word_map.get(word.lower(), word)

    # EXPRESSION REFORMATTING & CLEANING
    def expression_for_parsing(self, text: str) -> str:
        """
        Convert natural language math expression into a clean symbolic expression.

        Steps:
        1. Lowercase and basic normalization
        2. Remove stopwords (articles, prepositions, etc.)
        3. Preserve important math words
        4. Apply word → symbol replacements (phrases first, then single words)
        5. Clean up spacing and return expression ready for evaluation
s
        Handles:
            - prefix operators   (+ 23 47)
            - suffix operators   (7 2 add)
            - SymPy will handle PEMDAS/order of operations during evaluation

        Returns:
            Clean mathematical expression string (or original if parsing fails badly)
        """
        if not text or not text.strip():
            return text.strip()

        # Step 1: Lowercase + remove some punctuation we don't care about
        expr = text.lower().strip()
        expr = re.sub(r'[;:!@#$%^&?]+', '', expr)  # remove unwanted symbols
        # Remove commas (they often appear in lists)
        expr = re.sub(r',', ' ', expr)

        # Step 2: Tokenize → remove stopwords, keep numbers/operators/preserved words
        tokens = []
        for word in re.findall(r'\w+(?:\.\w+)?|[+\-*/=()]', expr):
            word_lower = word.lower()

            # Keep numbers, operators, parentheses
            if (re.match(r'^\d+\.?\d*$', word) or
                word in '+-*/=()'):
                tokens.append(word)
                continue

            # Keep preserved math words
            if word_lower in MATH_PRESERVE:
                tokens.append(word_lower)
                continue

            # Skip stopwords
            if word_lower in MATH_STOPWORDS:
                continue

            # Keep anything else (variables, unknown words)
            tokens.append(word_lower)

        # Re-join temporarily to apply phrase replacements more easily
        temp = ' '.join(tokens)

        # Step 3 & 4: Apply ordered phrase replacements + word replacements
        cleaned = temp
        for pattern, replacement in REPLACEMENTS:
            cleaned = re.sub(pattern, replacement, cleaned, flags=re.IGNORECASE)

        # Final word-level replacements
        for word, op in WORD_OPERATORS.items():
            cleaned = re.sub(r'\b' + re.escape(word) + r'\b', op, cleaned)

        # Step 5: Fix operator position (single-operator case)
        cleaned = self._rearrange_for_infix(cleaned)

        # Step 6: Normal operator spacing
        cleaned = re.sub(r'\s*([+\-*/=()])\s*', r' \1 ', cleaned)
        cleaned = re.sub(r'\s+', ' ', cleaned).strip()

        # Safety: fallback to original if result looks invalid
        if len(cleaned) < 3 and not any(c.isdigit() or c in '+-*/=()' for c in cleaned):
            return text.strip()

        return cleaned

    # CORE EVALUATION METHODS
    def evaluate(self, expression: str) -> MathSolution:
        """
        Evaluate a pure arithmetic expression.

        Args:
            expression: Arithmetic expression to evaluate

        Returns:
            MathSolution with result and steps
        """
        steps = []

        try:
            # Step 1: Convert natural language → clean symbolic expression
            math_expr = self.expression_for_parsing(expression)
            steps.append(MathStep("Converted & cleaned expression", math_expr))

            if not math_expr.strip():
                raise ValueError("No valid mathematical expression after cleaning")

            # Step 2: Try to parse with SymPy
            try:
                sympy_expr = parse_expr(
                    math_expr,
                    transformations=self.transformations,
                    evaluate=False  # prevent immediate evaluation
                )
                steps.append(MathStep("Parsed with SymPy", str(sympy_expr)))

                # Step 3: Simplify (optional but usually helpful)
                simplified = simplify(sympy_expr)
                steps.append(MathStep("Simplified", str(simplified)))

                # Step 4: Numerical evaluation
                result = N(simplified)
                steps.append(MathStep("Numerical result", str(result)))

            except (SympifyError, Exception) as parse_error:
                # If SymPy parsing fails, we can still show what we have
                steps.append(MathStep("SymPy parsing failed", f"Error: {parse_error}"))
                # Optionally fall back to simple eval() for pure arithmetic
                try:
                    result = eval(math_expr, {"__builtins__": {}}, {})
                    steps.append(MathStep("Fallback eval result", str(result)))
                except Exception as eval_err:
                    raise ParsingError(f"Failed to evaluate expression: {eval_err}") from eval_err

            # Prepare final solution
            return MathSolution(
                input=expression,
                result=str(result),
                steps=steps,
                result_latex=latex(result) if hasattr(result, 'is_number') and result.is_number else None,
                expression_type="evaluation",
                numerical_result=float(result) if isinstance(result, (int, float)) else None
            )

        except Exception as e:
            logger.error(f"Evaluation failed for '{expression}': {e}")
            raise ParsingError(f"Could not evaluate expression: {str(e)}") from e


    def solve_equation(self, equation: str, variable: str = 'x') -> MathSolution:
        """
        Solve an algebraic equation provided in natural language or symbolic form.

        Args:
            equation: Equation to solve (e.g., "2x + 5 = 11" or "two x plus five equals eleven")
            variable: The variable to solve for (default: 'x')

        Returns:
            MathSolution with solution(s) and detailed steps
        """
        steps = []

        try:
            # Step 1: Convert natural language → clean symbolic expression
            math_expr = self.expression_for_parsing(equation)
            steps.append(MathStep("Converted & cleaned equation", math_expr))

            if not math_expr.strip():
                raise ValueError("No valid mathematical expression after cleaning")

            # Step 2: Check for equation format
            if '=' not in math_expr:
                raise ParsingError("Equation must contain '=' sign")

            # Split into left and right sides
            left_str, right_str = math_expr.split('=', 1)
            left_str = left_str.strip()
            right_str = right_str.strip()

            steps.append(MathStep("Split equation", f"{left_str} = {right_str}"))

            # Step 3: Parse both sides with SymPy
            try:
                left_expr = parse_expr(
                    left_str,
                    transformations=self.transformations,
                    evaluate=False
                )
                right_expr = parse_expr(
                    right_str,
                    transformations=self.transformations,
                    evaluate=False
                )

                steps.append(MathStep("Parsed equation", f"{left_expr} = {right_expr}"))

                # Step 4: Form and solve the equation
                eq = Eq(left_expr, right_expr)
                steps.append(MathStep("Formed equation", str(eq)))

                solutions = solve(eq, variable)
                steps.append(MathStep("Solutions", str(solutions)))

            except (SympifyError, Exception) as parse_error:
                steps.append(MathStep("SymPy parsing failed", f"Error: {parse_error}"))
                raise ParsingError(f"Failed to parse equation: {parse_error}") from parse_error

            # Handle empty or no solutions
            if not solutions:
                result_str = "No solution"
                latex_result = "No solution"
                solutions_list = []
            else:
                result_str = str(solutions)
                latex_result = ", ".join([f"{variable} = {latex(s)}" for s in solutions])
                solutions_list = [str(s) for s in solutions]

            return MathSolution(
                input=equation,
                result=result_str,
                steps=steps,
                result_latex=latex_result,
                expression_type="equation",
                solutions=solutions_list
            )

        except Exception as e:
            logger.error(f"Equation solving failed for '{equation}': {e}")
            raise ParsingError(f"Could not solve equation: {str(e)}") from e


    def differentiate(self, expression: str, variable: str = "x") -> MathSolution:
        """
        Differentiate an expression with respect to a variable.

        Args:
            expression: Expression to differentiate
            variable: Variable to differentiate with respect to

        Returns:
            MathSolution with derivative and steps
        """
        steps = []

        try:
            var = symbols(variable)
            expr = parse_expr(expression, transformations=self.transformations)
            steps.append(MathStep("Original expression", str(expr)))

            derivative = diff(expr, var)
            steps.append(MathStep(f"Derivative d/d{variable}", str(derivative)))

            simplified = simplify(derivative)
            steps.append(MathStep("Simplified", str(simplified)))

            return MathSolution(
                input=f"d/d{variable} ({expression})",
                result=str(simplified),
                steps=steps,
                result_latex=latex(simplified),
                expression_type="derivative",
            )

        except (SympifyError, Exception) as e:
            logger.error(f"Differentiation failed for '{expression}': {e}")
            raise ParsingError(f"Could not differentiate: {e}") from e

    def integrate_expr(self, expression: str, variable: str = "x") -> MathSolution:
        """
        Integrate an expression with respect to a variable.

        Args:
            expression: Expression to integrate
            variable: Variable to integrate with respect to

        Returns:
            MathSolution with integral and steps
        """
        steps = []

        try:
            var = symbols(variable)
            expr = parse_expr(expression, transformations=self.transformations)
            steps.append(MathStep("Original expression", str(expr)))

            integral = integrate(expr, var)
            steps.append(MathStep(f"Integral ∫ d{variable}", str(integral)))

            simplified = simplify(integral)
            steps.append(MathStep("Simplified", str(simplified)))

            return MathSolution(
                input=f"∫ {expression} d{variable}",
                result=str(simplified),
                steps=steps,
                result_latex=latex(simplified),
                expression_type="integral",
                numerical_result=float(N(simplified)) if simplified.is_number else None
            )

        except (SympifyError, Exception) as e:
            logger.error(f"Integration failed for '{expression}': {e}")
            raise ParsingError(f"Could not integrate: {e}") from e

    # WORD PROBLEM SOLVER
    def solve_word_problem(self, problem: str) -> WordProblemSolution:
            """
            Delegates to the WordProblemSolver engine.
            """
            return self.word_solver.solve(problem)

    # MAIN DISPATCHER

    def calculate(self, expression: str, mode: str = "auto") -> MathSolution | WordProblemSolution:
        """
        Smart dispatcher: auto-detects type or uses specified mode.

        Args:
            expression: Mathematical expression or word problem
            mode: One of ["auto", "evaluate", "solve", "differentiate", "integrate", "word_problem"]

        Returns:
            MathSolution or WordProblemSolution depending on the problem type
        """
        expression = expression.strip()

        # Auto-detect mode if not specified
        if mode == "auto":
            lower = expression.lower()

            # Word problem indicators
            if any(w in lower for w in ["what is", "how many", "how much", "find", "calculate",
                                        "the", "twice", "double", "each", "buys", "consecutive", "next"]):
                mode = "word_problem"
            # Equation solver
            elif "=" in expression and any(c.isalpha() for c in expression):
                mode = "solve"
            # Calculus operations
            elif "derivative" in lower or "d/d" in lower or "differentiate" in lower:
                mode = "differentiate"
            elif "integral" in lower or "∫" in lower:
                mode = "integrate"
            # Default to evaluation
            else:
                mode = "evaluate"

            # print(mode)

        # Route to appropriate method
        if mode == "word_problem":
            return self.solve_word_problem(expression)

        elif mode == "solve":
            return self.solve_equation(expression)

        elif mode == "differentiate":
            var_match = re.search(
                r"(?:d/d|derivative of|differentiate)\s*(\w+)",
                expression,
                re.IGNORECASE
            )
            var = var_match.group(1) if var_match else "x"
            expr = re.sub(
                r"(?:d/d|derivative of|differentiate)\s*\w+",
                "",
                expression,
                flags=re.IGNORECASE,
            ).strip()
            return self.differentiate(expr, var)

        elif mode == "integrate":
            expr = re.sub(
                r"(?:∫|integral of)\s*",
                "",
                expression,
                flags=re.IGNORECASE
            ).strip()
            return self.integrate_expr(expr)

        else:
            return self.evaluate(expression)

# if __name__ == "__main__":
#     solver = MathSolver()

#     # Test cases demonstrating different strategies
#     tests = [
#         "The length of a rectangle is 5 more than width. Perimeter is 30.",  # Geometry
#         "Twice a number increased by 4 is 20.",                             # Algebra
#         "John is twice as old as Mary. In 5 years he will be 1.5 times.",   # Age
#         "Product of 12 and 5",                                               # Arithmetic
#         "Sarah has 12 apples. She buys 8 more. How many does she have?",
#         "A number increased by 9 is 25. What is the number?",
#         "Three times a number minus 6 is 12. Find the number.",
#         "The sum of two consecutive numbers is 15. What are the numbers?",
#     ]

#     print("\n--- Testing Strategy Pattern Solver ---\n")
#     for t in tests:
#         print(f"Input: {t}")
#         try:
#             sol = solver.calculate(t)
#             if isinstance(sol, WordProblemSolution):
#                 print(f"Answer: {sol.final_answer}")
#                 print(f"Strategy Used: {sol.extracted_equations}")
#             else:
#                 print(f"Result: {sol.result}")
#         except Exception as e:
#             print(f"Error: {e}")
#         print("-" * 40)
