"""The access log never shows query strings (search text) unless LOG_QUERIES=true."""
import logging

import app.main  # noqa: F401  installs the filter
from app.core.privacy import REDACTED, RedactQueryFilter, install, redact_path


def _access_record(path):
    return logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1, '%s - "%s %s HTTP/%s" %d',
                             ("127.0.0.1:5000", "GET", path, "1.1", 200), None)


def test_redact_path():
    assert redact_path("/api/search?q=%D8%A7%D8%B1%D8%AA%D8%AF%D8%A7%D8%AF&k=8") == "/api/search" + REDACTED
    assert redact_path("/api/health") == "/api/health"


def test_filter_rewrites_the_access_line():
    rec = _access_record("/api/sources/quote?guide=X&page=3&q=secret")
    assert RedactQueryFilter().filter(rec)
    msg = rec.getMessage()
    assert "secret" not in msg and "/api/sources/quote" + REDACTED in msg and "200" in msg


def test_installed_on_uvicorn_access_by_default(caplog):
    logger = logging.getLogger("uvicorn.access")
    assert any(isinstance(f, RedactQueryFilter) for f in logger.filters)
    install(False)  # idempotent
    assert sum(isinstance(f, RedactQueryFilter) for f in logger.filters) == 1
    with caplog.at_level(logging.INFO, logger="uvicorn.access"):
        logger.info('%s - "%s %s HTTP/%s" %d', "127.0.0.1:1", "GET", "/api/search?q=private words", "1.1", 200)
    assert "private words" not in caplog.text and REDACTED in caplog.text


def test_no_request_bodies_are_logged(caplog):
    from fastapi.testclient import TestClient
    client = TestClient(app.main.app)
    with caplog.at_level(logging.DEBUG):
        client.post("/api/check", json={"parcel_id": "P-002", "project_type": "residential",
                                        "proposed": {"height_m": 8, "floors": 2}})
    assert "P-002" not in caplog.text and "height_m" not in caplog.text
