"""Local calculations in a fresh Monty interpreter without host bindings."""

import ast
from pydantic_monty import Monty, MontyError
from .ranking import clean


def python_snippet(code: str) -> str:
    """Run a short Python snippet in an isolated interpreter and return output."""
    if len(code) > 4096:
        return "Snippet exceeds 4096 characters."
    output = []
    remaining = 4000

    def capture(stream, text):
        nonlocal remaining
        remaining -= len(text)
        if remaining < 0:
            raise ValueError("output limit")
        output.append(text)

    try:
        with Monty(max_processes=1, request_timeout=4) as pool:
            with pool.checkout(
                limits=dict(
                    max_memory=4000000,
                    max_feed_duration_secs=1,
                    max_recursion_depth=60,
                    max_total_sleep_secs=0,
                )
            ) as session:
                value = session.feed_run(code, print_callback=capture)
        if value is not None:
            output.append(str(value))
        text = "".join(output)
        if len(text) > 4000:
            return "Output exceeds 4000 characters."
        return clean(text).strip() or "Completed without output."
    except (MontyError, ValueError, TypeError, OverflowError) as exc:
        return "Python stopped. " + clean(str(exc))[:300]


def calculator(expression: str) -> str:
    """Evaluate numeric arithmetic with parentheses, + - * / // % and **."""
    if len(expression) > 256:
        return "Expression too long."
    try:
        tree = ast.parse(expression.strip(), mode="eval")
    except (ValueError, SyntaxError):
        return "Invalid arithmetic."
    for node in ast.walk(tree):
        if not isinstance(
            node,
            (
                ast.Expression,
                ast.Constant,
                ast.BinOp,
                ast.UnaryOp,
                ast.Add,
                ast.Sub,
                ast.Mult,
                ast.Div,
                ast.FloorDiv,
                ast.Mod,
                ast.Pow,
                ast.UAdd,
                ast.USub,
            ),
        ):
            return "Arithmetic only."
        if isinstance(node, ast.Constant) and type(node.value) not in (int, float):
            return "Numbers only."
    return python_snippet(expression.strip())
