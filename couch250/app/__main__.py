"""Allow ``python -m app`` to start the allocator."""

import sys

from .main import main

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
