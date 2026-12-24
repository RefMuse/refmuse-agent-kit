"""Module entrypoint for `python -m refmuse_cli`."""

import sys

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
