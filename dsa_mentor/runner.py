"""Safe subprocess Python code runner and mentor-style test-case evaluator."""

from dataclasses import dataclass
import io
import subprocess
import threading
import traceback
from typing import List

from .curriculum import TestCase
from .paths import get_python_executable


_MENTOR_ERROR_TIPS = {
    "SyntaxError": (
        "Mentor Tip: Check for missing colons `:` after `if`/`elif`/`else`/`for`/`def`, "
        "unclosed quotes/parentheses, or capitalized keywords like `If` instead of `if`."
    ),
    "IndentationError": (
        "Mentor Tip: Python uses 4 spaces to group code inside `if`, `else`, `for`, `while`, "
        "and `def`. Make sure lines in the same block align."
    ),
    "NameError": (
        "Mentor Tip: You used a variable or function name before defining it, or misspelled it "
        "(Python is case-sensitive!)."
    ),
    "ValueError": (
        "Mentor Tip: `int(...)` received text that isn't a whole number, or your input format "
        "didn't match what `input()` read."
    ),
    "EOFError": (
        "Mentor Tip: Your code called `input()` more times than lines provided in Custom Input."
    ),
    "IndexError": (
        "Mentor Tip: You tried to access a list/string index that is out of range. "
        "Check `len(...)` and 0-based indexing."
    ),
    "ZeroDivisionError": (
        "Mentor Tip: You divided or took `%` by zero. Check your denominator!"
    ),
}


@dataclass
class RunResult:
    """Result of a single Python code execution."""

    stdout: str
    stderr: str
    returncode: int
    timed_out: bool = False
    mentor_tip: str = ""


@dataclass
class TestResult:
    """Result of evaluating user code against one TestCase."""

    description: str
    stdin: str
    expected: str
    actual: str
    passed: bool
    stderr: str = ""
    mentor_tip: str = ""


def _extract_mentor_tip(stderr: str) -> str:
    """Return a beginner-friendly hint matching the Python exception in stderr."""
    for err_name, tip in _MENTOR_ERROR_TIPS.items():
        if err_name in stderr:
            return tip
    return ""


def _normalize_output(text: str) -> str:
    """Normalize line endings and strip trailing whitespace for comparison."""
    lines = [line.rstrip() for line in text.replace("\r\n", "\n").strip().split("\n")]
    return "\n".join(lines).strip()


def _run_in_process(code: str, stdin_text: str, timeout_sec: float) -> RunResult:
    """Fallback execution inside a worker thread with step-limit guard for infinite loops."""
    out_buf = io.StringIO()
    err_buf = io.StringIO()
    state = {"rc": 0, "timed_out": False}
    max_steps = 250_000

    def _target() -> None:
        import sys as _sys

        steps = 0

        def _guard(frame: object, event: str, _arg: object) -> object:
            nonlocal steps
            if event == "line":
                steps += 1
                if steps > max_steps:
                    raise TimeoutError("Infinite loop stopped (exceeded 250,000 steps).")
            return _guard

        old_in, old_out, old_err = _sys.stdin, _sys.stdout, _sys.stderr
        _sys.stdin = io.StringIO(stdin_text)
        _sys.stdout = out_buf
        _sys.stderr = err_buf
        try:
            ns = {"__name__": "__main__"}
            compiled = compile(code, "<user_code>", "exec")
            _sys.settrace(_guard)
            exec(compiled, ns, ns)
        except TimeoutError as exc:
            state["rc"] = -1
            state["timed_out"] = True
            err_buf.write(str(exc))
        except Exception:
            state["rc"] = 1
            traceback.print_exc(file=err_buf)
        finally:
            _sys.settrace(None)
            _sys.stdin, _sys.stdout, _sys.stderr = old_in, old_out, old_err

    t = threading.Thread(target=_target, daemon=True)
    t.start()
    t.join(timeout_sec)
    if t.is_alive() or state["timed_out"]:
        return RunResult(
            stdout=out_buf.getvalue(),
            stderr=err_buf.getvalue() or f"Execution timed out after {timeout_sec:.1f}s.",
            returncode=-1,
            timed_out=True,
            mentor_tip=(
                "Mentor Tip: Your code entered an infinite loop. Check your `while` condition "
                "and make sure the loop variable (like `n //= 10`) is actually changing!"
            ),
        )
    stderr_str = err_buf.getvalue()
    tip = _extract_mentor_tip(stderr_str) if state["rc"] != 0 else ""
    return RunResult(
        stdout=out_buf.getvalue(),
        stderr=stderr_str,
        returncode=state["rc"],
        timed_out=False,
        mentor_tip=tip,
    )


def run_python_code(code: str, stdin_text: str = "", timeout_sec: float = 3.0) -> RunResult:
    """Execute Python source code in an isolated subprocess (or in-process fallback if frozen)."""
    py_exe = get_python_executable()
    if py_exe is None:
        return _run_in_process(code, stdin_text, timeout_sec)
    try:
        completed = subprocess.run(
            [py_exe, "-c", code],
            input=stdin_text,
            capture_output=True,
            text=True,
            timeout=timeout_sec,
        )
        tip = _extract_mentor_tip(completed.stderr) if completed.returncode != 0 else ""
        return RunResult(
            stdout=completed.stdout,
            stderr=completed.stderr,
            returncode=completed.returncode,
            timed_out=False,
            mentor_tip=tip,
        )
    except subprocess.TimeoutExpired:
        return RunResult(
            stdout="",
            stderr=f"Execution timed out after {timeout_sec:.1f}s.",
            returncode=-1,
            timed_out=True,
            mentor_tip=(
                "Mentor Tip: Your code took too long. Check for an infinite `while` loop "
                "or make sure your loop condition eventually becomes False."
            ),
        )


def evaluate_test_cases(code: str, test_cases: List[TestCase]) -> List[TestResult]:
    """Run user code against all test cases of a lesson."""
    results: List[TestResult] = []
    for tc in test_cases:
        res = run_python_code(code, stdin_text=tc.stdin)
        actual_norm = _normalize_output(res.stdout)
        expected_norm = _normalize_output(tc.expected)
        passed = (res.returncode == 0) and (not res.timed_out) and (actual_norm == expected_norm)
        results.append(
            TestResult(
                description=tc.description,
                stdin=tc.stdin.strip(),
                expected=expected_norm,
                actual=actual_norm,
                passed=passed,
                stderr=res.stderr.strip(),
                mentor_tip=res.mentor_tip,
            )
        )
    return results
