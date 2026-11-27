"""Start the single-workspace Studio on loopback only."""

import argparse

import uvicorn

from .app import create_app


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error("Port must be between 1024 and 65535")
    uvicorn.run(
        create_app(), host="127.0.0.1", port=args.port, access_log=False, proxy_headers=False
    )


if __name__ == "__main__":
    main()
