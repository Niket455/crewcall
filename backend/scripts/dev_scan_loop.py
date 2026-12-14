"""Dev stand-in for pg_cron: call POST /internal/scan every minute.

In production, pg_cron (infra/supabase/cron.sql) calls the same endpoint from outside the app
with the same secret, so this exercises exactly the production path. It lives outside FastAPI on
purpose: `uvicorn --reload` restarts the app on every save, and an in-app loop would restart or
double up each time.

Run from backend/, next to the API (Ctrl+C stops it):
    python scripts/dev_scan_loop.py                 # every 60 s against http://localhost:8000
    python scripts/dev_scan_loop.py --once          # one scan, then exit
    python scripts/dev_scan_loop.py --every 10 --api http://localhost:8001
"""

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # so `app` imports from backend/

from app.config import get_settings  # noqa: E402


def scan_once(api: str, secret: str) -> str:
    request = urllib.request.Request(
        f"{api.rstrip('/')}/internal/scan",
        method="POST",
        headers={"X-Internal-Secret": secret},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            body = json.loads(response.read())
    except urllib.error.HTTPError as error:
        return f"API said {error.code}: {error.read().decode(errors='replace')[:200]}"
    except (urllib.error.URLError, TimeoutError) as error:
        return f"API not reachable ({error}); is uvicorn running?"
    if body["skipped"]:
        return "skipped (another scan was running)"
    created = ", ".join(f"{kind} {n}" for kind, n in body["created"].items() if n) or "nothing new"
    return f"{created} ({body['took_ms']} ms)"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--api", default="http://localhost:8000", help="FastAPI base URL")
    parser.add_argument("--every", type=float, default=60, help="seconds between scans")
    parser.add_argument("--once", action="store_true", help="scan once and exit")
    args = parser.parse_args()

    settings = get_settings()
    if settings.app_env == "prod":
        sys.exit("This is a dev tool; production uses pg_cron.")

    while True:
        print(f"{datetime.now():%H:%M:%S}  scan: {scan_once(args.api, settings.internal_secret)}")
        if args.once:
            return
        try:
            time.sleep(args.every)
        except KeyboardInterrupt:
            print("stopped")
            return


if __name__ == "__main__":
    main()
