"""No user data in the server logs.

The app writes no log of its own and never logs request bodies (parcels, projects). The one log that
sees user input is uvicorn's access log, which prints each request line: GET query strings carry the
search text (/api/search?q=...) and quote words. By default the query string is replaced by
"?[redacted]" before the line is written. LOG_QUERIES=true in .env turns this off (debugging only).
"""
import logging

REDACTED = "?[redacted]"


def redact_path(path: str) -> str:
    return path.split("?", 1)[0] + REDACTED if "?" in path else path


class RedactQueryFilter(logging.Filter):
    """uvicorn.access records: args = (client, method, path_with_query, http_version, status)."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) >= 3 and isinstance(args[2], str):
            record.args = (*args[:2], redact_path(args[2]), *args[3:])
        return True


def install(log_queries: bool) -> None:
    logger = logging.getLogger("uvicorn.access")
    if not log_queries and not any(isinstance(f, RedactQueryFilter) for f in logger.filters):
        logger.addFilter(RedactQueryFilter())
