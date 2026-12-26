"""Structured logging configuration and request correlation context."""

from contextvars import ContextVar
from datetime import datetime, timezone
import json
import logging
import sys

request_id_ctx: ContextVar[str] = ContextVar("request_id", default="-")


class RequestContextFilter(logging.Filter):
    """Attach the active request correlation ID to every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_ctx.get()
        return True


class StructuredFormatter(logging.Formatter):
    """Emit structured JSON logs in non-debug mode or readable key-value logs."""

    def __init__(self, json_output: bool = False) -> None:
        super().__init__()
        self.json_output = json_output

    def format(self, record: logging.LogRecord) -> str:
        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
        req_id = getattr(record, "request_id", "-")
        message = record.getMessage()

        if self.json_output:
            payload: dict[str, object] = {
                "timestamp": timestamp,
                "level": record.levelname,
                "logger": record.name,
                "request_id": req_id,
                "message": message,
            }
            if record.exc_info:
                payload["exception"] = self.formatException(record.exc_info)
            return json.dumps(payload, default=str)

        base = f"{timestamp} | {record.levelname:<8} | req={req_id} | {record.name} | {message}"
        if record.exc_info:
            return f"{base}\n{self.formatException(record.exc_info)}"
        return base


def configure_logging(level: str = "INFO", json_output: bool = False) -> None:
    """Configure structured logging handlers and filters."""
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(StructuredFormatter(json_output=json_output))
    handler.addFilter(RequestContextFilter())

    logging.basicConfig(
        level=numeric_level,
        handlers=[handler],
        force=True,
    )
