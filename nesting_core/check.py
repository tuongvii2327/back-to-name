"""Command line for the checker (the checker itself is nesting_core.checker).

    python -m nesting_core.check input.json output.json

Kept apart from nesting_core.checker so `-m` does not run a module the package already imported.
Import the checker from nesting_core.checker (or `from nesting_core import check`), not from here.
"""

import sys

from .checker import check

__all__ = ["main"]


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2:
        print("usage: python -m nesting_core.check input.json output.json", file=sys.stderr)
        return 2
    report = check(argv[0], argv[1])
    print(
        f"valid={report['valid']}  n={report['n']}  WA={report['WA']:.4f}  "
        f"utilization={report['utilization']:.6f}  errors={len(report['errors'])}"
    )
    for err in report["errors"][:50]:
        print("  ", err)
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
