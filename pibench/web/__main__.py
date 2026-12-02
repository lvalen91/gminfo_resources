"""`python -m pibench.web` -- run the web client with uvicorn (requires fastapi + uvicorn)."""
from __future__ import annotations

import os
import sys


def main() -> int:
    try:
        import uvicorn
    except ImportError:
        print("pibench.web needs fastapi + uvicorn: pip install -r pibench/requirements.txt",
              file=sys.stderr)
        return 1
    host = os.environ.get("PIBENCH_WEB_HOST", "127.0.0.1")
    port = int(os.environ.get("PIBENCH_WEB_PORT", "8088"))
    uvicorn.run("pibench.web.app:app", host=host, port=port, log_level="info")
    return 0


if __name__ == "__main__":
    sys.exit(main())
