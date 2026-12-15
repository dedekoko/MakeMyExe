"""Tiny windowed test program for the bootloader proof.

Writes "ok <python version>" to the file named by the MME_MARKER environment variable, then exits 0.
A --windowed build has no console, so the marker file is how the proof script knows the program ran.
"""
import os
import sys

marker = os.environ.get("MME_MARKER")
if marker:
    with open(marker, "w", encoding="utf-8") as f:
        f.write(f"ok {sys.version.split()[0]} frozen={getattr(sys, 'frozen', False)}")
sys.exit(0)
