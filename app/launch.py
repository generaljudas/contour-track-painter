"""Launch the Windows desktop application."""
import os
import subprocess
from pathlib import Path

def main():
    app=Path(__file__).resolve().parent
    exe=app/"Contour.exe"
    if not exe.exists():
        raise RuntimeError("Contour.exe is missing. Run PrepareNative.exe once.")
    return subprocess.call([str(exe)],cwd=app)
if __name__=="__main__":raise SystemExit(main())
