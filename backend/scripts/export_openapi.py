"""Write the API's OpenAPI schema to web/openapi.json, the source of the web app's TS types.

    python scripts/export_openapi.py           # (re)write the file
    python scripts/export_openapi.py --check   # CI: fail if the committed file is stale

Committing the file lets web CI generate types without starting the backend, and a stale file
fails backend CI, so an API change can't silently break the front end.
"""

import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # noqa: E402  (needs the path above)

TARGET = BACKEND_DIR.parent / "web" / "openapi.json"


def render() -> str:
    return json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"


def main() -> int:
    schema = render()
    if "--check" in sys.argv:
        current = TARGET.read_text(encoding="utf-8") if TARGET.exists() else ""
        if current != schema:
            print(f"{TARGET} is out of date. Run: python scripts/export_openapi.py")
            return 1
        print(f"{TARGET.name} is up to date.")
        return 0
    TARGET.write_text(schema, encoding="utf-8", newline="\n")
    print(f"Wrote {TARGET}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
