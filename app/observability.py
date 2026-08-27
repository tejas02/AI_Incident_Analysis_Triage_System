"""Logging + per-stage timing.

Single source of both: every capability wraps each pipeline stage in
`stage_timer(...)`, which logs start/finish and records elapsed milliseconds into
a dict returned to the caller as `timingsMs`. This is how a support engineer can
watch the pipeline live and see where time goes.
"""

from __future__ import annotations

import logging
import time
from contextlib import contextmanager

_CONFIGURED = False


def configure_logging(level: str = "INFO") -> None:
    """Configure stdlib logging once. Idempotent so API and CLI can both call it."""
    global _CONFIGURED
    if _CONFIGURED:
        return
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    _CONFIGURED = True


@contextmanager
def stage_timer(name: str, timings: dict[str, float], logger: logging.Logger):
    """Time one stage, log its start/finish, and store elapsed ms in `timings`."""
    logger.info("stage %s start", name)
    start = time.perf_counter()
    try:
        yield
    finally:
        # Record even if the stage raised, so partial timings are still visible.
        elapsed_ms = round((time.perf_counter() - start) * 1000, 3)
        timings[name] = elapsed_ms
        logger.info("stage %s done in %sms", name, elapsed_ms)
