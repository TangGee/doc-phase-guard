#!/usr/bin/env python3
"""Wrapper for the bundled Doc Phase Guard hook runtime."""

from __future__ import annotations

import runpy
from pathlib import Path


if __name__ == "__main__":
    runtime = Path(__file__).resolve().parents[1] / "lib" / "doc_phase_guard_hook.py"
    runpy.run_path(str(runtime), run_name="__main__")
