from __future__ import annotations

import pathlib
import sys


def main() -> int:
    repo_root = pathlib.Path(__file__).resolve().parent
    src_dir = repo_root / "src"
    if str(src_dir) not in sys.path:
        sys.path.insert(0, str(src_dir))

    from welltempsim.app import main as app_main

    return app_main()


if __name__ == "__main__":
    raise SystemExit(main())
