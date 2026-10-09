"""Load only handlers needed by a worker queue; importing the API never loads ML runtimes."""

from importlib import import_module

_CPU_HANDLERS = ("agent_run", "batch_screen", "docking", "generation", "purge", "render", "report", "validation")
_HEAVY_HANDLERS = ("docking", "render", "training")
_RETRO_HANDLERS = ("retrosynthesis",)


def register_for_queue(queue: str) -> None:
    """Register handlers for one worker queue without importing heavyweight ML on CPU workers."""
    if queue == "cpu":
        names = _CPU_HANDLERS
    elif queue == "heavy":
        names = _HEAVY_HANDLERS
    elif queue == "retro":
        names = _RETRO_HANDLERS
    else:
        raise ValueError(f"unsupported worker queue {queue!r}")
    for name in names:
        import_module(f"app.jobs.handlers.{name}")


def register_all() -> None:
    """Register every handler for integration tests and tools that intentionally run all kinds."""
    for name in (*_CPU_HANDLERS, *_HEAVY_HANDLERS, *_RETRO_HANDLERS):
        import_module(f"app.jobs.handlers.{name}")
