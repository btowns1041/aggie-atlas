"""python -m web [port]: run the app on this computer only."""

import sys

import uvicorn

if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    # 127.0.0.1 means other computers on the network cannot open it.
    uvicorn.run("web.app:app", host="127.0.0.1", port=port)
