"""`python -m pibench.dashboard` -- run the dashboard with uvicorn (fastapi + uvicorn +
python-multipart). Binds PIBENCH_DASHBOARD_HOST:PIBENCH_DASHBOARD_PORT, default 127.0.0.1:8090."""
from __future__ import annotations

import os
import sys


def main() -> int:
    try:
        import uvicorn
    except ImportError:
        print("pibench.dashboard needs fastapi + uvicorn + python-multipart: "
              "pip install -r pibench/requirements.txt", file=sys.stderr)
        return 1
    host = os.environ.get("PIBENCH_DASHBOARD_HOST", "127.0.0.1")
    port = int(os.environ.get("PIBENCH_DASHBOARD_PORT", "8090"))
    uvicorn.run("pibench.dashboard.app:app", host=host, port=port, log_level="info")
    return 0


if __name__ == "__main__":
    sys.exit(main())
