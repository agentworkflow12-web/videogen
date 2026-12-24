"""Console entry point (videogen.exe)."""
import multiprocessing
import sys

from videogen.cli import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(main())
