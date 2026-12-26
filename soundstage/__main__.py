"""``python -m soundstage``: the command line where the ``soundstage`` program is not on ``PATH``."""

import sys

from soundstage.cli import main

if __name__ == "__main__":
    sys.exit(main())
