"""One-click start on any computer (Windows, Linux, macOS): `python run.py` or double-click start.bat.

First run: creates .venv next to this file and installs the dependencies (needs internet once,
a few minutes). Later runs start immediately. All arguments are passed to app.py, e.g.
`python run.py --engine fake` for a demo with simulated cameras.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tomllib
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
PY = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
STAMP = VENV / ".installed"


def main() -> int:
    if sys.version_info[:2] != (3, 12):
        print(f"Python 3.12 is needed (this is {sys.version.split()[0]}). Install it from python.org "
              "and run this file with it (Windows: py -3.12 run.py).")
        return 1
    deps = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    if not PY.exists():
        print("First start: creating .venv ...")
        venv.create(VENV, with_pip=True)
    if not STAMP.exists() or STAMP.read_text(encoding="utf-8") != deps:
        print("Installing dependencies (one time, a few minutes) ...")
        if subprocess.call([str(PY), "-m", "pip", "--version"], stdout=subprocess.DEVNULL) != 0:
            subprocess.check_call([str(PY), "-m", "ensurepip", "--upgrade"])
        subprocess.check_call([str(PY), "-m", "pip", "install", "--upgrade", "pip"])
        reqs = tomllib.loads(deps)["project"]["dependencies"]
        subprocess.check_call([str(PY), "-m", "pip", "install", *reqs])
        STAMP.write_text(deps, encoding="utf-8")
    return subprocess.call([str(PY), str(ROOT / "app.py"), *sys.argv[1:]], cwd=ROOT)


if __name__ == "__main__":
    sys.exit(main())
