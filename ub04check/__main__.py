"""Allow `python -m ub04check`."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
