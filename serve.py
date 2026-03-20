"""decodGear server entry point — adds project root to sys.path then starts uvicorn."""
import sys
import os

# Ensure project root is on path regardless of working directory
ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import uvicorn

if __name__ == "__main__":
    uvicorn.run(
        "decodgear.api:app",
        host="127.0.0.1",
        port=8000,
        reload=False,
        log_level="warning",
    )
