"""PyInstaller entry for MakeMyExe.exe (the package uses relative imports, so it is started from here)."""
import sys

from makemyexe.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
