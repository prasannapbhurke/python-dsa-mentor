"""AST-based Mentor Code Review for complexity hints, edge cases, and Pythonic style."""

import ast
from typing import List, Set

from .models import Lesson


def _max_loop_depth(node: ast.AST, current: int = 0) -> int:
    best = current
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.For, ast.AsyncFor, ast.While)):
            best = max(best, _max_loop_depth(child, current + 1))
        else:
            best = max(best, _max_loop_depth(child, current))
    return best


def _has_recursion(tree: ast.AST) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            for sub in ast.walk(node):
                if (
                    isinstance(sub, ast.Call)
                    and isinstance(sub.func, ast.Name)
                    and sub.func.id == node.name
                ):
                    return True
    return False


def _find_pop_zero(tree: ast.AST) -> bool:
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "pop"
            and len(node.args) == 1
            and isinstance(node.args[0], ast.Constant)
            and node.args[0].value == 0
        ):
            return True
    return False


def _find_unused_vars(tree: ast.AST) -> List[str]:
    assigned: Set[str] = set()
    loaded: Set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            if isinstance(node.ctx, ast.Store) and not node.id.startswith("_"):
                assigned.add(node.id)
            elif isinstance(node.ctx, ast.Load):
                loaded.add(node.id)
    return sorted(assigned - loaded)


def review_code(code: str, lesson: Lesson | None = None) -> List[str]:
    """Return mentor review bullet points for the given Python code."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return ["Fix the SyntaxError first, then I can review your logic and complexity."]

    notes: List[str] = []
    depth = _max_loop_depth(tree)
    recursive = _has_recursion(tree)

    if recursive:
        notes.append("Structure: Uses recursion — make sure your base case stops every branch.")
    elif depth == 0:
        notes.append("Time Complexity Estimate: O(1) — constant-time operations.")
    elif depth == 1:
        notes.append("Time Complexity Estimate: O(n) — single-pass loop. Clean and efficient!")
    elif depth == 2:
        notes.append(
            "Time Complexity Estimate: O(n^2) — nested loops detected. "
            "For large inputs, think if a set/dict or two-pointer approach can make it O(n)."
        )
    else:
        notes.append(f"Time Complexity Estimate: O(n^{depth}) — deeply nested loops ({depth} levels).")

    if _find_pop_zero(tree):
        notes.append(
            "Performance Tip: `list.pop(0)` is O(n) because it shifts every element. "
            "Use `collections.deque` with `popleft()` for O(1) queue operations."
        )

    unused = _find_unused_vars(tree)
    if unused:
        notes.append(f"Cleanup Tip: Unused variable(s) detected: {', '.join(unused)}.")

    if lesson is not None:
        prob = lesson.problem.lower()
        for fn in ("max(", "min(", "sum(", "len(", "sort(", "sorted(", "reverse("):
            if f"without `{fn}" in prob or f"without {fn}" in prob:
                if fn in code:
                    notes.append(
                        f"Practice Tip: The challenge asks to solve this without `{fn[:-1]}()`. "
                        "Try writing the manual loop to strengthen your logic!"
                    )

    if not notes:
        notes.append("Looks clean and readable!")
    return notes
