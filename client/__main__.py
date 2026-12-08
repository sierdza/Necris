import sys
from pathlib import Path

from client.gui.self_test import SELF_TEST_FLAG


def main(argv: list[str]) -> int:
    if len(argv) == 3 and argv[1] == SELF_TEST_FLAG:
        from client.gui.self_test import run_self_test

        return run_self_test(Path(argv[2]))
    from client.gui.app import run

    return run(argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
