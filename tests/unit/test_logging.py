import io
import json
import logging
from datetime import datetime
from uuid import UUID

import pytest
from pydantic import ValidationError

from miku.logging import LogEvent, LogPayload, configure_logging, log_event


@pytest.fixture
def captured_logging():
    logger = logging.getLogger("miku")
    old_handlers = logger.handlers[:]
    old_level = logger.level
    old_propagate = logger.propagate
    old_filters = logger.filters[:]
    logger.handlers = []
    stream = io.StringIO()
    configure_logging(stream=stream)
    yield logger, stream
    for handler in logger.handlers:
        handler.close()
    logger.handlers = old_handlers
    logger.setLevel(old_level)
    logger.propagate = old_propagate
    logger.filters = old_filters


def test_structured_event_contains_only_approved_fields(captured_logging):
    _, stream = captured_logging
    request_id = UUID("00000000-0000-4000-8000-000000000001")
    log_event(
        LogEvent.POLICY_DECISION,
        request_id=request_id,
        decision="deny",
        reason="policy_unavailable",
    )
    event = json.loads(stream.getvalue())
    assert event.pop("timestamp").endswith("+00:00")
    assert event == {
        "event": "policy_decision",
        "request_id": str(request_id),
        "decision": "deny",
        "reason": "policy_unavailable",
        "level": "INFO",
    }


def test_arbitrary_text_arguments_extras_and_tracebacks_are_suppressed(captured_logging, caplog):
    logger, stream = captured_logging
    try:
        raise ValueError("EXCEPTION_SECRET_CANARY")
    except ValueError:
        logger.exception(
            "MESSAGE_SECRET_CANARY %s",
            "ARGUMENT_SECRET_CANARY",
            extra={"token": "EXTRA_SECRET_CANARY"},
            stack_info=True,
        )
    output = stream.getvalue()
    assert "SECRET_CANARY" not in output
    assert "SECRET_CANARY" not in caplog.text
    assert all(not hasattr(record, "token") for record in caplog.records)
    assert "Traceback" not in output
    event = json.loads(output)
    assert event["event"] == "unstructured_suppressed"
    assert datetime.fromisoformat(event["timestamp"]).utcoffset().total_seconds() == 0


def test_formatter_does_not_stringify_untrusted_objects(captured_logging):
    logger, stream = captured_logging

    class SensitiveObject:
        def __str__(self):
            pytest.fail("Unstructured objects must not be stringified")

    logger.warning(SensitiveObject())
    assert json.loads(stream.getvalue())["event"] == "unstructured_suppressed"


def test_additional_handler_cannot_capture_raw_secrets(captured_logging):
    logger, _ = captured_logging
    extra_stream = io.StringIO()
    extra_handler = logging.StreamHandler(extra_stream)
    extra_handler.setFormatter(logging.Formatter("%(message)s"))
    logger.handlers.insert(0, extra_handler)
    logger.error("SECRET_CANARY", extra={"token": "SECRET_CANARY"})
    assert "SECRET_CANARY" not in extra_stream.getvalue()
    assert "unstructured_suppressed" in extra_stream.getvalue()


def test_configuration_is_idempotent_and_does_not_touch_root_logger(captured_logging):
    logger, stream = captured_logging
    root_handlers = logging.getLogger().handlers[:]
    configure_logging(stream=stream)
    configure_logging(stream=stream)
    log_event(LogEvent.APPLICATION_STARTED)
    assert len(stream.getvalue().splitlines()) == 1
    assert len(logger.handlers) == 1
    assert logger.propagate is False
    assert logging.getLogger().handlers == root_handlers


@pytest.mark.parametrize(
    "values",
    [
        {"event": "SECRET_CANARY"},
        {"event": LogEvent.POLICY_DECISION, "reason": "SECRET_CANARY"},
        {"event": LogEvent.POLICY_DECISION, "request_id": "SECRET_CANARY"},
        {"event": LogEvent.POLICY_DECISION, "content": "SECRET_CANARY"},
    ],
)
def test_log_schema_rejects_free_text(values):
    with pytest.raises(ValidationError) as error:
        LogPayload.model_validate(values)
    assert "SECRET_CANARY" not in str(error.value)
