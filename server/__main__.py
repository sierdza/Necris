import argparse

import uvicorn

from server.app import ServerConfig, create_app
from server.logs import logging_config


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m server", description="Start the relay server.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--db", default="messenger-server.sqlite3", help="SQLite database file")
    parser.add_argument("--ssl-certfile", default=None)
    parser.add_argument("--ssl-keyfile", default=None)
    args = parser.parse_args(argv)

    uvicorn.run(
        create_app(ServerConfig(db_path=args.db)),
        host=args.host,
        port=args.port,
        access_log=False,
        log_config=logging_config(),
        ssl_certfile=args.ssl_certfile,
        ssl_keyfile=args.ssl_keyfile,
    )


if __name__ == "__main__":
    main()
