"""Windowed entry point (VideoGen.exe): double-click to open the window."""
import multiprocessing
import sys

if __name__ == "__main__":
    multiprocessing.freeze_support()
    from videogen.gui import main
    main()
