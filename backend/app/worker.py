"""Worker entry point: `python -m app.worker --queue cpu|heavy` (the same codebase as the API).

On ECS Fargate it serves the `cpu` queue; on AWS Batch (Spot, GPU) the `heavy` queue. SIGTERM — a
Spot reclaim notice or a deploy — stops the loop between messages; an in-flight job's message is
left to reappear and resume from its last checkpoint."""

from __future__ import annotations

import argparse
import asyncio
import logging
import signal

from app.clients.queue import get_queue
from app.core import logging as applog
from app.core.db import dispose
from app.jobs import handlers  # noqa: F401  (registers every handler)
from app.jobs.runner import JobRunner


async def main(queue_name: str) -> None:
    applog.configure()
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)
    runner = JobRunner(get_queue(), queue_name)
    logging.getLogger(__name__).info("worker started on queue %s", queue_name)
    task = asyncio.create_task(runner.run_forever(stop))
    await stop.wait()
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass
    await dispose()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--queue", choices=["cpu", "heavy"], default="cpu")
    asyncio.run(main(p.parse_args().queue))
