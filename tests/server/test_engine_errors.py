"""Provider errors are explained plainly, without the raw payload."""

from openjarvis.server.engine_errors import plain_engine_error


def _error(status):
    exc = RuntimeError(f"Error code: {status} - {{'user_id': 'user_x'}}")
    exc.status_code = status
    return exc


def test_known_errors_get_plain_wording_even_when_wrapped():
    assert "out of credit" in plain_engine_error(_error(402))
    wrapped = RuntimeError("engine failed")
    wrapped.__cause__ = _error(429)
    message = plain_engine_error(wrapped)
    assert "usage limit" in message and "user_x" not in message


def test_other_errors_are_left_to_the_caller():
    assert plain_engine_error(_error(500)) is None
    assert plain_engine_error(ValueError("x")) is None
