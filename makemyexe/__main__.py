"""Entry point: with arguments runs the CLI, without arguments opens the GUI.

MakeMyExe.exe is a windowed (GUI-subsystem) program, so a double-click never opens a console window
(hiding one afterwards does not work with Windows Terminal). For the CLI it writes to the console of
whoever started it (AttachConsole), or to the pipe/file its output was redirected to. A windowed program
does not make the shell wait, so scripts that need the exit code pipe it:  & MakeMyExe.exe build x.py | Out-Host
"""
import os
import sys


def _attach_parent_console() -> None:
    """Gives the CLI a stdout/stderr when the frozen windowed exe has none."""
    if sys.stdout is not None and sys.stderr is not None:
        return  # output redirected to a pipe or file: already usable
    if sys.platform == "win32" and __import__("ctypes").windll.kernel32.AttachConsole(-1):  # ATTACH_PARENT_PROCESS
        out = open("CONOUT$", "w", encoding="utf-8", errors="replace", buffering=1)
        sys.stdout = sys.stdout or out
        sys.stderr = sys.stderr or out
        sys.stdout.write("\n")  # the shell already printed its prompt: start on a fresh line
    else:
        devnull = open(os.devnull, "w")
        sys.stdout = sys.stdout or devnull
        sys.stderr = sys.stderr or devnull


def main() -> int:
    args = sys.argv[1:]
    if args:
        _attach_parent_console()
        from .cli import main as cli_main
        return cli_main(args)
    from .gui import main as gui_main
    return gui_main()


if __name__ == "__main__":
    sys.exit(main())
