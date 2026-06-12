from __future__ import annotations

import asyncio

from apps.api.queue import get_redis, worker_loop
from bare_agent import get_logger

log = get_logger(__name__)


def main() -> None:
    log.info("worker_started")
    asyncio.run(worker_loop(get_redis()))


if __name__ == "__main__":
    main()
