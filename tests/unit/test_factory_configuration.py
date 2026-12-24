"""Explicit local origins for isolated Windows frontend ports."""

import pytest
from pydantic import ValidationError
from core.config import Settings


def test_local_origin_configuration_preserves_defaults_and_supports_isolated_port():
    assert Settings(_env_file=None).trusted_web_origins == [
        "http://127.0.0.1:3000",
        "http://localhost:3000",
    ]
    assert Settings(
        _env_file=None, trusted_web_origins=["http://127.0.0.1:3008"]
    ).trusted_web_origins == ["http://127.0.0.1:3008"]


@pytest.mark.parametrize(
    "origin",
    [
        "*",
        "https://example.com",
        "http://127.0.0.1:3008/path",
        "http://localhost.evil:3008",
        "http://user@localhost:3008",
        "http://127.0.0.1:invalid",
    ],
)
def test_nonlocal_or_ambiguous_origins_are_rejected(origin):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, trusted_web_origins=[origin])
