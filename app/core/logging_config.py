# logging_config.py
import logging
from logging.config import dictConfig


class MaxLevelFilter(logging.Filter):
    """Filtre qui n'accepte que les logs strictement inférieurs à un niveau donné."""

    def __init__(self, max_level: int = logging.WARNING) -> None:
        super().__init__()
        self.max_level = max_level

    def filter(self, record: logging.LogRecord) -> bool:
        return record.levelno < self.max_level


def setup_logging() -> None:
    """Configure le routage des logs (< WARNING sur stdout, >= WARNING sur stderr)."""
    dictConfig(
        {
            "version": 1,
            "disable_existing_loggers": False,
            "formatters": {
                "standard": {"format": "[%(correlation_id)s] %(asctime)s - %(name)s - %(levelname)s - %(message)s"}
            },
            "filters": {
                "correlation_id": {
                    "()": "asgi_correlation_id.CorrelationIdFilter",
                    "uuid_length": 32,
                    "default_value": "-",
                },
                "stdout_only": {
                    "()": MaxLevelFilter,
                    "max_level": logging.WARNING,
                },
            },
            "handlers": {
                "console_stdout": {
                    "class": "logging.StreamHandler",
                    "stream": "ext://sys.stdout",
                    "formatter": "standard",
                    "level": "DEBUG",
                    "filters": ["correlation_id", "stdout_only"],
                },
                "console_stderr": {
                    "class": "logging.StreamHandler",
                    "stream": "ext://sys.stderr",
                    "formatter": "standard",
                    "level": "WARNING",
                    "filters": ["correlation_id"],
                },
            },
            "loggers": {
                "": {  # logger racine
                    "handlers": ["console_stdout", "console_stderr"],
                    "level": "DEBUG",
                    "propagate": False,
                },
                "uvicorn.error": {
                    "level": "INFO",
                    "handlers": ["console_stdout", "console_stderr"],
                    "propagate": False,
                },
                "uvicorn.access": {
                    "level": "INFO",
                    "handlers": ["console_stdout", "console_stderr"],
                    "propagate": False,
                },
            },
        }
    )
