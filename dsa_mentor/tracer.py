"""Subprocess line-by-line Python execution tracer using sys.settrace."""

from dataclasses import dataclass
import io
import json
import subprocess
import sys
from typing import Any, Dict, List

from .paths import get_python_executable


@dataclass
class TraceStep:
    """One executed line snapshot."""

    line_no: int
    code_line: str
    locals_repr: Dict[str, Any]
    stdout: str


@dataclass
class TraceResult:
    """Complete trace output for user code."""

    steps: List[TraceStep]
    error: str = ""
    truncated: bool = False


_TRACE_DRIVER = r'''
import io, json, sys

code = sys.stdin.read()
stdin_data = sys.argv[1]
max_steps = int(sys.argv[2])

lines = code.splitlines()
steps = []
truncated = False
out_buf = io.StringIO()

def serialize_val(v, depth=0):
    if depth > 2:
        return repr(v)
    if v is None or isinstance(v, (bool, int, float, str)):
        return v
    if isinstance(v, (list, tuple)):
        return [serialize_val(x, depth + 1) for x in v[:20]]
    if isinstance(v, set):
        return sorted([serialize_val(x, depth + 1) for x in list(v)[:20]], key=str)
    if isinstance(v, dict):
        return {str(k): serialize_val(val, depth + 1) for k, val in list(v.items())[:15]}
    if hasattr(v, "val") and hasattr(v, "next"):
        # Linked list node chain
        chain = []
        cur, seen = v, set()
        while cur is not None and id(cur) not in seen and len(chain) < 12:
            seen.add(id(cur))
            chain.append(serialize_val(cur.val, depth + 1))
            cur = cur.next
        return {"__type__": "linked_list", "values": chain, "cycle": cur is not None}
    if hasattr(v, "val") and hasattr(v, "left") and hasattr(v, "right"):
        def ser_tree(n, d=0):
            if n is None or d > 4:
                return None
            return {"v": serialize_val(n.val, depth + 1), "l": ser_tree(n.left, d + 1), "r": ser_tree(n.right, d + 1)}
        return {"__type__": "tree", "root": ser_tree(v)}
    return repr(v)

def tracer(frame, event, arg):
    global truncated
    if frame.f_code.co_filename != "<user_code>":
        return None
    if event in ("line", "return"):
        if len(steps) >= max_steps:
            truncated = True
            return None
        ln = frame.f_lineno
        src = "(end of program)" if event == "return" else (lines[ln - 1] if 1 <= ln <= len(lines) else "")
        loc = {}
        for k, val in frame.f_locals.items():
            if k.startswith("__") or callable(val) or isinstance(val, type):
                continue
            loc[k] = serialize_val(val)
        steps.append({
            "line_no": ln,
            "code_line": src,
            "locals_repr": loc,
            "stdout": out_buf.getvalue(),
        })
    return tracer

sys.stdin = io.StringIO(stdin_data)
sys.stdout = out_buf
err_msg = ""
try:
    compiled = compile(code, "<user_code>", "exec")
    ns = {"__name__": "__main__"}
    sys.settrace(tracer)
    exec(compiled, ns, ns)
except Exception as exc:
    err_msg = f"{type(exc).__name__}: {exc}"
finally:
    sys.settrace(None)

print(json.dumps({"steps": steps, "error": err_msg, "truncated": truncated}), file=sys.__stdout__)
'''


def _trace_in_process(code: str, stdin_text: str, max_steps: int) -> TraceResult:
    """Fallback in-process tracer when running as a frozen .exe without system Python."""
    lines = code.splitlines()
    steps: List[TraceStep] = []
    truncated = False
    out_buf = io.StringIO()

    def serialize_val(v: Any, depth: int = 0) -> Any:
        if depth > 2:
            return repr(v)
        if v is None or isinstance(v, (bool, int, float, str)):
            return v
        if isinstance(v, (list, tuple)):
            return [serialize_val(x, depth + 1) for x in v[:20]]
        if isinstance(v, set):
            return sorted([serialize_val(x, depth + 1) for x in list(v)[:20]], key=str)
        if isinstance(v, dict):
            return {str(k): serialize_val(val, depth + 1) for k, val in list(v.items())[:15]}
        return repr(v)

    def tracer(frame: Any, event: str, _arg: Any) -> Any:
        nonlocal truncated
        if frame.f_code.co_filename != "<user_code>":
            return None
        if event in ("line", "return"):
            if len(steps) >= max_steps:
                truncated = True
                return None
            ln = frame.f_lineno
            src = "(end of program)" if event == "return" else (lines[ln - 1] if 1 <= ln <= len(lines) else "")
            loc = {
                k: serialize_val(val)
                for k, val in frame.f_locals.items()
                if not k.startswith("__") and not callable(val) and not isinstance(val, type)
            }
            steps.append(TraceStep(line_no=ln, code_line=src, locals_repr=loc, stdout=out_buf.getvalue()))
        return tracer

    old_in, old_out = sys.stdin, sys.stdout
    sys.stdin = io.StringIO(stdin_text)
    sys.stdout = out_buf
    err_msg = ""
    try:
        compiled = compile(code, "<user_code>", "exec")
        ns = {"__name__": "__main__"}
        sys.settrace(tracer)
        exec(compiled, ns, ns)
    except Exception as exc:
        err_msg = f"{type(exc).__name__}: {exc}"
    finally:
        sys.settrace(None)
        sys.stdin, sys.stdout = old_in, old_out

    return TraceResult(steps=steps, error=err_msg, truncated=truncated)


def trace_python_code(
    code: str, stdin_text: str = "", max_steps: int = 300, timeout_sec: float = 3.0
) -> TraceResult:
    """Execute Python code in a subprocess (or in-process if frozen) and capture line-by-line states."""
    py_exe = get_python_executable()
    if py_exe is None:
        return _trace_in_process(code, stdin_text, max_steps)
    try:
        completed = subprocess.run(
            [py_exe, "-c", _TRACE_DRIVER, stdin_text, str(max_steps)],
            input=code,
            capture_output=True,
            text=True,
            timeout=timeout_sec,
        )
    except subprocess.TimeoutExpired:
        return TraceResult(steps=[], error=f"Trace timed out after {timeout_sec:.1f}s.")

    if completed.returncode != 0 or not completed.stdout.strip():
        err = completed.stderr.strip() or "Failed to trace code."
        return TraceResult(steps=[], error=err)

    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        return TraceResult(steps=[], error="Could not parse trace output.")

    steps = [
        TraceStep(
            line_no=s["line_no"],
            code_line=s["code_line"],
            locals_repr=s["locals_repr"],
            stdout=s["stdout"],
        )
        for s in payload.get("steps", [])
    ]
    return TraceResult(
        steps=steps,
        error=payload.get("error", ""),
        truncated=bool(payload.get("truncated", False)),
    )
