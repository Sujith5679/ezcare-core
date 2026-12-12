"""Run the local backend using the privacy-preserving logging defaults."""

import logging

import uvicorn

from ezcare_core.config import Settings
from ezcare_core.main import create_app


def main() -> None:
    settings = Settings()
    logging.basicConfig(level=settings.log_level, format="%(levelname)s %(name)s %(message)s")
    uvicorn.run(create_app(settings), host="127.0.0.1", port=settings.port, access_log=False)


if __name__ == "__main__":
    main()
