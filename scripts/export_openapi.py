"""Write the API v1 contract to ``docs/openapi.json``, or check that the committed contract matches the code.

python scripts/export_openapi.py            # write
python scripts/export_openapi.py --check    # CI: fail if the code and the committed contract differ
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

CONTRACT = ROOT / "docs" / "openapi.json"


def contract() -> str:
    from kplatform.api import create_app
    from kplatform.keys import KeyDirectory

    app = create_app(platform=None, directory=KeyDirectory([]))  # type: ignore[arg-type] - routes only
    return json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--path", type=Path, default=CONTRACT)
    args = parser.parse_args(argv)
    current = contract()
    if args.check:
        committed = args.path.read_text(encoding="utf-8").replace("\r\n", "\n") if args.path.exists() else ""
        if committed != current:
            print(f"FAIL  {args.path.name} differs from the code; run scripts/export_openapi.py", file=sys.stderr)
            return 1
        print(f"{args.path.name} matches the code")
        return 0
    args.path.write_text(current, encoding="utf-8", newline="\n")
    print(f"wrote {args.path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
