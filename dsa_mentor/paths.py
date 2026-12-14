"""Runtime path and Python interpreter resolution (works both from source and PyInstaller .exe)."""

from pathlib import Path
import sys


def get_app_dir() -> Path:
    """Return the writable base directory (next to .exe when frozen, or repo root)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def get_python_executable() -> str | None:
    """Return sys.executable when running from source, or None when frozen in .exe."""
    if getattr(sys, "frozen", False):
        return None
    return sys.executable
