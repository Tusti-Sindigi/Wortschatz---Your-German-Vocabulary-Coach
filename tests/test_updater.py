"""Tests for version comparison in core/updater.py."""

from core.updater import is_newer_version, parse_version


def test_parse_version():
    assert parse_version("v1.0.0") == (1, 0, 0)
    assert parse_version("1.2.10") == (1, 2, 10)
    assert parse_version("v2.0") == (2, 0)


def test_is_newer_version():
    assert is_newer_version("v1.0.1", "1.0.0") is True
    assert is_newer_version("v1.1.0", "1.0.9") is True
    assert is_newer_version("v2.0.0", "1.9.9") is True
    assert is_newer_version("v1.0.0", "1.0.0") is False
    assert is_newer_version("v0.9.9", "1.0.0") is False
