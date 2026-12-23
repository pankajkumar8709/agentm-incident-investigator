"""python -m api  -> uvicorn on :8000"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def main() -> None:
    import uvicorn
    uvicorn.run("api.app:create_app", factory=True, host=os.environ.get("API_HOST", "127.0.0.1"),
                port=int(os.environ.get("API_PORT", "8000")), log_level="info")


if __name__ == "__main__":
    main()
