"""Runtime path and Python interpreter resolution (works both from source and PyInstaller .exe)."""

from pathlib import Path
import shutil
import sys


def get_app_dir() -> Path:
    """Return the writable base directory (next to .exe when frozen, or repo root)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def get_python_executable() -> str | None:
    """Return a Python interpreter path for subprocesses, or None if frozen without system Python."""
    if not getattr(sys, "frozen", False):
        return sys.executable
    return shutil.which("python") or shutil.which("python3")
