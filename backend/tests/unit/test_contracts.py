import pytest
from pydantic import ValidationError

from app.contracts import ERROR_TAXONOMY, ExecutionRequest
from tests.helpers import make_request


def test_defaults_are_bounded_and_subprocess_backed():
    request = make_request()
    assert request.deadline_seconds == 2.0 and request.memory_mb == 128
    assert request.max_output_bytes == 4096 and request.runner == "subprocess" and request.simulate == "none"


@pytest.mark.parametrize(
    ("field", "value", "valid"),
    [
        ("deadline_seconds", 0.49, False),
        ("deadline_seconds", 0.5, True),
        ("deadline_seconds", 10.0, True),
        ("deadline_seconds", 10.01, False),
        ("memory_mb", 31, False),
        ("memory_mb", 32, True),
        ("memory_mb", 256, True),
        ("memory_mb", 257, False),
        ("max_output_bytes", 255, False),
        ("max_output_bytes", 256, True),
        ("max_output_bytes", 65536, True),
        ("max_output_bytes", 65537, False),
        ("purpose", "abcd", False),
        ("purpose", "abcde", True),
    ],
)
def test_boundaries(field, value, valid):
    if valid:
        assert getattr(make_request(**{field: value}), field) == value
    else:
        with pytest.raises(ValidationError):
            make_request(**{field: value})


def test_code_length_boundary():
    assert len(make_request(code="#" * 4000).code) == 4000
    with pytest.raises(ValidationError):
        make_request(code="#" * 4001)


def test_args_count_boundary():
    assert len(make_request(command="echo", code=None, args=["a"] * 20).args) == 20
    with pytest.raises(ValidationError):
        make_request(command="echo", code=None, args=["a"] * 21)


@pytest.mark.parametrize("command", ["Python", "rm -rf", "", "a" * 33, "../echo"])
def test_malformed_command_names_are_rejected_at_validation(command):
    with pytest.raises(ValidationError):
        make_request(command=command)


def test_unknown_fields_are_refused():
    with pytest.raises(ValidationError):
        ExecutionRequest(tenant_id="t", caller_id="c", purpose="valid purpose", command="echo", shell="sh -c id")


def test_taxonomy_covers_every_distinct_failure_class():
    for category in (
        "validation",
        "authentication",
        "authorization",
        "conflict",
        "rate_limit",
        "policy_denied",
        "resource_limit",
        "runner_failed",
        "unknown_outcome",
    ):
        assert category in ERROR_TAXONOMY
    assert ERROR_TAXONOMY["unknown_outcome"][0] is False
    assert ERROR_TAXONOMY["runner_failed"][0] is True
