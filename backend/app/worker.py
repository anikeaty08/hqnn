"""Worker entry point: `python -m app.worker --queue cpu|heavy` (the same codebase as the API).

On ECS Fargate it serves the `cpu` queue; on AWS Batch (Spot, GPU) the `heavy` queue. SIGTERM — a
Spot reclaim notice or a deploy — stops the loop between messages; an in-flight job's message is
left to reappear and resume from its last checkpoint."""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import signal
import contextlib
from pathlib import Path
import uuid

from app.clients.queue import get_queue
from app.core import logging as applog
from app.core.db import dispose
from app.jobs import handlers
from app.jobs.runner import JobRunner


async def main(queue_name: str, job_id: uuid.UUID | None = None) -> None:
    from app.config import get_settings

    if job_id is not None and queue_name != "heavy":
        raise ValueError("one-shot job IDs are supported only by the AWS Batch heavy worker")
    if queue_name == "heavy" and get_settings().queue_backend == "aws" and job_id is None:
        raise RuntimeError("AWS Batch heavy workers must be started with --job-id")
    if queue_name == "retro":
        config = os.environ.get("AIZYNTH_CONFIG", "")
        if not config or not Path(config).is_file():
            raise RuntimeError("retro worker requires AIZYNTH_CONFIG to point at an installed config.yml")
        try:
            import aizynthfinder  # noqa: F401
        except ImportError as exc:
            raise RuntimeError("retro worker image must install the 'retro' extra (AiZynthFinder)") from exc
    handlers.register_for_queue(queue_name)
    applog.configure()
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)
    runner = JobRunner(get_queue(), queue_name)
    try:
        if job_id is not None:
            logger = logging.getLogger(__name__)
            logger.info("running AWS Batch job %s", job_id)
            task = asyncio.create_task(runner.run_job(job_id))
            stopped = asyncio.create_task(stop.wait())
            done, _ = await asyncio.wait((task, stopped), return_when=asyncio.FIRST_COMPLETED)
            if task in done:
                stopped.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await stopped
                logger.info("AWS Batch job %s finished: %s", job_id, await task)
                return
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
            raise RuntimeError("AWS Batch job interrupted; released for a Spot retry")

        logging.getLogger(__name__).info("worker started on queue %s", queue_name)
        task = asyncio.create_task(runner.run_forever(stop))
        await stop.wait()
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
    finally:
        await dispose()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--queue", choices=["cpu", "heavy", "retro"], default="cpu")
    p.add_argument("--job-id", type=uuid.UUID)
    args = p.parse_args()
    asyncio.run(main(args.queue, args.job_id))
