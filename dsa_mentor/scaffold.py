"""Scaffold (# TODO skeleton) generator and Edge-Case Stress Tester."""

import re
from typing import List

from .models import Lesson, TestCase
from .runner import TestResult, _normalize_output, run_python_code


def build_scaffold(lesson: Lesson) -> str:
    """Create a step-by-step # TODO skeleton from the lesson's starter code and hints."""
    lines = [lesson.starter_code.rstrip(), "", "# --- Step-by-Step Scaffold ---"]
    for idx, hint in enumerate(lesson.hints, start=1):
        lines.append(f"# Step {idx}: {hint}")
        lines.append("# TODO: write code here")
    lines.append("")
    return "\n".join(lines)


def _generate_candidate_inputs(lesson: Lesson) -> List[TestCase]:
    """Generate extra edge-case inputs matching the lesson's input shape."""
    if not lesson.test_cases:
        return []
    sample = lesson.test_cases[0].stdin.strip()
    if not sample or "\n" in sample:
        return []

    tokens = sample.split()
    candidates: List[tuple[str, str]] = []

    # Case A: Single-line space-separated integer array (len >= 3)
    if len(tokens) >= 3 and all(re.fullmatch(r"-?\d+", t) for t in tokens):
        has_neg = any(int(t) < 0 for t in tokens)
        if not has_neg and all(int(t) in (0, 1) for t in tokens):
            candidates = [
                ("0 0 0\n", "All zeros"),
                ("1 1 1\n", "All ones"),
                ("1 0 1 0\n", "Alternating 0/1"),
            ]
        else:
            candidates = [
                ("7\n", "Single element"),
                ("1 2 3 4 5\n", "Already sorted ascending"),
                ("5 4 3 2 1\n", "Reverse sorted descending"),
                ("3 3 3 3\n", "All duplicates"),
                ("-5 -2 -9 -1\n", "All negative numbers"),
            ]
    # Case B: Single integer input
    elif len(tokens) == 1 and re.fullmatch(r"-?\d+", tokens[0]):
        candidates = [
            ("1\n", "Edge case n=1"),
            ("2\n", "Edge case n=2"),
            ("10\n", "Edge case n=10"),
        ]
    # Case C: Single word string
    elif len(tokens) == 1 and tokens[0].isalpha():
        candidates = [
            ("a\n", "Single character"),
            ("aa\n", "Repeated two chars"),
            ("abba\n", "Even-length palindrome"),
        ]

    # Filter out inputs where the reference solution itself errors (domain-invalid)
    valid_cases: List[TestCase] = []
    for stdin_txt, desc in candidates:
        ref = run_python_code(lesson.solution, stdin_text=stdin_txt)
        if ref.returncode == 0 and not ref.timed_out and ref.stdout.strip():
            valid_cases.append(TestCase(stdin_txt, _normalize_output(ref.stdout), desc))
    return valid_cases


def stress_test_lesson(user_code: str, lesson: Lesson) -> List[TestResult]:
    """Run user code against generated edge cases compared with the reference solution."""
    cases = _generate_candidate_inputs(lesson)
    if not cases:
        cases = list(lesson.test_cases)

    results: List[TestResult] = []
    for tc in cases:
        res = run_python_code(user_code, stdin_text=tc.stdin)
        actual = _normalize_output(res.stdout)
        passed = (res.returncode == 0) and (not res.timed_out) and (actual == tc.expected)
        results.append(
            TestResult(
                description=tc.description,
                stdin=tc.stdin.strip(),
                expected=tc.expected,
                actual=actual,
                passed=passed,
                stderr=res.stderr.strip(),
                mentor_tip=res.mentor_tip,
            )
        )
    return results
