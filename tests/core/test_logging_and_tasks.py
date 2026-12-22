import asyncio
import io
import logging
import sys
from unittest.mock import AsyncMock

import pytest

from app.core import tasks
from app.core.logging_config import MaxLevelFilter, setup_logging


pytestmark = pytest.mark.unit


def test_max_level_filter():
    filt = MaxLevelFilter(max_level=logging.WARNING)
    info_record = logging.LogRecord("test", logging.INFO, __file__, 1, "info", (), None)
    warn_record = logging.LogRecord("test", logging.WARNING, __file__, 1, "warn", (), None)
    assert filt.filter(info_record) is True
    assert filt.filter(warn_record) is False


def test_setup_logging_routes_levels_to_stdout_and_stderr(monkeypatch):
    stdout_buf = io.StringIO()
    stderr_buf = io.StringIO()

    watched_names = ("", "uvicorn.error", "uvicorn.access")
    saved_state = {}
    for name in watched_names:
        logger = logging.getLogger(name)
        saved_state[name] = (logger.handlers[:], logger.level, logger.propagate)

    try:
        monkeypatch.setattr(sys, "stdout", stdout_buf)
        monkeypatch.setattr(sys, "stderr", stderr_buf)

        setup_logging()

        app_logger = logging.getLogger("tests.routing")
        uvicorn_err = logging.getLogger("uvicorn.error")
        uvicorn_acc = logging.getLogger("uvicorn.access")

        app_logger.debug("msg-debug")
        app_logger.info("msg-info")
        uvicorn_acc.info("msg-access-info")
        uvicorn_err.info("msg-uvicorn-info")

        app_logger.warning("msg-warning")
        app_logger.error("msg-error")
        uvicorn_err.error("msg-uvicorn-error")
        app_logger.critical("msg-critical")

        out = stdout_buf.getvalue()
        err = stderr_buf.getvalue()

        for expected_out in ("msg-debug", "msg-info", "msg-access-info", "msg-uvicorn-info"):
            assert expected_out in out
            assert expected_out not in err

        for expected_err in ("msg-warning", "msg-error", "msg-uvicorn-error", "msg-critical"):
            assert expected_err in err
            assert expected_err not in out
    finally:
        for name, (handlers, level, propagate) in saved_state.items():
            logger = logging.getLogger(name)
            logger.handlers = handlers
            logger.setLevel(level)
            logger.propagate = propagate


@pytest.mark.asyncio
async def test_clean_expired_tokens_retries_with_backoff_and_recovers(monkeypatch, caplog):
    attempts = 0

    async def fake_run_cleanup_once():
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            raise RuntimeError("Postgres waking up")
        return 1, 2

    sleep_calls: list[float] = []

    async def fake_sleep(seconds: float):
        sleep_calls.append(seconds)
        if seconds == 86400:
            raise asyncio.CancelledError

    monkeypatch.setattr(tasks, "run_cleanup_once", fake_run_cleanup_once)
    monkeypatch.setattr(tasks.asyncio, "sleep", fake_sleep)

    with caplog.at_level(logging.WARNING, logger=tasks.logger.name):
        with pytest.raises(asyncio.CancelledError):
            await tasks.clean_expired_tokens_and_sessions(
                interval_seconds=86400,
                retry_delays=(2.0, 5.0, 10.0),
            )

    assert attempts == 3
    assert sleep_calls == [2.0, 5.0, 86400]
    assert [r.levelno for r in caplog.records if r.name == tasks.logger.name] == [logging.WARNING, logging.WARNING]


@pytest.mark.asyncio
async def test_clean_expired_tokens_falls_back_to_interval_after_exhausted_retries(monkeypatch, caplog):
    fake_run = AsyncMock(side_effect=RuntimeError("DB unreachable"))
    sleep_calls: list[float] = []

    async def fake_sleep(seconds: float):
        sleep_calls.append(seconds)
        if seconds == 86400:
            raise asyncio.CancelledError

    monkeypatch.setattr(tasks, "run_cleanup_once", fake_run)
    monkeypatch.setattr(tasks.asyncio, "sleep", fake_sleep)

    with caplog.at_level(logging.WARNING, logger=tasks.logger.name):
        with pytest.raises(asyncio.CancelledError):
            await tasks.clean_expired_tokens_and_sessions(
                interval_seconds=86400,
                retry_delays=(1.0, 2.0),
            )

    assert fake_run.await_count == 3
    assert sleep_calls == [1.0, 2.0, 86400]
    levels = [r.levelno for r in caplog.records if r.name == tasks.logger.name]
    assert levels == [logging.WARNING, logging.WARNING, logging.ERROR]
