"""Unpack the libraries in vendor/ into a folder, without pip.

Usage: unpack.py VENDOR TARGET [MACHINE]      (MACHINE: x86_64 or aarch64)
"""

import platform
import shutil
import sys
import zipfile
from pathlib import Path

RUN = """import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tareas.cli import main
raise SystemExit(main())
"""


def main() -> int:
    vendor, target = Path(sys.argv[1]), Path(sys.argv[2])
    machine = sys.argv[3] if len(sys.argv) > 3 else platform.machine()
    wheels = [w for w in sorted(vendor.glob("*.whl")) if not w.name.startswith("pip-")]
    wheels = [w for w in wheels if w.name.endswith("-any.whl") or machine in w.name]
    # Pillow is tied to one Python version. Packages for other machines use the system's copy instead.
    python = f"-cp{sys.version_info[0]}{sys.version_info[1]}-"
    wheels = [w for w in wheels if not w.name.startswith("pillow-") or (python in w.name and len(sys.argv) <= 3)]
    if not any(w.name.startswith("psutil-") for w in wheels):
        print(f"vendor/ no incluye psutil para {machine}", file=sys.stderr)
        return 1
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)
    for wheel in wheels:
        with zipfile.ZipFile(wheel) as archive:
            archive.extractall(target)
    (target / "run.py").write_text(RUN)
    return 0


raise SystemExit(main())
