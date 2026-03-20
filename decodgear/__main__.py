"""Entry point: python -m decodgear [command]

If called with no arguments, starts the API server on port 8000.
"""

import sys

if __name__ == "__main__":
    if len(sys.argv) == 1:
        sys.argv.append("serve")
    from decodgear.cli import main
    main()
